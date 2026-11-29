"""Fill measurement rows in data/performance/metrics.csv from the YouTube Analytics API.

python -m src.performance          # calls fill_rows() when analytics credentials are set

Needs its own read-only token (scope yt-analytics.readonly), made once with
`python get_refresh_token.py --analytics`. The upload token is never widened.

The API reports whole days, so a 48-hour snapshot covers the publish day and the next day,
and a row is only filled once those days are final (the API lags about 2 days).
"Stayed to watch" (viewed vs swiped away) is not in the API: that column stays blank for
YouTube Studio. A blank metric stays unknown; it is never filled with a substitute such as
raw views in place of engaged views.
"""
import datetime as dt
import math
import os

from .common import log, published

SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
LAG_DAYS = 2
# API metric -> metrics.csv column
METRICS = {"engagedViews": "engaged_views", "averageViewPercentage": "average_percentage_viewed",
           "averageViewDuration": "average_view_seconds", "subscribersGained": "subscribers_gained",
           "likes": "likes", "comments": "comments", "shares": "shares"}
OPTIONAL = {"engagedViews"}  # newer metric; if the API refuses it, retry without and leave the column blank


def credentials_present() -> bool:
    return bool(os.environ.get("YT_ANALYTICS_REFRESH_TOKEN", "").strip()) and bool(
        (os.environ.get("YT_ANALYTICS_CLIENT_ID") or os.environ.get("YT_CLIENT_ID", "")).strip())


def client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(
        None, refresh_token=os.environ["YT_ANALYTICS_REFRESH_TOKEN"].strip(),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=(os.environ.get("YT_ANALYTICS_CLIENT_ID") or os.environ["YT_CLIENT_ID"]).strip(),
        client_secret=(os.environ.get("YT_ANALYTICS_CLIENT_SECRET") or os.environ["YT_CLIENT_SECRET"]).strip(),
        scopes=[SCOPE])
    return build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)


def window(published: str, hours: float):
    """Inclusive (start, end) dates for a snapshot `hours` after a 'YYYY-MM-DD HH:MM' publish stamp."""
    start = dt.datetime.strptime(published, "%Y-%m-%d %H:%M").date()
    return start, start + dt.timedelta(days=max(1, math.ceil(hours / 24)) - 1)


def due(end: dt.date, today: dt.date) -> bool:
    return today >= end + dt.timedelta(days=LAG_DAYS)


def query(api, video_id: str, start: dt.date, end: dt.date) -> dict:
    """Metric columns for one video and window; missing metrics are simply absent."""
    names = list(METRICS)
    for _ in range(2):
        try:
            resp = api.reports().query(ids="channel==MINE", startDate=start.isoformat(), endDate=end.isoformat(),
                                       metrics=",".join(names), filters=f"video=={video_id}").execute()
        except Exception as exc:  # noqa: BLE001 - HttpError without importing googleapiclient here
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status == 400 and OPTIONAL & set(names):
                names = [n for n in names if n not in OPTIONAL]
                continue
            raise
        heads = [h["name"] for h in resp.get("columnHeaders", [])]
        rows = resp.get("rows") or []
        if not rows:
            return {}
        return {METRICS[h]: _fmt(v) for h, v in zip(heads, rows[0]) if h in METRICS}
    return {}


def _fmt(value):
    return f"{value:g}" if isinstance(value, float) else str(value)


def published_dates(history: dict) -> dict:
    """video_id -> publish date for every posted Short and serial part."""
    return {v["video_id"]: v.get("date") for v in published(history) if v.get("video_id")}


def fill_rows(rows: list[dict], history: dict, api=None, today: dt.date | None = None) -> int:
    """Fill blank metric columns of due snapshot rows. Best effort; returns rows filled."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    published = published_dates(history)
    filled = 0
    for row in rows:
        stamp = published.get(row.get("video_id"))
        if not stamp or any(str(row.get(c, "")).strip() for c in METRICS.values()):
            continue  # unknown video, or already measured (Studio values typed by hand are kept)
        try:
            start, end = window(stamp, float(row.get("snapshot_hours") or ""))
        except ValueError:
            continue
        if not due(end, today):
            continue
        try:
            api = api or client()
            values = query(api, row["video_id"], start, end)
        except Exception as exc:  # noqa: BLE001 - measurement must never block the report
            log(f"  Analytics query failed for {row['video_id']}: {exc}")
            return filled
        if values:
            row.update(values)
            row["measured_by"] = f"analytics api {start.isoformat()}..{end.isoformat()}"
            filled += 1
    return filled
