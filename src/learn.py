"""Feedback loop: measured views steer which hook mechanism and format get picked next.

Only real numbers count. A video needs `stats` (public view counts fetched from the
YouTube Data API) and an age of at least MIN_AGE_HOURS before it is scored. An option
with fewer than MIN_SAMPLES scored videos keeps weight 1.0 (exploration), and weights
are clamped so no option is ever starved or runs away. Views are an observation of
past reach, not a prediction; retention still needs YouTube Studio (see src/performance.py).
"""
import random
import statistics
import time
from datetime import datetime, timezone

MIN_AGE_HOURS = 48
MIN_SAMPLES = 3
WEIGHT_RANGE = (0.5, 2.0)
REFRESH_HOURS = 12
MAX_WINDOW_DAYS = 7


def _parse(stamp: str | None):
    try:
        return datetime.strptime(stamp or "", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def age_hours(video: dict, now: float | None = None) -> float | None:
    born = _parse(video.get("date"))
    if born is None:
        return None
    return ((now if now is not None else time.time()) - born.timestamp()) / 3600


def views_per_day(video: dict, now: float | None = None) -> float | None:
    """Views per day over the first week; None until the video is old enough and has stats."""
    stats = video.get("stats")
    age = age_hours(video, now)
    if not stats or age is None or age < MIN_AGE_HOURS:
        return None
    try:
        views = float(stats["views"])
    except (KeyError, TypeError, ValueError):
        return None
    return views / (min(age / 24, MAX_WINDOW_DAYS))


def weights(history: dict, key: str, now: float | None = None) -> dict[str, float]:
    """Weight per value of `key` (e.g. "hook_type", "format"), 1.0 when evidence is thin."""
    scored = [(v.get(key), views_per_day(v, now)) for v in history.get("videos", [])]
    scored = [(k, s) for k, s in scored if k and s is not None]
    if len(scored) < 2 * MIN_SAMPLES:
        return {}
    median = statistics.median(s for _, s in scored)
    if median <= 0:
        return {}
    groups: dict[str, list[float]] = {}
    for k, s in scored:
        groups.setdefault(k, []).append(s / median)
    lo, hi = WEIGHT_RANGE
    return {k: min(hi, max(lo, statistics.mean(r))) for k, r in groups.items() if len(r) >= MIN_SAMPLES}


def pick(options: list, key_of, weight_map: dict[str, float], seed: int):
    """Deterministic weighted choice; options without a weight count as 1.0."""
    w = [weight_map.get(key_of(o), 1.0) for o in options]
    return random.Random(seed).choices(options, weights=w, k=1)[0]


def refresh_stats(history: dict, client=None, now: float | None = None) -> int:
    """Fetch public view/like/comment counts for published videos. Best effort; returns videos updated."""
    now = now if now is not None else time.time()
    due = []
    for v in history.get("videos", []):
        if not v.get("video_id"):
            continue
        fetched = (v.get("stats") or {}).get("at", 0)
        if now - fetched >= REFRESH_HOURS * 3600:
            due.append(v)
    if not due:
        return 0
    try:
        if client is None:
            from . import comments
            client = comments.client()
        updated = 0
        for i in range(0, len(due), 50):
            batch = {v["video_id"]: v for v in due[i:i + 50]}
            resp = client.videos().list(part="statistics", id=",".join(batch)).execute()
            for item in resp.get("items", []):
                st = item.get("statistics", {})
                video = batch.get(item.get("id"))
                if video is None or "viewCount" not in st:
                    continue
                video["stats"] = {"views": int(st["viewCount"]), "likes": int(st.get("likeCount", 0)),
                                  "comments": int(st.get("commentCount", 0)), "at": int(now)}
                updated += 1
        return updated
    except Exception:  # noqa: BLE001 - learning must never block making a Short
        return 0
