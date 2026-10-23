"""Uploads the finished Short to YouTube with the official Data API (free quota)."""
import os
import random
import time

from .common import log

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def credentials_present() -> bool:
    return all(os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def _clean(text: str, limit: int) -> str:
    text = text.replace("<", "").replace(">", "")
    return text[:limit].strip()


def build_metadata(script: dict, cfg: dict, credits: list[str]) -> dict:
    title = script["title"].strip()
    if "#shorts" not in title.lower() and len(title) <= 90:
        title = f"{title} #shorts"
    lines = [script.get("description", "").strip(), ""]
    if script.get("source_url"):
        lines.append(f"Source: Wikipedia – {script.get('wiki_title', '')} ({script['source_url']})")
    if credits:
        lines.append("Footage: Pexels (" + ", ".join(sorted(set(c for c in credits if c)))[:300] + ")")
    lines.append(f"New facts every day on {cfg['channel']['handle']} – subscribe so you don't miss one!")
    lines.append("")
    tags_ht = [f"#{t.replace(' ', '')}" for t in script.get("tags", [])[:3]]
    lines.append(" ".join(cfg["upload"].get("extra_hashtags", []) + tags_ht))
    desc = "\n".join(lines)
    tags, total = [], 0
    for t in script.get("tags", []) + ["facts", "shorts", "did you know", "fun facts"]:
        t = t.strip().replace("<", "").replace(">", "")
        if t and t.lower() not in (x.lower() for x in tags) and total + len(t) + 1 < 480:
            tags.append(t)
            total += len(t) + 1
    return {"title": _clean(title, 100), "description": _clean(desc, 4900), "tags": tags}


def upload_video(path, meta: dict, cfg: dict) -> str:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"].strip(),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"].strip(),
        client_secret=os.environ["YT_CLIENT_SECRET"].strip(),
        scopes=SCOPES,
    )
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    up = cfg["upload"]
    body = {
        "snippet": {
            "title": meta["title"],
            "description": meta["description"],
            "tags": meta["tags"],
            "categoryId": str(up.get("category_id", "27")),
            "defaultLanguage": up.get("language", "en"),
            "defaultAudioLanguage": up.get("language", "en"),
        },
        "status": {
            "privacyStatus": up.get("privacy", "public"),
            "selfDeclaredMadeForKids": bool(up.get("made_for_kids", False)),
            "containsSyntheticMedia": bool(up.get("contains_synthetic_media", False)),
            "embeddable": True,
        },
    }
    media = MediaFileUpload(str(path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp, retries = None, 0
    while resp is None:
        try:
            status, resp = req.next_chunk()
            if status:
                log(f"  uploaded {int(status.progress() * 100)}%")
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and retries < 6:
                retries += 1
                wait = 2 ** retries + random.random()
                log(f"  YouTube busy ({e.resp.status}), retrying in {wait:.0f}s")
                time.sleep(wait)
                continue
            raise
    return resp["id"]
