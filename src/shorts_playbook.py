"""YouTube Shorts rules, taken from the claude-youtube skill (AgriciDaniel/claude-youtube).

Source files: .claude/skills/youtube/references/shorts-playbook.md,
retention-scripting-guide.md and seo-playbook.md, plus sub-skills/hook.md and shorts.md.

Used by script_gen (prompt + quality score), upload (title, hashtags, pinned comment)
and main (post-render check).  Pure functions, no network.
"""
import hashlib
import random
import re

# ── Numbers from the playbook ──
TITLE_MIN, TITLE_MAX = 20, 40          # visible title ~40 chars, optimal 20-40 / 4-6 words
HOOK_WORDS = (5, 7)                    # measured Kokoro pace: lands near 1-3 seconds
HOOK_MAX_SECONDS = 3.0
SCENE_MAX_SECONDS = 3.5                # visual change at least every ~3 seconds
HASHTAGS_MAX, HASHTAG_CHARS_MAX = 3, 60
DESC_LEAD_CHARS = 125                  # only the first 125 chars show in previews
SWEET_SPOT_SECONDS = (15, 60)
SHORTS_RPM = (0.01, 0.07)              # USD per 1,000 engaged views; finance niches up to ~0.30
SHORTS_RPM_FINANCE_MAX = 0.30

# The five hook mechanisms of the hook sub-skill, rewritten so they never need an
# invented quote or number: every one only re-orders facts that are in the SOURCE.
HOOK_TYPES = [
    {"name": "shock / contradiction",
     "device": "open with the source-backed fact that contradicts what most viewers assume, stated flatly with no hedging"},
    {"name": "problem / agitation",
     "device": "name an everyday annoyance or risk the viewer already knows, then show the source's surprising explanation or fix"},
    {"name": "story open",
     "device": "drop into one concrete moment from the source mid-action (a date, a device, a decision), no scene-setting"},
    {"name": "curiosity gap",
     "device": "state that something specific is true but withhold the 'why' or 'who' until the last 20 percent; never reveal it in the hook"},
    {"name": "proof first",
     "device": "open with the most striking verified number, date or record from the source, then promise what it means"},
]


def hook_mechanism(seed_text: str, weight_map: dict | None = None) -> dict:
    """Stable per-topic pick so redraws of the same article keep the same mechanism.

    `weight_map` (from learn.weights) tilts the pick toward mechanisms whose past Shorts drew more views.
    """
    seed = int(hashlib.sha256(f"hook|{seed_text}".encode()).hexdigest()[:12], 16)
    if weight_map:
        from . import learn
        return learn.pick(HOOK_TYPES, lambda h: h["name"], weight_map, seed)
    return random.Random(seed).choice(HOOK_TYPES)


def prompt_block(hook: dict) -> str:
    """Rules appended to the writer prompt."""
    return (
        f"- Hook mechanism: {hook['name']} - {hook['device']}.\n"
        f"- Shorts retention rules: the hook must be spoken in under {HOOK_MAX_SECONDS:.0f} seconds; every sentence is a new "
        "picture, so a visual change lands at least every 3 seconds; the strongest line comes last; the final line should make "
        "a replay feel natural. Never open with a greeting or the channel name.\n"
        f"- \"title\": {TITLE_MIN}-{TITLE_MAX} characters (4-6 words), main keyword in the first words, honest, no hashtags. "
        "Keep the main promise readable in compact mobile previews.\n"
        "- Prefer a concrete, source-backed title in the 30-40 character overlap when natural. "
        "The first frame should show the subject already in action; no fade or introductory logo. "
        "Deliver a specific final payoff, and connect it naturally to the opening. "
        "Use a relevant question instead of a generic like-and-subscribe line when a question fits.\n"
        "- Viral structure (source-backed only): sentence 2 raises the stakes or narrows the question instead of explaining; "
        "around the midpoint put one pattern interrupt (a surprising number, a reversal, a 'but' turn) so attention resets; "
        "open one loop in the hook and close it only in the last line; make the last line a reframe that sends the viewer "
        "back to sentence 1. Never promise a payoff the source does not deliver.\n"
        "- Edit for speech: remove filler, repeated setup and empty pauses in the script. "
        "Build purposeful visual beats about every 1.5-3 seconds using a new detail, comparison, "
        "caption emphasis or cutaway; allow evidence time to be read. Use problem-solution or "
        "before-after when the source supports it. Keep the final payoff connected to the opening.\n"
        f"- \"description\": two short sentences teasing the fact. Only the first {DESC_LEAD_CHARS} characters preview, so put the "
        "main keyword and the hook promise in the first sentence."
    )


# ── Scoring ──
def title_ok(title: str) -> bool:
    return TITLE_MIN <= len(title.strip()) <= TITLE_MAX


def hook_ok(hook: str) -> bool:
    return HOOK_WORDS[0] <= len(hook.split()) <= HOOK_WORDS[1]


_STOP = frozenset("that this with from have were been they their what when which about into than then them "
                  "your just more most only also very over after before there these those would could "
                  "follow daily updates facts".split())


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 4 and w not in _STOP}


def length_zone(total: float) -> str:
    """Descriptive duration bands, never a prediction of reach or revenue."""
    if total <= 18:
        return "punchy"
    if 30 <= total <= 45:
        return "medium"
    if 48 <= total <= 60:
        return "long"
    return "mid"


def loop_echo(script: dict) -> bool:
    """True when the closing line reuses a content word of the hook (a callback makes replays feel seamless)."""
    sents = script.get("sentences", [])
    if len(sents) < 2:
        return False
    return bool(_content_words(sents[0].get("text", "")) & _content_words(sents[-1].get("text", "")))


def has_receipt(sents: list[dict]) -> bool:
    """True when the first 3 sentences carry a checkable anchor: a number/year or a proper name after word 1."""
    for s in sents[:3]:
        words = s.get("text", "").split()
        if any(re.search(r"\d", w) for w in words):
            return True
        if any(w[:1].isupper() and w.lower().strip(".,!?\"'") not in {"i", "it", "this", "that", "the"} for w in words[1:]):
            return True
    return False


def keyword_in_lead(script: dict, description: str | None = None) -> bool:
    """Main title keyword (first content word) appears in the first 125 characters of the description."""
    words = [w for w in re.findall(r"[A-Za-z0-9]+", script.get("title", "")) if len(w) >= 4 and w.lower() not in _STOP]
    lead = (description if description is not None else script.get("description", ""))[:DESC_LEAD_CHARS].lower()
    return not words or words[0].lower() in lead


def ensure_keyword_lead(script: dict) -> str:
    """Description whose first 125 characters contain the title keyword (prefixes the clean title if missing)."""
    desc = script.get("description", "").strip()
    if keyword_in_lead(script, desc):
        return desc
    title = clean_title(script.get("title", ""))
    return f"{title}. {desc}".strip() if title else desc


def predict(script: dict, durs: list[float], total: float) -> dict:
    """Pre-upload check against the 'Viewed vs Swiped Away' drivers.

    Deliberately returns reasons, not a made-up percentage: the playbook asks for
    a justified prediction, and only real analytics can give the number.
    `risks` change the status; `notes` are advice only.
    """
    risks, fixes = [], []
    sents = script.get("sentences", [])
    if sents and not hook_ok(sents[0].get("text", "")):
        risks.append(f"hook is {len(sents[0].get('text', '').split())} words")
        fixes.append(f"cut the hook to {HOOK_WORDS[0]}-{HOOK_WORDS[1]} words")
    if durs and durs[0] > HOOK_MAX_SECONDS + 1:
        risks.append(f"hook runs {durs[0]:.1f}s")
        fixes.append("shorten sentence 1 so the hook lands inside 3s")
    long_scenes = [i + 1 for i, d in enumerate(durs) if d > SCENE_MAX_SECONDS + 1.5]
    if long_scenes:
        risks.append(f"scenes {long_scenes} run over {SCENE_MAX_SECONDS + 1.5:.0f}s with one picture")
        fixes.append("split those sentences or add motion/cutaway")
    if not title_ok(script.get("title", "")):
        risks.append(f"title is {len(script.get('title', ''))} chars (target {TITLE_MIN}-{TITLE_MAX})")
        fixes.append("tighten the title so it is not cut off on phones")
    notes = []
    zone = length_zone(total)
    if zone == "medium":
        notes.append("compare this length against the channel's own retention; duration alone does not predict reach")
    if not loop_echo(script):
        notes.append("closing line does not echo the hook, so a replay will not feel seamless")
    if sents and not has_receipt(sents):
        notes.append("no checkable anchor (year, number or proper name) in the first 3 sentences; add one source-backed detail for credibility")
    if not keyword_in_lead(script):
        notes.append("title keyword is missing from the first 125 description characters")
    from . import copyedit
    for issue in copyedit.lint(script)[:3]:
        where = f"sentence {issue['index'] + 1}: " if issue["index"] >= 0 else ""
        notes.append(f"copy edit - {where}{issue['message']}")
    status = "PASS" if not risks else "WARN"
    return {"status": status, "risks": risks, "fixes": fixes, "notes": notes, "seconds": round(total, 1),
            "length_zone": zone, "in_sweet_spot": SWEET_SPOT_SECONDS[0] <= total <= SWEET_SPOT_SECONDS[1]}


# ── Metadata helpers ──
def clean_title(title: str) -> str:
    """No '#shorts' in the title (it burns visible characters); the hashtag lives in the description."""
    t = re.sub(r"\s*#shorts\b", "", title, flags=re.I).strip()
    return t


def hashtag_line(extra: list[str], tags: list[str]) -> str:
    """1-5 hashtags, at most 60 characters in total (Shorts rule). #shorts first."""
    topic = [f"#{re.sub(r'[^A-Za-z0-9]', '', t)}" for t in tags[:2]]  # topic tags beat generic ones
    cands = ["#shorts"] + topic + [h for h in extra if h.lower() != "#shorts"]
    out, used = [], 0
    for h in cands:
        if len(h) < 2 or h.lower() in (x.lower() for x in out):
            continue
        if len(out) >= HASHTAGS_MAX or used + len(h) + (1 if out else 0) > HASHTAG_CHARS_MAX:
            continue
        out.append(h)
        used += len(h) + (1 if len(out) > 1 else 0)
    return " ".join(out)


def pinned_comment(script: dict) -> str:
    """Comment to pin: the script's closing question, or a simple opinion prompt."""
    sents = script.get("sentences", [])
    discussion = script.get("discussion_question", "").strip()
    if discussion.endswith("?") and len(discussion) <= 240 and not re.search(r"https?://|tomorrow|next part", discussion, re.I):
        return discussion
    topic = script.get("topic", "").lower()
    if "mouse" in topic:
        return "Would you daily-drive a wooden mouse if the electronics were modern?"
    last = sents[-1].get("text", "").strip() if sents else ""
    if last.endswith("?"):
        return last
    label = script.get("label", "").strip().title()
    return f"What would you change about {label.lower()} if you could redesign it?" if label else "Which everyday gadget deserves a redesign, and why?"


def related_video_suggestion(script, history):
    """Suggest a real published channel video for the manual Studio Related Video field."""
    words = _content_words(script.get("topic", "") + " " + script.get("title", ""))
    choices = [v for v in history.get("videos", []) if v.get("video_id")]
    if not choices:
        return None
    def score(video):
        overlap = len(words & _content_words(video.get("topic", "") + " " + video.get("title", "")))
        return overlap + (2 if script.get("category") and video.get("category") == script["category"] else 0)
    best = max(reversed(choices), key=score)
    if score(best) == 0:
        return None
    return {"video_id": best["video_id"], "title": best.get("title", ""),
            "url": f"https://youtube.com/shorts/{best['video_id']}", "apply_in": "YouTube Studio > Related Video"}
