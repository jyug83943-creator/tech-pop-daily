"""Pre-make a stock of Shorts/Reels and post them a few per day.

Usage
  python -m src.reelqueue make 100     # fill queue/ up to 100 waiting videos (resumable, safe to stop and rerun)
  python -m src.reelqueue post         # upload the oldest waiting video (run 3x a day by Task Scheduler)
  python -m src.reelqueue post -n 3    # upload three now
  python -m src.reelqueue status
"""
import argparse
import json
import shutil
import subprocess
import sys
import time

from . import episodes, production_review, shorts_playbook, upload, visuals
from .common import QUEUE, ROOT, ffprobe_duration, load_config, load_history, log, save_history

POSTED = QUEUE / "posted"
STATE = QUEUE / "state.json"
MAX_FAILS = 3          # a video that fails this many uploads is skipped so it cannot block the queue
MAX_MAKE_FAILS = 6     # stop `make` after this many failed attempts in a row


def _state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"fails": {}}


def _save_state(st: dict) -> None:
    QUEUE.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


def waiting() -> list:
    """Waiting videos, oldest first (file names start with a timestamp)."""
    st = _state()
    return [p for p in sorted(QUEUE.glob("*.mp4")) if st["fails"].get(p.name, 0) < MAX_FAILS]


def review_for_posting(info, cfg, duration):
    """Recheck queued files using current rules, including older queue entries."""
    script = info.get("script", {})
    risks = shorts_playbook.predict(script, info.get("scene_durations", []), duration)["risks"]
    risks.extend(episodes.release_risks(script))
    for check in info.get("quality_checks", {}).values():
        if check.get("status") != "PASS":
            risks.extend(check.get("risks") or ["recorded quality review has not passed"])
    if duration <= 0:
        risks.append("video duration could not be read")
    if not shorts_playbook.title_ok(info.get("meta", {}).get("title", "")):
        risks.append("upload title needs review")
    media = info.get("media", [])
    if not media or len(media) != len(script.get("sentences", [])):
        risks.append("missing complete visual source review")
    else:
        risks.extend(visuals.assess_visuals(media, cfg)["risks"])
    if cfg.get("review", {}).get("enforce_creative_package"):
        risks.extend(production_review.review_production(dict(info, seconds=duration), cfg)["risks"])
        if info.get("quality_checks", {}).get("master", {}).get("status") != "PASS":
            risks.append("missing completed master review")
    return list(dict.fromkeys(risks))


def make(target: int) -> None:
    QUEUE.mkdir(exist_ok=True)
    bad = 0
    while len(waiting()) < target:
        log(f"Queue {len(waiting())}/{target} – making next video…")
        before = len(waiting())
        subprocess.run([sys.executable, "-m", "src.main", "--queue"], cwd=ROOT)
        if len(waiting()) > before:
            bad = 0
            continue
        bad += 1
        log(f"  No video made ({bad}/{MAX_MAKE_FAILS} failures in a row).")
        if bad >= MAX_MAKE_FAILS:
            log("Too many failures in a row – check the internet / GEMINI_API_KEY, then run make again.")
            sys.exit(1)
        time.sleep(30)
    log(f"Queue full: {len(waiting())} videos waiting.")


def post(count: int) -> None:
    cfg = load_config()
    history = load_history()
    st = _state()
    posted = 0
    for path in waiting()[:count]:
        try:
            info = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
            meta = info["meta"]
        except (OSError, ValueError, KeyError) as exc:
            log(f"Needs review: {path.name}: {exc}")
            st["fails"][path.name] = MAX_FAILS
            continue
        risks = review_for_posting(info, cfg, ffprobe_duration(path))
        if cfg.get("review", {}).get("enforce_creative_package"):
            risks.extend(production_review.review_current_master(path, info))
        if risks:
            log(f"Needs review: {path.name}: {'; '.join(risks)}")
            st["fails"][path.name] = MAX_FAILS
            continue
        entry = next((v for v in history["videos"] if v.get("file") == path.name), None)
        if entry is None:
            entry = {"file": path.name, "topic": info["script"].get("topic", ""), "title": meta["title"],
                     "date": time.strftime("%Y-%m-%d %H:%M"), "origin": info["script"].get("origin", "queued"),
                     "source_url": info["script"].get("source_url", ""), "discussion_question": meta.get("pinned_comment", "")}
            history["videos"].append(entry)
        youtube_needed = upload.credentials_present()
        instagram_needed = cfg.get("instagram", {}).get("enabled") and upload.instagram_present()
        if youtube_needed and not entry.get("video_id"):
            log(f"YouTube: {meta['title']}")
            try:
                vid = upload.upload_video(path, meta, cfg)
                log(f"Published: https://youtube.com/shorts/{vid}")
                if entry:
                    entry["video_id"] = vid
                    if meta.get("publish_at"):  # deferred by the daily post cap
                        entry["publish_at"] = meta["publish_at"]
                    entry.pop("upload_error", None)
                    save_history(history)  # persist before attempting another platform
                    episodes.mark_published(info["script"], video_id=vid)
            except Exception as e:  # noqa: BLE001
                log(f"YouTube upload failed: {e}")
                if entry:
                    entry["upload_error"] = str(e)[:300]
        elif not youtube_needed:
            log("YouTube secrets missing – nothing uploaded.")
        if instagram_needed and not entry.get("ig_id"):
            log("Instagram Reels…")
            try:
                ig = upload.upload_instagram(path, meta, cfg)
                log(f"Instagram Reel published (id {ig})")
                if entry:
                    entry["ig_id"] = ig
                    entry.pop("ig_error", None)
                    save_history(history)
                    episodes.mark_published(info["script"], ig_id=ig)
            except Exception as e:  # noqa: BLE001
                log(f"Instagram upload failed: {e}")
                if entry:
                    entry["ig_error"] = str(e)[:300]
        ok = bool(youtube_needed or instagram_needed) and (
            (not youtube_needed or entry.get("video_id")) and (not instagram_needed or entry.get("ig_id")))
        if ok:
            POSTED.mkdir(exist_ok=True)
            for f in [path] + [path.with_suffix(suffix) for suffix in
                               (".json", ".jpg", ".contact.jpg", ".review.md", ".validation.json")]:
                if f.exists():
                    shutil.move(str(f), POSTED / f.name)
            posted += 1
        else:
            st["fails"][path.name] = st["fails"].get(path.name, 0) + 1
    _save_state(st)
    save_history(history)
    from .cleanup import after_upload
    after_upload(history, cfg)
    log(f"Posted {posted}. {len(waiting())} still waiting.")
    if posted < min(count, 1):
        sys.exit(1)


def status() -> None:
    w = waiting()
    done = len(list(POSTED.glob("*.mp4"))) if POSTED.exists() else 0
    log(f"{len(w)} waiting, {done} posted. At 3/day the queue lasts {len(w) / 3:.0f} days.")
    for p in w[:5]:
        log(f"  next: {p.name}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("target", type=int, nargs="?", default=100)
    p = sub.add_parser("post")
    p.add_argument("-n", type=int, default=1)
    sub.add_parser("status")
    a = ap.parse_args()
    {"make": lambda: make(a.target), "post": lambda: post(a.n), "status": status}[a.cmd]()


if __name__ == "__main__":
    main()
