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
TAGS_CHARS_MAX = 480                   # YouTube caps tags at 500 chars (quotes and commas count); keep a margin
HEAD_TAGS = ("tech history", "technology", "history of technology", "shorts")
OPEN_LOOP_MAX_GAP = 90.0               # long-form: reopen curiosity at least this often (seconds of narration)
TITLE_STYLES = ("curiosity gap", "high stakes", "contrarian")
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


# Viewer-outcome lens: the six reasons people watch or buy anything online. Viewers care
# about the outcome they get, not the value the creator thinks they are giving. Each reel
# frames its source-backed fact as a payoff for ONE of these desires. The lens only picks the
# angle and the "why this matters to you" line; it never permits a new fact, promise or advice.
VIEWER_OUTCOMES = [
    {"name": "make money",
     "angle": "show how the fact connects to earning, a career skill, or how a company or person made money from it",
     "guard": "describe what happened only; never promise the viewer income and never give investment advice"},
    {"name": "save money",
     "angle": "show the cost the viewer can avoid or understand: why a device is priced the way it is, what it really costs, what to skip",
     "guard": "use only prices and costs the SOURCE gives; never invent a saving"},
    {"name": "save time",
     "angle": "show the shortcut, the faster way, or the reason something is slow, so the viewer gets minutes back",
     "guard": "only shortcuts or mechanisms the SOURCE documents"},
    {"name": "reduce effort",
     "angle": "show the easier way: the hidden feature, the design that does work for you, or why a task is harder than it should be",
     "guard": "only features or designs the SOURCE documents"},
    {"name": "earn status",
     "angle": "give the viewer a fact that makes them look smart when they repeat it to a friend; the insider detail most people get wrong",
     "guard": "the 'most people think' belief must be a common assumption, not an invented statistic"},
    {"name": "mitigate risk",
     "angle": "show the danger, mistake, scam, failure or privacy risk the viewer can now avoid, and the one thing to watch for",
     "guard": "no fear-mongering; state the risk at the size the SOURCE gives it"},
]


def viewer_outcome(seed_text: str, weight_map: dict | None = None) -> dict:
    """Stable per-topic pick of the viewer-outcome lens, tilted by measured views like hook_mechanism."""
    seed = int(hashlib.sha256(f"outcome|{seed_text}".encode()).hexdigest()[:12], 16)
    if weight_map:
        from . import learn
        return learn.pick(VIEWER_OUTCOMES, lambda o: o["name"], weight_map, seed)
    return random.Random(seed).choice(VIEWER_OUTCOMES)


def outcome_block(outcome: dict) -> str:
    """Writer rule: sell the outcome, not the information."""
    names = ", ".join(o["name"] for o in VIEWER_OUTCOMES)
    return (
        f"- Viewer outcome (psychology lens): people watch for one of six outcomes ({names}). "
        "They don't care about the information you think you're giving; they care about what they get. "
        f"This video's outcome is \"{outcome['name']}\": {outcome['angle']}. "
        "Make the hook and title promise that outcome, and add one plain 'why this matters to you' line "
        "that names what the viewer gains. "
        f"Guard: {outcome['guard']}. If the SOURCE cannot honestly support this outcome, use the closest "
        "one it does support instead of stretching the facts."
    )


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
        "- \"title_variants\": exactly 3 alternative titles, one per style: "
        f"{TITLE_STYLES[0]} (names the subject, withholds the surprising part the video answers), "
        f"{TITLE_STYLES[1]} (the concrete consequence the SOURCE records), "
        f"{TITLE_STYLES[2]} (the common belief the SOURCE corrects). Same {TITLE_MIN}-{TITLE_MAX} character limit, "
        "keyword first, only facts that are also in the narration and claims, no number the narration does not say.\n"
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
    if not is_final_part(script):
        # An open part hands the viewer to the next part instead of looping back on itself.
        nxt = script["episode"]["part"] + 1
        if not ending_is_cliffhanger([s.get("text", "") for s in sents]):
            notes.append(f"ending resolves everything; close on a source-backed question that only part {nxt} answers")
    elif not loop_echo(script):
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
    """At most 3 hashtags within 60 characters (Shorts rule), one per tier: broad, niche, branded.

    #shorts is the broad tag, the most specific topic tag is the niche one, and the configured series
    tag (extra_hashtags, e.g. #techhistory) is the branded one, so every Short also lands on the
    channel's own hashtag page. A second topic tag fills the slot only when no series tag is set.
    """
    topic = [f"#{re.sub(r'[^A-Za-z0-9]', '', t)}" for t in tags[:2]]
    series = [h for h in extra if h.lower() != "#shorts"]
    cands = ["#shorts"] + topic[:1] + series + topic[1:]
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
    if discussion.endswith("?") and len(discussion) <= 240 and not re.search(r"https?://|@|tomorrow|next part", discussion, re.I):
        return discussion
    topic = script.get("topic", "").lower()
    if "mouse" in topic:
        return "Would you daily-drive a wooden mouse if the electronics were modern?"
    if "usb" in topic:
        return "USB-A or USB-C: which do you still use more?"
    if "bios" in topic:
        return "Have you ever changed a BIOS setting, or do you leave it alone?"
    if any(word in topic for word in ("keyboard", " key")):
        return "Which keyboard key would you replace, and what would it do?"
    if any(word in topic for word in ("storage", "hard disk", "magnetic tape", "solid-state")):
        return "Which backup do you trust most: a drive, the cloud or both?"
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


# ── Title variants ──
def title_grounded(title: str, script: dict) -> bool:
    """Every number in the title is spoken in the narration, and the title shares a content word with it."""
    narration = " ".join(s.get("text", "") for s in script.get("sentences", []))
    spoken = set(re.findall(r"\d+", narration))
    if any(n not in spoken for n in re.findall(r"\d+", title)):
        return False
    words = _content_words(title)
    return not words or bool(words & _content_words(narration))


MAIN_TITLE_PRIOR = 2.0                 # the writer's own pick starts twice as likely as each variant


def choose_title(script: dict, weight_map: dict | None = None) -> dict:
    """Pick the upload title from the writer's main title and its 3 styled variants.

    Only titles that pass length and grounding compete. Among them the pick is a stable weighted
    draw: the main title has weight MAIN_TITLE_PRIOR, each variant 1.0, both multiplied by
    `weight_map` (learn.weights on history "title_style"). Variants must win sometimes, or views
    could never show which style works. The other valid titles are kept as `title_alternatives`.
    """
    main = {"style": "main", "title": clean_title(script.get("title", "")).strip()}
    pool = [main]
    for v in script.pop("title_variants", None) or []:
        if isinstance(v, dict) and str(v.get("title", "")).strip():
            pool.append({"style": str(v.get("style", "")).strip().lower() or "variant",
                         "title": clean_title(str(v["title"])).strip()})
    valid = [c for c in pool if title_ok(c["title"]) and title_grounded(c["title"], script)]
    chosen = valid[0] if valid else main
    if len(valid) > 1:
        weights = [(weight_map or {}).get(c["style"], 1.0) * (MAIN_TITLE_PRIOR if c["style"] == "main" else 1.0)
                   for c in valid]
        if sum(weights) > 0:
            seed = int(hashlib.sha256(f"title|{main['title']}".encode()).hexdigest()[:12], 16)
            chosen = random.Random(seed).choices(valid, weights=weights, k=1)[0]
    seen, alternatives = {chosen["title"].lower()}, []
    for c in valid:
        if c["title"].lower() not in seen:
            seen.add(c["title"].lower())
            alternatives.append(c)
    script["title"] = chosen["title"]
    script["title_style"] = chosen["style"]
    script["title_alternatives"] = alternatives[:2]
    return script


# ── Tiered tags ──
def keyword_tiers(script: dict, cfg: dict) -> dict:
    """Search keyword cluster for one Short, most specific tier first.

    long_tail: the topic plus multi-word writer tags (what a curious viewer types);
    niche: single-word writer tags; head: broad niche terms (config upload.head_tags);
    branded: channel name and handle, so the channel's own videos cluster together.
    """
    def norm(t):
        return re.sub(r"\s+", " ", str(t).replace("<", "").replace(">", "")).strip().lower()

    topic = norm(re.split(r"\s+[—-]\s+Part\s+\d", script.get("topic", ""))[0])
    tags = [norm(t) for t in script.get("tags", [])]
    channel = cfg.get("channel", {})
    raw = {"long_tail": [topic] + [t for t in tags if len(t.split()) >= 2],
           "niche": [t for t in tags if len(t.split()) == 1],
           "head": [norm(t) for t in cfg.get("upload", {}).get("head_tags", HEAD_TAGS)],
           "branded": [norm(channel.get("name", "")), norm(channel.get("handle", "")).lstrip("@")]}
    seen, tiers = set(), {}
    for name, items in raw.items():
        tiers[name] = []
        for t in items:
            if t and t not in seen:
                seen.add(t)
                tiers[name].append(t)
    return tiers


def tag_list(tiers: dict, budget: int = TAGS_CHARS_MAX) -> list[str]:
    """YouTube tags inside the character budget, interleaved so every tier survives.

    The first 4 long-tail and 3 niche tags go first, then head and branded, then the rest.
    A multi-word tag costs 2 extra characters (YouTube quotes it) and each tag after the first
    costs 1 for the comma.
    """
    lt, ni = tiers.get("long_tail", []), tiers.get("niche", [])
    order = lt[:4] + ni[:3] + tiers.get("head", []) + tiers.get("branded", []) + lt[4:] + ni[3:]
    out, used = [], 0
    for t in order:
        cost = len(t) + (2 if " " in t else 0) + (1 if out else 0)
        if t in out or used + cost > budget:
            continue
        out.append(t)
        used += cost
    return out


# ── Multipart cliffhangers and long-form open loops ──
# A line that leaves a question in the viewer's head (Zeigarnik effect): a question, a line that
# opens with "But", or a turn phrase. A heuristic for review notes, never a verdict on its own.
_TURN = re.compile(r"(^but\b|\bnot quite\b|\b(then|so) why\b|\buntil\b|\bthe real reason\b|\bturns out\b"
                   r"|\bthere was a catch\b|\bwhat nobody\b|\bnobody knew\b)", re.I)
_PART_POINTER = re.compile(r"\bpart (\d|two|three)\b", re.I)


def opens_loop(line: str) -> bool:
    line = line.strip()
    return "?" in line or bool(_TURN.search(line))


def is_final_part(script: dict) -> bool:
    """True for standalone Shorts and for the last part of a series."""
    ep = script.get("episode") or {}
    return not ep or ep.get("part", 1) >= ep.get("total_parts", 1)


def ending_is_cliffhanger(lines: list[str]) -> bool:
    """The last line, or the line before a 'Part 2 drops in 2 days.' pointer, leaves a question open."""
    lines = [x for x in lines if x.strip()]
    if not lines:
        return False
    last = lines[-1]
    if not _PART_POINTER.search(last):
        return opens_loop(last)
    return "?" in last or (len(lines) > 1 and opens_loop(lines[-2]))


def open_loop_gaps(timed_lines: list[tuple[float, str]], total: float,
                   max_gap: float = OPEN_LOOP_MAX_GAP) -> list[dict]:
    """Stretches of a long video longer than `max_gap` seconds in which no new loop opens.

    `timed_lines` holds (start second, narration). The start counts as the first loop (the hook).
    The end closes the last stretch, so a long tail with nothing left to wonder about is flagged too.
    """
    marks = [0.0] + [float(t) for t, text in timed_lines if opens_loop(text) and t > 0] + [float(total)]
    return [{"from": a, "to": b, "seconds": round(b - a, 1)} for a, b in zip(marks, marks[1:]) if b - a > max_gap]
