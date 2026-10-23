"""Make one Short end to end:  script -> voice -> visuals -> music -> captions -> render -> upload.

Usage
  python -m src.main                 # make + upload (used by GitHub Actions)
  python -m src.main --no-upload     # make only, video lands in out/
  python -m src.main --offline --fact-id octopus-hearts --no-upload   # no internet needed
"""
import argparse
import json
import os
import shutil
import sys
import time

from . import captions, music, render, script_gen, tts, upload, visuals
from .common import OUT, load_config, load_history, log, save_history, slugify


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--offline", action="store_true", help="use the built-in fact bank and offline visuals")
    ap.add_argument("--fact-id", help="force a specific fallback fact (see assets/fallback_facts.json)")
    ap.add_argument("--keep-work", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    history = load_history()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    seed = int(time.time())
    OUT.mkdir(exist_ok=True)
    work = OUT / f"work_{stamp}"
    work.mkdir(parents=True, exist_ok=True)

    # 1. script
    log("Writing script…")
    script = script_gen.get_script(cfg, history, offline=args.offline, fact_id=args.fact_id)
    log(f"Topic: {script['topic']} ({script['origin']}) – {script['title']}")
    sentences = [s["text"] for s in script["sentences"]]

    # 2. voice
    log("Recording voiceover…")
    voice = tts.synthesize(sentences, cfg, work)
    total = voice["duration"] + 0.45
    log(f"Voice length: {voice['duration']:.1f}s")

    # 3. visuals
    log("Finding visuals…")
    durs = render.scene_durations(voice, total)
    scenes = visuals.plan_visuals(script, durs, cfg, history, work, offline=args.offline)

    # 4. music
    track = music.get_music(total, work, seed)

    # 5. captions
    ass = captions.build_ass(voice["words"], script.get("label", ""), cfg["channel"].get("handle", ""),
                             total, work / "captions.ass")

    # 6. render
    out_path = OUT / f"{stamp}_{slugify(script['topic'])}.mp4"
    render.render_video(scenes, durs, voice, track, ass, total, cfg, work, out_path)
    log(f"Video ready: {out_path.name} ({out_path.stat().st_size / 1e6:.1f} MB, {total:.1f}s)")

    credits = [m.get("credit", "") for m in scenes if m["kind"] == "video"]
    meta = upload.build_metadata(script, cfg, credits)
    (OUT / f"{out_path.stem}.json").write_text(json.dumps({"meta": meta, "script": script}, indent=1, ensure_ascii=False))

    # 7. upload
    entry = {"date": time.strftime("%Y-%m-%d %H:%M"), "topic": script["topic"], "title": meta["title"],
             "origin": script["origin"], "file": out_path.name, "video_id": None}
    want_upload = not args.no_upload and os.environ.get("UPLOAD", "true").lower() != "false"
    failed = False
    if want_upload:
        if not upload.credentials_present():
            log("YouTube secrets missing – skipping upload (video kept in out/).")
        else:
            log("Uploading to YouTube…")
            try:
                vid = upload.upload_video(out_path, meta, cfg)
                entry["video_id"] = vid
                log(f"Published: https://youtube.com/shorts/{vid}")
            except Exception as e:  # noqa: BLE001
                entry["upload_error"] = str(e)[:300]
                log(f"Upload failed: {e}")
                failed = True

    history["videos"].append(entry)
    save_history(history)
    if not args.keep_work:
        shutil.rmtree(work, ignore_errors=True)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
