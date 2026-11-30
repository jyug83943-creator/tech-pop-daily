"""Fresh, relevant search-trend evidence and practical per-video posting notes.

Google search trends are context, not a YouTube popularity or reach prediction.
No audio is downloaded and no engagement is fabricated.
"""
import datetime as dt
import json
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

import requests

from .common import ROOT, load_config, log

CACHE = ROOT / ".runtime/discovery/trends.json"
STOP = {"the", "a", "an", "and", "or", "of", "in", "on", "to", "for", "with", "your", "why", "how",
        "new", "today", "latest", "news", "video", "viral", "trending", "shorts", "fyp", "technology", "tech"}


def tokens(text):
    return set(re.findall(r"[a-z0-9]+", str(text).lower())) - STOP


def fresh(stamp, now, hours=48):
    try:
        date = dt.datetime.fromisoformat(stamp)
        if date.tzinfo is None:
            return False
        return dt.timedelta(0) <= now - date <= dt.timedelta(hours=hours)
    except (ValueError, TypeError):
        return False


def refresh(cfg, now=None):
    options = cfg.get("discovery", {})
    if not options.get("enabled", False):
        return
    region = str(options.get("region", "IN")).upper()
    if not re.fullmatch(r"[A-Z]{2}", region):
        raise ValueError("Discovery region must be a two-letter country code")
    url = f"https://trends.google.com/trending/rss?geo={region}"
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        response = requests.get(url, timeout=(5, 15), headers={"User-Agent": "TechPopDaily/1.0"})
        response.raise_for_status()
        root = ET.fromstring(response.content[:2_000_000])
        trends = []
        for item in root.findall("./channel/item")[:100]:
            title = (item.findtext("title") or "").strip()
            try:
                observed = parsedate_to_datetime(item.findtext("pubDate") or "").isoformat()
            except (ValueError, TypeError):
                continue
            if title and fresh(observed, now):
                trends.append({"term": title, "observed_at": observed, "source_url": url})
        snapshot = {"fetched_at": now.isoformat(), "region": region, "signal": "Google search trends", "trends": trends}
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        pending = CACHE.with_suffix(".tmp")
        pending.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")
        pending.replace(CACHE)
        log(f"Discovery: {len(trends)} fresh search trends checked ({region})")
    except (requests.RequestException, ET.ParseError, OSError) as exc:
        log(f"Discovery trends unavailable ({type(exc).__name__}); using topic-specific metadata")


def package(script, cfg, snapshot=None, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    options = cfg.get("discovery", {})
    if snapshot is None:
        try:
            snapshot = json.loads(CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            snapshot = {}
    subject = tokens(script.get("topic", ""))
    narration = " ".join(s.get("text", "") for s in script.get("sentences", []))
    grounded = tokens(script.get("topic", "") + " " + narration)
    relevant = []
    if (options.get("enabled", False) and snapshot.get("region") == options.get("region", "IN")
            and fresh(snapshot.get("fetched_at"), now)):
        for trend in snapshot.get("trends", []):
            term = trend.get("term", "")
            words = tokens(term)
            if (words and words & subject and words <= grounded and len(term) <= 45
                    and fresh(trend.get("observed_at"), now) and trend.get("source_url", "").startswith("https://trends.google.com/")):
                relevant.append(trend)
    # Only configured, verified handles directly matching this video's topic.
    mentions = []
    for item in options.get("verified_mentions", []):
        handle = item.get("handle", "")
        if (re.fullmatch(r"@[A-Za-z0-9_.-]{3,30}", handle)
                and item.get("source_url", "").startswith("https://")
                and any(tokens(t) and tokens(t) <= subject for t in item.get("topics", []))):
            if handle not in mentions:
                mentions.append(handle)
    audio_query = quote("instrumental electronic curiosity tech")
    return {"trend_signal": "Google search trends; not YouTube hashtag rankings", "matched_trends": relevant[:2],
            "trend_hashtags": ["#" + re.sub(r"[^A-Za-z0-9]", "", t["term"]) for t in relevant[:1]],
            "mentions": mentions[:1],
            "audio": {"automatic_mix": "original or supplied licensed music under narration",
                      "trending_sound": "Select a currently available sound in the platform's Shorts/Reels audio picker before posting",
                      "search_url": f"https://www.youtube.com/results?search_query={audio_query}",
                      "rights_source": "https://support.google.com/youtube/answer/13053317"},
            "measurement": "Compare engaged views, viewed/swiped, retention, shares and comments at 48h and 7 days"}


def write_pack(video, meta):
    """Save the actual caption, tags and platform-only actions next to a render."""
    plan = meta.get("engagement_plan", {})
    trends = plan.get("matched_trends", [])
    lines = [f"# {meta['title']}", "", "## YouTube description", "", meta["description"], "",
             "## Search tags", "", ", ".join(meta["tags"]), "", "## First comment", "",
             meta.get("pinned_comment", ""), "", "Owner authorization enables automatic first comments and replies. Pin manually in Studio.", "",
             "## Trend evidence", "", "Signal: Google search interest, not a YouTube hashtag ranking."]
    lines += [f"- {t['term']} — {t['observed_at']} — {t['source_url']}" for t in trends]
    if not trends:
        lines.append("No fresh, relevant trend matched. Use the topic hashtags above.")
    lines += ["", "## Music", "", "The automatic master includes original or supplied licensed music.",
              "To use a platform-licensed trending song, choose a sound in the Shorts/Reels audio picker before publishing; keep the narration clear.",
              "The API uploader cannot select a platform sound. Do not download and bake in a commercial song without the required rights.",
              "", "## Instagram caption", "", meta["ig_caption"], "", "## Results", "",
              plan.get("measurement", "Measure actual audience results."), ""]
    destination = Path(video).with_suffix(".posting.md")
    destination.write_text("\n".join(lines), encoding="utf-8")
    return destination


if __name__ == "__main__":
    refresh(load_config())
