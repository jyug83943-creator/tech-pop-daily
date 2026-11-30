"""Uploads the finished Short to YouTube with the official Data API (free quota)."""
import os
import random
import time
from urllib.parse import quote_plus

import requests

from . import discovery, shorts_playbook
from .common import log

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def credentials_present() -> bool:
    return all(os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def _clean(text: str, limit: int) -> str:
    text = text.replace("<", "").replace(">", "")
    return text[:limit].strip()


def affiliate_link(script: dict, cfg: dict):
    aff = cfg.get("affiliate", {})
    # env var (GitHub secret) wins so the tag never has to be committed
    tag = (os.environ.get("AMAZON_IN_TAG") or aff.get("amazon_in_tag") or "").strip()
    if not (aff.get("enabled") and tag and not tag.startswith("YOUR-")):
        return None
    # exact product if the writer found one, else a generic search for the category
    query = (script.get("product") or "").strip()
    if not query:
        category = script.get("category", "")
        query = next((kw for name, kw in (aff.get("category_keywords") or {}).items()
                      if name.lower() in category.lower()), "")
    if not query:
        return None
    return f"https://www.amazon.in/s?k={quote_plus(query)}&tag={tag}"


def build_metadata(script: dict, cfg: dict, credits: list[str]) -> dict:
    promotion = discovery.package(script, cfg)
    hashtag_tags = ([h.lstrip('#') for h in promotion["trend_hashtags"]] +
                    [script.get("topic", "")] + script.get("tags", []))
    hashtags = shorts_playbook.hashtag_line(cfg["upload"].get("extra_hashtags", []), hashtag_tags)
    title = shorts_playbook.clean_title(script["title"])
    lines = [script.get("description", "").strip(), ""]
    episode = script.get("episode", {})
    if episode:
        lines += [f"Part {episode['part']} of {episode['total_parts']}."]
        if episode.get("previous_url"):
            lines += [f"Previous part: {episode['previous_url']}"]
        if episode.get("next_topic"):
            lines += [f"Next part: {episode['next_topic']} — planned {episode['gap_days']} days after this part."]
        lines.append("")
    link = affiliate_link(script, cfg)
    if link:
        lines += [f"Check the price: {link}", cfg["affiliate"].get("disclosure", "Affiliate link."), ""]
    if script.get("source_url"):
        lines.append(f"Source: {script.get('source_name', 'Wikipedia')} – {script.get('topic', '')} ({script['source_url']})")
    clean_credits = sorted(set(c for c in credits if c))
    if clean_credits:
        lines.append("Photo/video credits: " + "; ".join(clean_credits))
    if script.get("finance"):
        lines.append("Information only. This is not financial advice.")
    lines.append("This video uses an AI-generated voice.")
    strategy = cfg.get("content_strategy", {})
    lines.append(strategy.get("subscribe_message", "Subscribe for more technology stories.")
                 + f" {cfg['channel']['handle']}")
    lines.append("")
    lines.append(hashtags)
    if promotion["mentions"]:
        lines.append(" ".join(promotion["mentions"]))
    desc = "\n".join(lines)
    keywords = shorts_playbook.keyword_tiers(script, cfg)
    for trend in promotion["matched_trends"]:
        term = trend["term"].lower()
        if term not in keywords["long_tail"]:
            keywords["long_tail"].insert(0, term)
    tags = shorts_playbook.tag_list(keywords)
    # Instagram caption (links are not clickable there -> "link in bio")
    ig_tags = hashtags
    ig_lines = [script["title"].strip(), "", script.get("description", "").strip(), ""]
    if link:
        ig_lines += ["Link in bio for the price. " + cfg["affiliate"].get("disclosure", ""), ""]
    # Preserve the same source and licence trail on Instagram.
    if script.get("source_url"):
        ig_lines += [f"Source: {script['source_url']}"]
    if clean_credits:
        ig_lines += ["Photo/video credits: " + "; ".join(clean_credits)[:700]]
    ig_lines += ["This video uses an AI-generated voice.",
                 strategy.get("follow_message", "Follow for more technology stories.")
                 + f" {cfg['channel']['handle']}", "", ig_tags]
    return {"title": _clean(title, 100), "description": _clean(desc, 4900), "tags": tags,
            "ig_caption": "\n".join(ig_lines)[:2100], "affiliate_link": link,
            "pinned_comment": shorts_playbook.pinned_comment(script),
            "hashtags": hashtags,
            "keyword_cluster": keywords, "title_alternatives": script.get("title_alternatives", []),
            "engagement_plan": dict(promotion, first_comment=shorts_playbook.pinned_comment(script))}


def upload_video(path, meta: dict, cfg: dict) -> str:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    # Anti-spam pacing: a full day pushes this upload to the next day with room (src/pacing.py).
    # Callers record meta["publish_at"] after the upload, so later runs count it on its release day.
    try:
        from . import pacing
        from .common import load_history
        later = pacing.defer(meta, cfg, load_history())
    except Exception as e:  # noqa: BLE001 - pacing must never block an upload
        log(f"  pacing check skipped: {e}")
        later = None
    if later:
        log(f"  daily post cap reached; scheduling for {later}")
        meta["publish_at"] = later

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
    if meta.get("publish_at"):
        # Scheduled release: YouTube publishes a private upload at publishAt (RFC 3339, UTC).
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = meta["publish_at"]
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


# ───────────────────────── Instagram Reels (Graph API, resumable upload) ─────────────────────────
def instagram_present() -> bool:
    return all(os.environ.get(k, "").strip() for k in ("IG_USER_ID", "IG_ACCESS_TOKEN"))


def instagram_missing() -> list[str]:
    """Credential names only; safe to print without exposing secret values."""
    return [k for k in ("IG_USER_ID", "IG_ACCESS_TOKEN") if not os.environ.get(k, "").strip()]


def upload_instagram(path, meta: dict, cfg: dict) -> str:
    ver = cfg.get("instagram", {}).get("graph_version", "v23.0")
    uid = os.environ["IG_USER_ID"].strip()
    tok = os.environ["IG_ACCESS_TOKEN"].strip()
    base = f"https://graph.facebook.com/{ver}"
    size = os.path.getsize(path)
    r = requests.post(f"{base}/{uid}/media", timeout=60, data={
        "media_type": "REELS", "upload_type": "resumable", "caption": meta["ig_caption"],
        "share_to_feed": str(bool(cfg.get("instagram", {}).get("share_to_feed", True))).lower(),
        "access_token": tok})
    if r.status_code != 200:
        raise RuntimeError(f"Instagram container failed: {r.text[:300]}")
    j = r.json()
    cid = j["id"]
    uri = j.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{ver}/{cid}"
    with open(path, "rb") as f:
        ru = requests.post(uri, data=f, timeout=600, headers={
            "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)})
    if ru.status_code != 200:
        raise RuntimeError(f"Instagram file upload failed: {ru.text[:300]}")
    for _ in range(40):
        st = requests.get(f"{base}/{cid}", timeout=30, params={"fields": "status_code,status", "access_token": tok}).json()
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram processing failed: {st}")
        time.sleep(6)
    else:
        raise RuntimeError("Instagram processing timed out")
    pub = requests.post(f"{base}/{uid}/media_publish", timeout=60, data={"creation_id": cid, "access_token": tok})
    if pub.status_code != 200:
        raise RuntimeError(f"Instagram publish failed: {pub.text[:300]}")
    return pub.json()["id"]


def set_thumbnail(video_id: str, image_path) -> None:
    """Custom thumbnail (needs a phone-verified channel; callers treat failure as non-fatal)."""
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"].strip(),
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"].strip(),
                        client_secret=os.environ["YT_CLIENT_SECRET"].strip(), scopes=SCOPES)
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(image_path), mimetype="image/jpeg")).execute()
