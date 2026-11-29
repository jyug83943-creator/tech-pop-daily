"""Group uploaded Shorts into topic/series playlists so a viewer who likes one gets a binge path.

python -m src.playlists            # dry run
python -m src.playlists --apply    # create playlists + add videos

Uses the comment credential (youtube.force-ssl covers playlist writes). Idempotent: a journal in
data/playlist_state.json records every add, and existing playlists are reused by title.
"""
import argparse
import json
import re

from .common import DATA, load_history, log, published

STATE = DATA / "playlist_state.json"
SUFFIX = " | Tech Pop Daily"
MAX_ADDS_PER_RUN = 15
START_DATE = "2026-11-01"


def playlist_title(video: dict) -> str:
    """Series playlist for multipart stories, otherwise one playlist per broad category."""
    ep = video.get("episode") or {}
    topic = str(video.get("topic", "")).strip()
    if ep.get("series_id") and topic:
        base = re.split(r"\s+[—-]\s+Part\s+\d+", topic)[0].strip()
        return f"{base}: the full story{SUFFIX}"[:150]
    category = re.sub(r"[^A-Za-z0-9 ,'&-]", "", str(video.get("category") or "")).strip()
    if not category:
        return f"Hidden tech history{SUFFIX}"
    words = category.split()[:6]
    while words and words[-1].lower().strip(",") in {"and", "of", "the", "with", "or"}:
        words.pop()
    return (" ".join(words).rstrip(",").capitalize() + SUFFIX)[:150]


def plan(videos: list[dict], state: dict, since: str = START_DATE) -> list[tuple[str, str]]:
    """(video_id, playlist_title) for videos not yet added, oldest first."""
    added = state.get("added", {})
    todo = []
    for v in videos:
        vid = v.get("video_id")
        if vid and vid not in added and str(v.get("date", ""))[:10] >= since:
            todo.append((vid, playlist_title(v)))
    return todo


def _existing(yt) -> dict:
    found, token = {}, None
    for _ in range(10):
        page = yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=token).execute()
        for item in page.get("items", []):
            found[item["snippet"]["title"]] = item["id"]
        token = page.get("nextPageToken")
        if not token:
            break
    return found


def apply(yt, todo, state, save=lambda s: None):
    state.setdefault("playlists", {})
    state.setdefault("added", {})
    if todo and not state["playlists"]:
        state["playlists"] = _existing(yt)
    for vid, title in todo[:MAX_ADDS_PER_RUN]:
        pid = state["playlists"].get(title)
        if not pid:
            body = {"snippet": {"title": title, "description": "Sourced, AI-voiced tech history Shorts. Subscribe for the next one."},
                    "status": {"privacyStatus": "public"}}
            pid = yt.playlists().insert(part="snippet,status", body=body).execute()["id"]
            state["playlists"][title] = pid
            save(state)
        yt.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
        state["added"][vid] = pid
        save(state)
        log(f"Playlist: {vid} -> {title}")
    return state


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    todo = plan(published(load_history()), state)
    log(f"Playlist adds pending: {len(todo)} ({'apply' if args.apply else 'dry run'})")
    if not args.apply:
        for vid, title in todo[:MAX_ADDS_PER_RUN]:
            log(f"  {vid} -> {title}")
        return
    from .comments import client
    save = lambda s: (STATE.parent.mkdir(parents=True, exist_ok=True), STATE.write_text(json.dumps(s, indent=2), encoding="utf-8"))
    apply(client(), todo, state, save)


if __name__ == "__main__":
    main()
