"""Reusable, credited local media from Wikimedia Commons and researched storyboards.

python -m src.media_library seed out/work_apollo-real-footage-edit/sources.json --subject "Apollo Guidance Computer"
python -m src.media_library fetch "Computer mouse" --photos 3 --videos 1
python -m src.media_library status
"""
import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from .common import DATA, load_config, log

LIBRARY = DATA / "media"


def _licensed(record):
    from .visuals import allowed_license
    host = (urlparse(record.get("source_url", "")).hostname or "").lower()
    return allowed_license(record.get("license", "")) or (
        (host == "nasa.gov" or host.endswith(".nasa.gov"))
        and record.get("license") == "NASA media usage guidelines")


def records():
    index = LIBRARY / "index.json"
    if not index.exists():
        return []
    return json.loads(index.read_text(encoding="utf-8"))


def add(items, subject):
    if not subject.strip():
        raise ValueError("A specific media subject is required")
    LIBRARY.mkdir(parents=True, exist_ok=True)
    stored = {r["id"]: r for r in records()}
    added = []
    for record in items:
        path = Path(record["path"])
        if (record.get("kind") not in ("image", "video") or not path.is_file()
                or not record.get("credit") or not record.get("source_url") or not _licensed(record)):
            raise ValueError("Library media need an existing file, source, credit and supported license")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        key = "lib_" + digest.hexdigest()[:20]
        target = LIBRARY / (key + path.suffix.lower())
        if not target.exists():
            shutil.copy2(path, target)
        previous = stored.get(key, {})
        subjects = sorted(set(previous.get("subjects", []) + [subject.strip()]))
        saved = dict(record, id=key, path=str(target.resolve()), subjects=subjects,
                     provider=record.get("provider") or urlparse(record["source_url"]).hostname)
        # Scene framing/in-points are edit decisions, not source properties.
        for field in ("start", "motion", "transition", "effect", "preserve_frame"):
            saved.pop(field, None)
        stored[key] = saved
        added.append(saved)
    pending = LIBRARY / "index.tmp"
    pending.write_text(json.dumps(list(stored.values()), indent=2, ensure_ascii=False), encoding="utf-8")
    pending.replace(LIBRARY / "index.json")
    return added


def find(queries, used_ids, prefer_video=True):
    def normalize(value):
        return " ".join(value.casefold().split())
    wanted = [normalize(q) for q in queries if q]
    matches = []
    for record in records():
        subjects = [normalize(s) for s in record.get("subjects", [])]
        rank = next((i for i, query in enumerate(wanted) if query in subjects), None)
        if (rank is not None and record["id"] not in used_ids and _licensed(record)
                and record.get("credit") and Path(record["path"]).is_file()):
            matches.append((rank, record["kind"] != ("video" if prefer_video else "image"), record["id"], record))
    if not matches:
        return None
    chosen = dict(min(matches, key=lambda row: row[:3])[3])
    chosen.update(path=Path(chosen["path"]), query=chosen["subjects"][0], library=True)
    return chosen


def fetch(subject, photos, videos):
    from . import visuals
    if not subject.strip() or not 0 <= photos <= 10 or not 0 <= videos <= 10 or photos + videos == 0:
        raise ValueError("Request a subject and 1-20 assets, at most 10 of each kind")
    cfg = load_config()
    LIBRARY.mkdir(parents=True, exist_ok=True)
    used = {r.get("upstream_id", r["id"]) for r in records()}
    count = 0
    with tempfile.TemporaryDirectory(prefix="fetch_", dir=LIBRARY) as folder:
        work = Path(folder)
        for kind, requested in (("image", photos), ("video", videos)):
            for i in range(requested):
                media = (visuals.commons_photo([subject], cfg, work, i, used, style=None) if kind == "image"
                         else visuals.commons_video([subject], cfg, work, i, used))
                if not media:
                    log(f"No further matching {kind} found for {subject}")
                    break
                used.add(media["id"])
                media["upstream_id"] = media["id"]
                add([media], subject)
                count += 1
    log(f"Saved {count} credited assets for {subject}")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    seed = commands.add_parser("seed")
    seed.add_argument("sources", type=Path)
    seed.add_argument("--subject", required=True)
    download = commands.add_parser("fetch")
    download.add_argument("subject")
    download.add_argument("--photos", type=int, default=3)
    download.add_argument("--videos", type=int, default=1)
    commands.add_parser("status")
    args = parser.parse_args()
    if args.command == "seed":
        sources = json.loads(args.sources.read_text(encoding="utf-8"))
        items = list(sources.values()) if isinstance(sources, dict) else sources
        log(f"Saved {len(add(items, args.subject))} credited assets")
    elif args.command == "fetch":
        if not fetch(args.subject, args.photos, args.videos):
            raise SystemExit("No matching assets downloaded")
    else:
        items = records()
        log(f"{sum(r['kind'] == 'image' for r in items)} photos, "
            f"{sum(r['kind'] == 'video' for r in items)} video clips in {LIBRARY}")


if __name__ == "__main__":
    main()
