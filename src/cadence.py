"""Posting rhythm for every Short (daily Shorts + serial story parts).

Rules (owner's Shorts-strategy brief, 2026-11-30):
- Leave at least `min_gap_hours` (24) after the last Short, so YouTube can finish testing it
  on growing audiences before a new upload competes for the channel's attention.
- If the last Short is beating the channel (current views >= `winner_multiple` x the median of
  recent Shorts), give it `winner_hold_hours` (48) alone, even while it is still climbing.
- At most `max_per_week` Shorts in any rolling 7 days. With `spread_evenly` the gap also grows
  to 168 / max_per_week hours, so 4 a week land every ~42 h instead of 4 days in a row.
- `grace_hours` absorbs GitHub cron starting late, so a slot is not lost by a few minutes.

python -m src.cadence            # prints the decision; exit 0 = post now, 3 = wait
python -m src.cadence --github   # also writes ok=true/false to $GITHUB_OUTPUT (workflow gate)

The views check needs `stats` (learn.refresh_stats). Without stats the 24 h rule alone applies.
"""
import argparse
import json
import os
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WAIT = 3

DEFAULTS = {"enabled": True, "min_gap_hours": 24.0, "max_per_week": 4, "spread_evenly": True,
            "winner_hold_hours": 48.0, "winner_multiple": 2.0, "winner_min_refs": 3, "grace_hours": 1.5}


def settings(cfg: dict | None) -> dict:
    return {**DEFAULTS, **((cfg or {}).get("cadence") or {})}


def _stamp(record: dict) -> float | None:
    """Public time in epoch seconds: a scheduled `publish_at` (pacing.py) wins, then `published_at`, then
    `date` ('Y-m-d H:M' or 'Y-m-d', read as UTC like learn.py does)."""
    for key in ("publish_at", "published_at", "posted_at", "date"):
        raw = (record.get(key) or "").strip()
        if not raw:
            continue
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc).timestamp()
            except ValueError:
                pass
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).timestamp()
        except ValueError:
            continue
    return None


def posted_shorts(history: dict) -> list[tuple[float, dict]]:
    """Published Shorts (daily + serial parts) with a YouTube ID, oldest first."""
    seen, rows = set(), []
    for rec in list(history.get("videos", [])) + list(history.get("serials", [])):
        vid = rec.get("video_id")
        at = _stamp(rec)
        if not vid or vid in seen or at is None:
            continue
        seen.add(vid)
        rows.append((at, rec))
    return sorted(rows, key=lambda r: r[0])


def _views(rec: dict) -> float | None:
    try:
        return float((rec.get("stats") or {})["views"])
    except (KeyError, TypeError, ValueError):
        return None


def is_winner(last: dict, earlier: list[dict], s: dict) -> tuple[bool, str]:
    """Last Short's views vs the median of up to 10 earlier Shorts. The earlier ones had longer to grow,
    so a young Short that already beats them by `winner_multiple` is clearly ahead."""
    views = _views(last)
    refs = [v for v in (_views(r) for r in earlier[-10:]) if v is not None]
    if views is None or len(refs) < int(s["winner_min_refs"]):
        return False, ""
    median = statistics.median(refs)
    if median <= 0:
        return views > 0 and views >= 50, f"{views:.0f} views vs a median of 0"
    ratio = views / median
    return ratio >= float(s["winner_multiple"]), f"{views:.0f} views = {ratio:.1f}x the recent median ({median:.0f})"


def decide(history: dict, cfg: dict | None = None, now: float | None = None) -> tuple[bool, str]:
    s = settings(cfg)
    if not s["enabled"]:
        return True, "cadence gate off"
    now = time.time() if now is None else now
    rows = posted_shorts(history)
    if not rows:
        return True, "no Short posted yet"
    grace = float(s["grace_hours"])
    per_week = max(1, int(s["max_per_week"]))
    week = [at for at, _ in rows if now - at < 7 * 24 * 3600]
    if len(week) >= per_week:
        free_at = (week[0] + 7 * 24 * 3600 - now) / 3600
        return False, f"{len(week)} Shorts in the last 7 days (cap {per_week}); next slot in {free_at:.1f} h"
    last_at, last = rows[-1]
    age = (now - last_at) / 3600
    gap = float(s["min_gap_hours"])
    if s["spread_evenly"]:
        gap = max(gap, 168 / per_week)
    winner, why = is_winner(last, [r for _, r in rows[:-1]], s)
    if winner:
        gap = max(gap, float(s["winner_hold_hours"]))
    title = (last.get("title") or last.get("topic") or last.get("video_id"))[:60]
    if age + grace < gap:
        held = f"last Short is a winner ({why}); " if winner else ""
        return False, f"{held}last Short '{title}' is {age:.1f} h old, gap is {gap:.0f} h; wait {gap - age - grace:.1f} h"
    return True, f"last Short is {age:.1f} h old (gap {gap:.0f} h{', winner hold' if winner else ''}); {len(week)}/{per_week} this week"


def gate(history: dict, cfg: dict | None, log=print) -> bool:
    """True when a Short may be posted now. FORCE_POST=true bypasses (manual runs)."""
    if os.environ.get("FORCE_POST", "").lower() == "true":
        log("Cadence: FORCE_POST set, posting regardless of the gap rule")
        return True
    ok, why = decide(history, cfg)
    log(f"Cadence: {'post now' if ok else 'wait'} - {why}")
    return ok


def _load():
    history_file = ROOT / "data" / "history.json"
    history = json.loads(history_file.read_text(encoding="utf-8")) if history_file.exists() else {}
    cfg = {}
    try:
        import yaml
        cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    except ImportError:
        pass  # defaults apply; the workflow gate installs pyyaml
    return history, cfg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--github", action="store_true", help="write ok=true/false to $GITHUB_OUTPUT")
    args = ap.parse_args(argv)
    history, cfg = _load()
    ok = gate(history, cfg)
    if args.github and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"ok={'true' if ok else 'false'}\n")
        return 0
    return 0 if ok else WAIT


if __name__ == "__main__":
    raise SystemExit(main())
