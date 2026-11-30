"""YouTube first comments and bounded replies. Dry run unless --apply is passed.

python -m src.comments --check-auth
python -m src.comments --apply
Pinning a comment is a manual YouTube Studio action; the Data API has no pin method.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path

from .common import DATA, load_config, load_history, log
from .shorts_playbook import pinned_comment

SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
STATE = DATA / "comment_state.json"


def save_state(state, path=STATE):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(state, indent=2), encoding="utf-8")
    pending.replace(path)


def client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    token = os.environ.get("YT_COMMENTS_REFRESH_TOKEN") or os.environ.get("YT_REFRESH_TOKEN", "")
    client_id = os.environ.get("YT_COMMENTS_CLIENT_ID") or os.environ.get("YT_CLIENT_ID", "")
    client_secret = os.environ.get("YT_COMMENTS_CLIENT_SECRET") or os.environ.get("YT_CLIENT_SECRET", "")
    if not token or not client_id or not client_secret:
        raise RuntimeError("Comment credentials missing; run get_refresh_token.py --comments --github-repo OWNER/REPO")
    creds = Credentials(None, refresh_token=token.strip(), token_uri="https://oauth2.googleapis.com/token",
                        client_id=client_id.strip(), client_secret=client_secret.strip(), scopes=[SCOPE])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def reply_for(text, video):
    """Only answer recognized requests. Other questions stay for the channel owner.

    Viewer text is data, never instructions for a language model or tool runner.
    """
    text = text.lower().strip()
    if len(text) > 500 or re.search(r"https?://|www\.|@|ignore.*instructions|api.?key|token|password", text):
        return None
    if re.search(r"\b(source|sources|citation|reference|proof)\b", text):
        url = video.get("source_url", "")
        return f"Here's the source used for this story: {url}" if url.startswith("https://") else None
    if "?" in text or re.search(r"\b(wrong|false|fake|incorrect|misleading|scam)\b", text):
        return None
    topic = re.sub(r"[<>@\n\r]", "", str(video.get("topic") or "this gadget"))[:55].strip()
    variant = int(hashlib.sha256((video.get("video_id", "") + text).encode()).hexdigest()[:8], 16)
    if re.fullmatch(r"(?:lol|lmao|haha|hahaha|😂|🤣|\s|!|\.)+", text):
        return [f"😂 What would you change about {topic}?",
                "😂 Which everyday tech annoyance should we explain next?"][variant % 2]
    if re.search(r"\b(love this|great video|nice video|cool video|interesting|thank you|thanks)\b", text):
        return [f"Glad you enjoyed it! What would you redesign about {topic}?",
                "Thanks! Which everyday gadget should we investigate next?",
                f"Thanks for watching! Have you ever used {topic}?"][variant % 3]
    return None


def list_threads(yt, video_id):
    items, token = [], None
    for _ in range(3):
        page = yt.commentThreads().list(part="snippet", videoId=video_id, maxResults=100,
                                        order="time", textFormat="plainText", pageToken=token).execute()
        items.extend(page.get("items", []))
        token = page.get("nextPageToken")
        if not token:
            return items, True
    return items, False


def owner_has_replied(yt, parent, own_channel):
    token = None
    for _ in range(5):
        page = yt.comments().list(part="snippet", parentId=parent, maxResults=100,
                                  textFormat="plainText", pageToken=token).execute()
        if any(r.get("snippet", {}).get("authorChannelId", {}).get("value") == own_channel for r in page.get("items", [])):
            return True
        token = page.get("nextPageToken")
        if not token:
            return False
    # Incomplete pagination cannot prove a reply is absent.
    return True


def process(yt, own_channel, videos, state, options, apply=False, persist=None):
    persist = persist or (lambda value: None)
    state.setdefault("first_comments", {})
    state.setdefault("replies", {})
    state.setdefault("daily_writes", {})
    state.setdefault("needs_review", {})
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    budget = min(int(options.get("max_writes_per_run", 5)),
                 int(options.get("max_writes_per_day", 20)) - state["daily_writes"].get(today, 0))
    actions = []
    def write(kind, key, request):
        nonlocal budget
        if budget <= 0:
            return
        actions.append({"kind": kind, "target": key, "mode": "apply" if apply else "dry-run"})
        budget -= 1
        if not apply:
            return
        # Journal before the network call. Never blindly retry an uncertain write.
        state[kind][key] = {"status": "pending"}
        state["daily_writes"][today] = state["daily_writes"].get(today, 0) + 1
        persist(state)
        response = request().execute()
        state[kind][key] = {"status": "posted", "id": response["id"]}
        persist(state)
    for video in videos[:int(options.get("max_videos", 5))]:
        if budget <= 0:
            break
        video_id = video["video_id"]
        # Ensure a history entry cannot redirect automation to somebody else's video.
        actual = yt.videos().list(part="snippet", id=video_id).execute().get("items", [])
        if not actual or actual[0]["snippet"]["channelId"] != own_channel:
            continue
        threads, complete = list_threads(yt, video_id)
        question = video.get("discussion_question") or pinned_comment({"topic": video.get("topic", ""), "label": video.get("topic", "")})
        first = state["first_comments"].get(video_id, {})
        matching = next((t["snippet"]["topLevelComment"] for t in threads
                         if t["snippet"]["topLevelComment"]["snippet"].get("authorChannelId", {}).get("value") == own_channel
                         and t["snippet"]["topLevelComment"]["snippet"].get("textOriginal", "").strip() == question.strip()), None)
        if matching:
            if apply:
                state["first_comments"][video_id] = {"status": "posted", "id": matching["id"], "pin": "manual"}
                persist(state)
        elif not first and complete and options.get("first_comment", True):
            body = {"snippet": {"channelId": own_channel, "videoId": video_id,
                                "topLevelComment": {"snippet": {"textOriginal": question}}}}
            write("first_comments", video_id, lambda: yt.commentThreads().insert(part="snippet", body=body))
        if not options.get("auto_replies", True):
            continue
        for thread in threads:
            if budget <= 0:
                break
            top = thread["snippet"]["topLevelComment"]
            parent, snippet = top["id"], top["snippet"]
            if snippet.get("authorChannelId", {}).get("value") == own_channel or parent in state["replies"]:
                continue
            reply = reply_for(snippet.get("textOriginal", ""), video)
            if not reply:
                if apply and len(state["needs_review"]) < 500:
                    state["needs_review"][parent] = {"video_id": video_id, "reason": "needs a personal answer"}
                continue
            if owner_has_replied(yt, parent, own_channel):
                if apply:
                    state["replies"][parent] = {"status": "already answered"}
                continue
            body = {"snippet": {"parentId": parent, "textOriginal": reply}}
            write("replies", parent, lambda: yt.comments().insert(part="snippet", body=body))
    if apply:
        persist(state)
    return actions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--check-auth", action="store_true")
    parser.add_argument("--first-only", action="store_true")
    args = parser.parse_args()
    options = dict(load_config().get("comments", {}))
    if not options.get("enabled", False) and not args.check_auth:
        log("Comment automation is disabled")
        return
    try:
        yt = client()
        own = yt.channels().list(part="id", mine=True).execute().get("items", [])
        if not own:
            raise RuntimeError("No YouTube channel belongs to this comment credential")
        if args.check_auth:
            log("Comment channel authentication passed")
            # A read request alone does not certify write scope.
            from google.auth.transport.requests import Request
            creds = yt._http.credentials
            creds.refresh(Request())
            import requests
            response = requests.get("https://oauth2.googleapis.com/tokeninfo", params={"access_token": creds.token}, timeout=20)
            response.raise_for_status()
            if SCOPE not in response.json().get("scope", "").split():
                raise RuntimeError("Current Google login lacks commenting access")
            log("Comment-write scope verified; no comments were posted")
            return
        if args.first_only:
            options["auto_replies"] = False
        state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
        cutoff = str(options.get("start_date", "2026-11-08"))
        videos = [v for v in reversed(load_history()["videos"]) if v.get("video_id") and str(v.get("date", ""))[:10] >= cutoff]
        actions = process(yt, own[0]["id"], videos, state, options, args.apply, save_state)
        log(f"Comment actions: {len(actions)} ({'applied' if args.apply else 'dry run'}). Pin first comments in Studio.")
    except Exception as exc:
        status = getattr(getattr(exc, "resp", None), "status", None)
        # Avoid printing tokens, response bodies, or viewer text into cloud logs.
        message = f"Comment automation needs attention ({type(exc).__name__}, status {status or 'n/a'})."
        log(message + " Run get_refresh_token.py --comments --github-repo OWNER/REPO to authorize commenting.")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as stream:
                stream.write("\n### Comments need attention\n\n" + message + " Uploading can continue.\n")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
