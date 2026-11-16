"""Prepare complete, source-backed multipart stories and release parts two days apart."""
import copy
import datetime as dt
import hashlib
import json
import time

from . import script_gen, shorts_playbook
from .common import DATA, log

STATE = DATA / "episodes.json"
UTC = dt.timezone.utc
PLAN_SCHEMA = {"type": "OBJECT", "properties": {
    "episodes": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "angle": {"type": "STRING"}, "payoff": {"type": "STRING"}},
        "required": ["angle", "payoff"]}}}, "required": ["episodes"]}


def load_state():
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"active": None}


def save_state(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    pending = STATE.with_suffix(".tmp")
    pending.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    pending.replace(STATE)


def next_ready(state, now=None):
    active = state.get("active")
    if not active:
        return None
    now = now or dt.datetime.now(UTC)
    parts = active["parts"]
    for index, part in enumerate(parts):
        if part.get("published_at"):
            continue
        if index:
            previous = parts[index - 1]
            if not previous.get("published_at"):
                return None
            due = dt.datetime.fromisoformat(previous["published_at"]) + dt.timedelta(days=active["gap_days"])
            if now < due:
                return None
        script = copy.deepcopy(part["script"])
        if index and parts[index - 1].get("video_url"):
            script["episode"]["previous_url"] = parts[index - 1]["video_url"]
        return script
    return None


def release_risks(script, now=None):
    """Also protect explicit artifact and queue publishing from early sequels."""
    episode = script.get("episode")
    if not episode:
        return []
    active = load_state().get("active")
    if active and active["series_id"] != episode["series_id"]:
        if any(not part.get("published_at") for part in active["parts"]):
            return ["another multipart story is still pending"]
        active = None
    active = active or script.get("episode_plan")
    if not active:
        return ["multipart story plan is missing"]
    index = episode["part"] - 1
    if not 0 <= index < len(active["parts"]):
        return ["invalid episode number"]
    if index:
        previous = active["parts"][index - 1]
        if not previous.get("published_at"):
            return ["previous part has not been published"]
        due = dt.datetime.fromisoformat(previous["published_at"]) + dt.timedelta(days=active["gap_days"])
        if (now or dt.datetime.now(UTC)) < due:
            return [f"next part is not due before {due.isoformat()}"]
    return []


def build_series(cfg, history):
    """Verify every part before the first one can promise a next chapter."""
    base = script_gen.online_script(cfg, history)
    article = script_gen.wiki_article(base.get("wiki_title") or base["topic"], cfg)
    if not article:
        return None, base
    count = max(2, min(3, int(cfg["episodes"].get("parts", 2))))
    plan = script_gen.gemini_json(
        f"Plan exactly {count} distinct short episodes from this source. Each needs a complete, "
        "satisfying source-supported answer, one original light joke and a different main fact. "
        "No filler cliffhangers, invented causal links or repeated explanations. If the source cannot "
        "support that many episodes, return an empty episodes list. Give angle and payoff for each. "
        f"SOURCE: {article['text']}", PLAN_SCHEMA, cfg, temperature=0.55)
    briefs = plan.get("episodes", [])
    if len(briefs) != count:
        return None, base
    gap = max(1, min(2, int(cfg["episodes"].get("gap_days", 2))))
    identity = hashlib.sha256(f"{article['url']}|{time.time_ns()}".encode()).hexdigest()[:16]
    parts = []
    category = {"name": "hidden tech history multipart", "kind": "wiki", "origins": True}
    fmt = {"name": "multipart mini documentary", "brief": "One complete answer, natural humor, a real next chapter."}
    for index, brief in enumerate(briefs):
        opener = ("" if index == 0 else
                  f"This is part {index+1}: open on the strangest NEW fact, then name the earlier discovery in 4-6 words "
                  "so a viewer who missed part 1 is not lost. ")
        ending = (f"The NEXT PREPARED episode covers: {briefs[index+1]['angle']}. Deliver this part's full payoff, then "
                  f"make the LAST sentence (kind=cta) an open question that only part {index+2} answers, phrased from that "
                  f"angle without stating its answer, then 'Part {index+2} drops in {gap} days.' "
                  "Never say like, subscribe or follow."
                  if index + 1 < count else
                  "This is the FINAL part. Close the story with a callback to part 1's hook noun, then one value line such as "
                  "'New hidden tech origin every day.' Do not promise another part of this story.")
        teaser = (f"Episode {index+1}/{count}: {brief['angle']}. Complete payoff: {brief['payoff']}. "
                  f"{opener}{ending} Keep it self-contained for first-time viewers. Do not retell other parts. "
                  "Humor must be wordplay or a subjective reaction, not a new factual claim.")
        draft = script_gen._try_write(cfg, article, category, fmt, teaser)
        if draft and index + 1 < count and not _cliffhanger(draft):
            # An open part must hand the viewer to the next one: one retry, then the standalone fallback.
            log(f"Part {index+1} resolved its ending; asking for an open question that part {index+2} answers.")
            draft = script_gen._try_write(cfg, article, category, fmt, teaser + (
                " YOUR LAST DRAFT ENDED WITHOUT AN OPEN QUESTION. The final narration line must be a question "
                f"that only part {index+2} answers, followed by the release line."))
            if draft and not _cliffhanger(draft):
                draft = None
        if not draft:
            log("Multipart draft did not pass; using the verified standalone story instead.")
            return None, base
        script = script_gen._finish(draft, article, category, fmt, "Wikipedia")
        suffix = f" | P{index+1}"
        script["title"] = (script["title"] + suffix if len(script["title"] + suffix) <= 40
                           else base["label"].title() + f" Origins Part {index+1}")
        if not script["title"].endswith(suffix):
            script["title_style"] = "series"  # generated fallback title: keep it out of style learning
        script["label"] = base["label"][:16] + f" {index+1}/{count}"
        script["episode"] = {"series_id": identity, "part": index+1, "total_parts": count,
                             "gap_days": gap, "next_topic": briefs[index+1]["angle"] if index+1 < count else ""}
        script["topic"] = f"{article['title']} — Part {index+1}"
        parts.append({"script": script, "published_at": None, "video_url": None})
    return {"series_id": identity, "topic": article["title"], "gap_days": gap, "parts": parts}, base


def _cliffhanger(draft):
    return shorts_playbook.ending_is_cliffhanger([s.get("text", "") for s in draft.get("sentences", [])])


MAX_BLOCKED_ATTEMPTS = 2


def _blocked_attempts(history, topic):
    return sum(1 for v in history["videos"] if v.get("topic") == topic and v.get("upload_blocked")
               and not v.get("video_id"))


def prepare_script(cfg, history, persist=False):
    if not cfg.get("episodes", {}).get("enabled"):
        return script_gen.get_script(cfg, history)
    state = load_state()
    ready = next_ready(state)
    if ready and _blocked_attempts(history, ready["topic"]) >= MAX_BLOCKED_ATTEMPTS:
        # A part that keeps failing review wastes a slot every run and stalls the
        # series. Drop the series so fresh topics can publish.
        log(f"Part failed review {MAX_BLOCKED_ATTEMPTS}x; abandoning series '{state['active']['topic']}'.")
        state["active"] = None
        save_state(state)
        ready = None
    if ready and ready["topic"].split(" — Part ")[0].lower() in script_gen.rejected_topics(history):
        log("This episode failed quality review in this slot; trying a standalone without advancing the series.")
        return script_gen.get_script(cfg, history)
    if ready:
        log(f"Multipart story: part {ready['episode']['part']}/{ready['episode']['total_parts']}")
        return ready
    active = state.get("active")
    if active and any(not part.get("published_at") for part in active["parts"]):
        log("Next part is waiting for its release date; making a standalone Short.")
        return script_gen.get_script(cfg, history)
    try:
        active, base = build_series(cfg, history)
    except Exception as exc:
        log(f"Could not prepare a complete multipart story: {exc}")
        return script_gen.get_script(cfg, history)
    if not active:
        return base
    state["active"] = active
    if persist:
        save_state(state)
    script = next_ready(state)
    script["episode_plan"] = active
    return script


def mark_published(script, video_id=None, ig_id=None, now=None):
    episode = script.get("episode")
    if not episode or not (video_id or ig_id):
        return
    state = load_state()
    active = state.get("active")
    if not active or active["series_id"] != episode["series_id"]:
        active = copy.deepcopy(script.get("episode_plan"))
        if not active:
            raise ValueError("The multipart plan is missing; refusing to lose release order")
        state["active"] = active
    part = active["parts"][episode["part"] - 1]
    if not part.get("published_at"):
        part["published_at"] = (now or dt.datetime.now(UTC)).isoformat()
    if video_id:
        part["youtube_url"] = f"https://youtube.com/shorts/{video_id}"
        part["video_url"] = part["youtube_url"]
    if ig_id:
        part["instagram_id"] = ig_id
        # A clickable YouTube URL is the preferred previous-part link. Keep an
        # Instagram marker only when that is the sole published platform.
        part.setdefault("video_url", f"Instagram Reel {ig_id}")
    save_state(state)
