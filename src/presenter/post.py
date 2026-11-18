"""Upload rendered presenter videos to YouTube, scheduled one per day.

    python -m src.presenter.post <slug> [<slug> ...] [--start 2026-11-18] [--time 14:37] [--dry-run]

Reads out/presenter/<slug>/upload.json (written by src.presenter.make). Each video is uploaded
as private with publishAt = start date + i days at --time (UTC). containsSyntheticMedia is always
on: voice and lips are AI-generated. Long videos also get thumbnail.jpg. Posted videos are
recorded under "presenter" in data/history.json, and a slug already there is skipped.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json

from src import upload
from src.common import OUT, load_config, load_history, log, save_history

CATEGORY_ENTERTAINMENT = "24"


def _tags(tags: list[str], budget: int = 480) -> list[str]:
    out, used = [], 0
    for t in tags:
        cost = len(t) + (2 if " " in t else 0) + 1
        if used + cost > budget:
            break
        out.append(t); used += cost
    return out


def metadata(info: dict, publish_at: str | None) -> dict:
    desc = info["description"].strip()
    if info["format"] == "short":
        tag = "#" + info["tags"][0].replace(" ", "") if info["tags"] else ""
        desc += f"\n\n#shorts {tag}".rstrip()
    return {"title": info["title"][:100], "description": desc[:4900], "tags": _tags(info["tags"]),
            "publish_at": publish_at}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slugs", nargs="+")
    ap.add_argument("--start", help="first publish date (YYYY-MM-DD, UTC); default tomorrow")
    ap.add_argument("--time", default="14:37", help="publish time UTC (default 14:37 = 20:07 IST)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if not upload.credentials_present():
        raise SystemExit("YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN missing")
    cfg = load_config()
    cfg["upload"] = dict(cfg["upload"], category_id=CATEGORY_ENTERTAINMENT, contains_synthetic_media=True,
                         made_for_kids=False)
    hist = load_history()
    posted = hist.setdefault("presenter", [])
    done = {p["slug"] for p in posted}
    start = dt.date.fromisoformat(a.start) if a.start else dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=1)
    hh, mm = map(int, a.time.split(":"))

    day = 0
    for slug in a.slugs:
        if slug in done:
            log(f"skip {slug}: already posted")
            continue
        info = json.loads((OUT / "presenter" / slug / "upload.json").read_text(encoding="utf-8"))
        when = dt.datetime.combine(start + dt.timedelta(days=day), dt.time(hh, mm), dt.timezone.utc)
        meta = metadata(info, when.strftime("%Y-%m-%dT%H:%M:%SZ"))
        day += 1
        log(f"{slug}: '{meta['title']}' -> publishes {meta['publish_at']}")
        if a.dry_run:
            continue
        vid = upload.upload_video(info["file"], meta, cfg)
        log(f"  uploaded: https://youtu.be/{vid}")
        thumb = OUT / "presenter" / slug / "thumbnail.jpg"
        if info["format"] == "long" and thumb.exists():
            try:
                upload.set_thumbnail(vid, thumb)
                log("  thumbnail set")
            except Exception as e:  # noqa: BLE001
                log(f"  thumbnail not set ({e.__class__.__name__}): upload thumbnail.jpg in Studio")
        posted.append({"slug": slug, "id": vid, "title": meta["title"], "format": info["format"],
                       "publish_at": meta["publish_at"], "pinned_comment": info.get("pinned_comment", ""),
                       "uploaded": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
        save_history(hist)


if __name__ == "__main__":
    main()
