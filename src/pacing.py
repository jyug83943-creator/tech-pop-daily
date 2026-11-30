"""Daily public-post cap across every upload kind (anti-spam pacing).

A sudden burst of uploads on a small channel reads as spam and can push new videos into the
"zero view jail" (owner's research note, 2026-11-30). Every upload path ends in
`upload.upload_video`, which calls `defer` here. When the target UTC day already holds
`upload.max_public_per_day` public posts (Shorts, serial parts, films, film teasers, cinema
films and their Shorts), the upload is scheduled (`publish_at`) on the next day with room
instead of going live at once. Nothing is dropped; the render is never wasted.

Only records with a YouTube ID count, so the entry a caller writes before uploading (no ID yet)
is not counted against itself. A record's public day is its `publish_at` date when it has one,
otherwise its `date`.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter

ID_KEYS = ("video_id", "film_id", "id")
KINDS = ("videos", "serials", "films", "cinema", "deepdives")
SEARCH_DAYS = 30


def _day(value) -> str | None:
    text = str(value or "")[:10]
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        return None
    return text


def _walk(node, inherited_day, counts: Counter) -> None:
    if isinstance(node, list):
        for item in node:
            _walk(item, inherited_day, counts)
        return
    if not isinstance(node, dict):
        return
    day = _day(node.get("publish_at")) or _day(node.get("date")) or inherited_day
    if day and any(node.get(k) for k in ID_KEYS):
        counts[day] += 1
    for value in node.values():
        if isinstance(value, list):
            _walk(value, day, counts)


def public_days(history: dict) -> Counter:
    """Count of public posts per UTC day (YYYY-MM-DD), scheduled ones on their release day."""
    counts: Counter = Counter()
    for kind in KINDS:
        _walk(history.get(kind) or [], None, counts)
    return counts


def defer(meta: dict, cfg: dict, history: dict, now: dt.datetime | None = None) -> str | None:
    """Return a `publish_at` (RFC 3339 UTC) when the target day is full, else None.

    The target day is the caller's own `publish_at` day, or today. A scheduled caller keeps its
    time of day; an immediate upload moves to `upload.defer_time_utc` (default 11:07, a gap
    between the Short slots).
    """
    up = cfg.get("upload", {})
    cap = int(up.get("max_public_per_day") or 0)
    if cap <= 0:
        return None
    # A scheduled release turns public at publishAt. Never add one to an upload meant to stay
    # private or unlisted; only a caller that scheduled its own release is moved.
    if not meta.get("publish_at") and str(up.get("privacy", "public")).lower() != "public":
        return None
    now = now or dt.datetime.now(dt.timezone.utc)
    counts = public_days(history)
    wanted = meta.get("publish_at")
    if wanted:
        start = dt.datetime.strptime(wanted[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
        hhmm = start.strftime("%H:%M")
    else:
        start = now
        hhmm = str(up.get("defer_time_utc", "11:07"))
    day = start.date()
    if counts[day.isoformat()] < cap:
        return None
    for _ in range(SEARCH_DAYS):
        day += dt.timedelta(days=1)
        if counts[day.isoformat()] < cap:
            break
    hour, minute = (int(x) for x in hhmm.split(":"))
    when = dt.datetime.combine(day, dt.time(hour, minute), tzinfo=dt.timezone.utc)
    # YouTube needs publishAt in the future; a deferred day is at least tomorrow.
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")
