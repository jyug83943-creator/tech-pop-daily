"""Fresh tech news from RSS feeds -> article text the writer can quote.

Returns the same shape as script_gen.wiki_article():
    {"title", "url", "text", "source_name"}
"""
import calendar
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .common import log, user_agent

_NS = {"atom": "http://www.w3.org/2005/Atom", "content": "http://purl.org/rss/1.0/modules/content/"}

# A tech publication also publishes films, wildlife and shopping roundups.
# Publisher identity alone never establishes relevance to this channel.
_TECH = re.compile(r"\b(ai|artificial intelligence|software|hardware|computer|computing|"
                   r"smartphone|iphone|android|processor|gpu|cpu|semiconductor|browser|"
                   r"cybersecurity|robot|robotics|telecom|satellite|operating system|"
                   r"memory|data cent(?:er|re)|ssd|laptop|encryption|chip|chips)\b", re.I)


def relevant_headline(title: str, category: dict | None = None) -> bool:
    if not _TECH.search(title):
        return False
    name = (category or {}).get("name", "").lower()
    if "smartphone" in name or "mobile launch" in name:
        return bool(re.search(r"\b(iphone|phone|smartphone|android|galaxy|pixel)\b", title, re.I))
    if "ai tools" in name or "ai news" in name:
        return bool(re.search(r"\b(ai|artificial intelligence|chatgpt|gemini|claude|llm)\b", title, re.I))
    return True


def _parse_date(s: str):
    s = (s or "").strip()
    if not s:
        return None
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(s).timestamp()
    except (TypeError, ValueError):
        pass
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)", s)
    if m:
        return calendar.timegm(tuple(int(x) for x in m.groups()) + (0, 0, 0))
    return None


def fetch_feed(url: str, cfg: dict) -> list[dict]:
    r = requests.get(url, timeout=25, headers={"User-Agent": user_agent(cfg)})
    r.raise_for_status()
    root = ET.fromstring(r.content)
    items = []
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        items.append({"title": (it.findtext("title") or "").strip(), "url": link,
                      "ts": _parse_date(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date"))})
    for it in root.findall("atom:entry", _NS):
        link_el = it.find("atom:link[@rel='alternate']", _NS)
        if link_el is None:
            link_el = it.find("atom:link", _NS)
        link = (link_el.get("href") if link_el is not None else "") or ""
        items.append({"title": (it.findtext("atom:title", "", _NS) or "").strip(), "url": link.strip(),
                      "ts": _parse_date(it.findtext("atom:updated", "", _NS) or it.findtext("atom:published", "", _NS))})
    return [i for i in items if i["title"] and i["url"]]


def article_text(url: str, cfg: dict) -> str:
    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; " + user_agent(cfg) + ")"})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    for t in soup(["script", "style", "nav", "footer", "aside", "form", "header", "figure", "noscript"]):
        t.decompose()
    node = soup.find("article") or soup.find("main") or soup.body
    paras = [p.get_text(" ", strip=True) for p in (node.find_all("p") if node else [])]
    paras = [p for p in paras if len(p.split()) >= 8]
    return "\n".join(paras)


def fresh_articles(cfg: dict, used_urls: set, used_titles: set, limit: int = 12, category=None) -> list[dict]:
    """Newest-first list of unused headlines from all feeds (round-robin so one site doesn't dominate)."""
    max_age = float(cfg["sources"].get("news_max_age_hours", 72)) * 3600
    now = time.time()
    per_feed = []
    for url in cfg["sources"]["rss"]:
        try:
            items = fetch_feed(url, cfg)
        except Exception as e:  # noqa: BLE001
            log(f"  feed failed {urlparse(url).netloc}: {e}")
            continue
        items = [i for i in items if i["url"] not in used_urls and i["title"].lower() not in used_titles
                 and i["ts"] is not None and -300 <= now - i["ts"] <= max_age
                 and relevant_headline(i["title"], category)]
        items.sort(key=lambda i: -(i["ts"] or 0))
        for i in items:
            i["site"] = urlparse(i["url"]).netloc.replace("www.", "")
        per_feed.append(items[:6])
    out = []
    for rnd in range(6):
        for items in per_feed:
            if rnd < len(items):
                out.append(items[rnd])
    return out[:limit]


def load_article(item: dict, cfg: dict):
    try:
        text = article_text(item["url"], cfg)
    except Exception as e:  # noqa: BLE001
        log(f"  could not read {item['url']}: {e}")
        return None
    if len(text) < 900:
        return None
    return {"title": item["title"], "url": item["url"], "text": text[:14000], "source_name": item["site"]}
