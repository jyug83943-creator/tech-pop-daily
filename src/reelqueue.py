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

from . import upload
from .common import QUEUE, ROOT, load_config, load_history, log, save_history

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
        info = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        meta = info["meta"]
        entry = next((v for v in history["videos"] if v.get("file") == path.name), None)
        ok = False
        if upload.credentials_present():
            log(f"YouTube: {meta['title']}")
            try:
                vid = upload.upload_video(path, meta, cfg)
                log(f"Published: https://youtube.com/shorts/{vid}")
                if entry:
                    entry["video_id"] = vid
                ok = True
            except Exception as e:  # noqa: BLE001
                log(f"YouTube upload failed: {e}")
                if entry:
                    entry["upload_error"] = str(e)[:300]
        else:
            log("YouTube secrets missing – nothing uploaded.")
        if cfg.get("instagram", {}).get("enabled") and upload.instagram_present():
            log("Instagram Reels…")
            try:
                ig = upload.upload_instagram(path, meta, cfg)
                log(f"Instagram Reel published (id {ig})")
                if entry:
                    entry["ig_id"] = ig
                ok = True
            except Exception as e:  # noqa: BLE001
                log(f"Instagram upload failed: {e}")
                if entry:
                    entry["ig_error"] = str(e)[:300]
        if ok:
            POSTED.mkdir(exist_ok=True)
            for f in (path, path.with_suffix(".json"), path.with_suffix(".jpg")):
                if f.exists():
                    shutil.move(str(f), POSTED / f.name)
            posted += 1
        else:
            st["fails"][path.name] = st["fails"].get(path.name, 0) + 1
    _save_state(st)
    save_history(history)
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
