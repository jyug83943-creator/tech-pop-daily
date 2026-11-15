"""Remove local finished MP4s with successful upload receipts; keep source records."""
import argparse
import os
from pathlib import Path

from .common import OUT, QUEUE, load_config, load_history, log


def uploaded(entry, cfg):
    """Credentials being absent must never count as an upload succeeding."""
    if not isinstance(entry.get("video_id"), str) or not entry["video_id"].strip():
        return False
    if entry.get("upload_error") or entry.get("upload_blocked"):
        return False
    need_ig = (cfg.get("instagram", {}).get("enabled", False)
               and cfg.get("cleanup", {}).get("require_instagram", True))
    return not need_ig or (isinstance(entry.get("ig_id"), str)
                           and bool(entry["ig_id"].strip()) and not entry.get("ig_error"))


def _regular_local_file(path, root):
    # Reject symlinks, Windows junctions/reparse points, and paths escaping the
    # fixed output directories. Never recursively delete work/source folders.
    for part in (root, *root.parents, path):
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            return False
        if part.exists() and getattr(part.lstat(), "st_file_attributes", 0) & 0x400:
            return False
    return path.is_file() and path.resolve().parent == root.resolve()


def cleanup_uploaded(history, cfg, *, apply=False):
    """Scan out/ and queue/posted/ only. Returns byte counts and any errors."""
    records = {}
    for entry in history.get("videos", []):
        records.setdefault(entry.get("file"), []).append(entry)
    report = {"files": [], "bytes": 0, "errors": []}
    for root in (OUT, QUEUE / "posted"):
        for path in sorted(root.glob("*.mp4")):
            entries = records.get(path.name, [])
            # Ambiguous history (including a pending duplicate) is kept.
            if not entries or not all(uploaded(entry, cfg) for entry in entries):
                continue
            try:
                if not _regular_local_file(path, root):
                    continue
                size = path.stat().st_size
                if apply:
                    path.unlink()
                report["files"].append(str(path))
                report["bytes"] += size
                log(f"{'Deleted' if apply else 'Would delete'}: {path} ({size / 1024**2:.1f} MiB)")
            except OSError as exc:
                report["errors"].append(f"{path}: {exc}")
                log(f"Cleanup could not remove {path.name}: {exc}")
    log(f"Cleanup: {len(report['files'])} MP4(s), {report['bytes'] / 1024**2:.1f} MiB "
        f"{'freed' if apply else 'eligible'}; {len(report['errors'])} error(s).")
    return report


def after_upload(history, cfg):
    # Cloud jobs keep their seven-day artifact copy; their runner disk is ephemeral.
    if cfg.get("cleanup", {}).get("enabled", False) and os.environ.get("GITHUB_ACTIONS") != "true":
        return cleanup_uploaded(history, cfg, apply=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="delete eligible MP4s (default: preview)")
    args = parser.parse_args()
    report = cleanup_uploaded(load_history(), load_config(), apply=args.apply)
    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
