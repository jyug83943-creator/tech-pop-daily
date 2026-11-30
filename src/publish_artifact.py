"""Publish an explicitly selected, reviewed artifact, without generating a new video."""
import argparse
import json
from pathlib import Path

from . import episodes, production_review, reelqueue, upload
from .common import ffprobe_duration, load_config, load_history, log, save_history


def normalize_artifact(info):
    if "media" not in info and info.get("sources") and info.get("shots"):
        info = dict(info)
        info["media"] = [info["sources"][shot["asset"]] for shot in info["shots"]]
        info["scene_durations"] = [shot["seconds"] for shot in info["shots"]]
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    path = args.metadata.resolve()
    video = path.with_suffix(".mp4")
    info = normalize_artifact(json.loads(path.read_text(encoding="utf-8")))
    cfg = load_config()
    problems = reelqueue.review_for_posting(info, cfg, ffprobe_duration(video))
    if cfg.get("review", {}).get("enforce_creative_package"):
        problems.extend(production_review.review_current_master(video, info))
    if problems:
        raise SystemExit("Needs review: " + "; ".join(problems))
    log(f"Ready: {info['meta']['title']} ({cfg['upload']['privacy']})")
    if args.check_only:
        return
    history = load_history()
    entry = next((v for v in history["videos"] if v.get("file") == video.name), None)
    if not (entry and entry.get("video_id")) and not upload.credentials_present():
        raise SystemExit("YouTube upload credentials missing")
    if entry is None:
        import time
        script = info["script"]
        entry = {"date": time.strftime("%Y-%m-%d %H:%M"), "file": video.name,
                 "topic": script["topic"], "title": info["meta"]["title"],
                 "origin": script.get("origin", "reviewed artifact"), "source_url": script.get("source_url", ""),
                 "category": script.get("category", ""), "format": script.get("format", ""),
                 "shorts_check": "PASS", "visual_check": "PASS", "seconds": ffprobe_duration(video)}
        entry["discussion_question"] = info["meta"].get("pinned_comment", "")
        history["videos"].append(entry)
    if entry.get("video_id"):
        log(f"Already published: https://youtube.com/shorts/{entry['video_id']}")
    else:
        try:
            entry["video_id"] = upload.upload_video(video, info["meta"], cfg)
            if info["meta"].get("publish_at"):  # deferred by the daily post cap
                entry["publish_at"] = info["meta"]["publish_at"]
        except Exception as exc:
            entry["upload_error"] = str(exc)[:300]
            save_history(history)
            raise
        entry.pop("upload_error", None)
        save_history(history)
        episodes.mark_published(info["script"], video_id=entry["video_id"])
        log(f"Published: https://youtube.com/shorts/{entry['video_id']}")
    if cfg.get("instagram", {}).get("enabled") and upload.instagram_present():
        if not entry.get("ig_id"):
            try:
                entry["ig_id"] = upload.upload_instagram(video, info["meta"], cfg)
            except Exception as exc:
                entry["ig_error"] = str(exc)[:300]
                save_history(history)
                raise
            entry.pop("ig_error", None)
            save_history(history)
            episodes.mark_published(info["script"], ig_id=entry["ig_id"])
        log(f"Instagram Reel published: {entry['ig_id']}")
    elif cfg.get("instagram", {}).get("enabled"):
        log("Instagram not posted: credentials are not configured.")
    from .cleanup import after_upload
    after_upload(history, cfg)


if __name__ == "__main__":
    main()
