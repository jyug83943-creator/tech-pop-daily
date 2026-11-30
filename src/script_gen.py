"""Writes the fact script.

Flow (online):
  1. Pick the next category + format (rotates so the channel covers everything).
  2. Gemini suggests Wikipedia articles that hold a surprising fact.
  3. The real article text is downloaded from Wikipedia.
  4. Gemini writes the voiceover ONLY from that text and quotes evidence for every claim.
  5. Code checks the evidence quotes really exist in the article (anti-hallucination guard).
If anything fails, a hand-checked fact from assets/fallback_facts.json is used instead.
"""
import json
import hashlib
import os
import random
import re
import time

import requests

from . import copyedit, ideas, learn, news, shorts_playbook
from .common import ASSETS, ROOT, log, user_agent

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
WIKI_API = "https://en.wikipedia.org/w/api.php"

_MISSING_MODELS: set[str] = set()
_COOLDOWN: dict[str, float] = {}  # model -> time.monotonic() when it may be tried again
FIN_HYPE = re.compile(r"\b(guaranteed|skyrocket|will (?:soar|surge|crash)|buy now|sell now|you should (?:buy|sell|invest)|get rich)\b", re.I)
BANNED = re.compile(r"\b(kill(ed|ing)?|murder|suicide|massacre|genocide|rape|terror|bomb(ing)?|war crime|abuse)\b", re.I)


# ───────────────────────────── Gemini ─────────────────────────────
def _cooldown_seconds(response) -> float:
    """How long to leave a rate-limited model alone: Retry-After, or longer for a daily quota."""
    try:
        wait = float(response.headers.get("Retry-After", ""))
    except (TypeError, ValueError):
        wait = 0.0
    if re.search(r"per ?day|daily", response.text or "", re.I):
        return 3600.0
    return min(max(wait, 60.0), 3600.0)


def gemini_json(prompt: str, schema: dict, cfg: dict, temperature: float = 0.9, timeout: float = 45) -> dict:
    key = os.environ.get("GEMINI_API_KEY", "").strip().lstrip("\ufeff")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }
    last = "no model tried"
    available = [m for m in cfg["gemini"]["models"] if m not in _MISSING_MODELS]
    ready = [m for m in available if _COOLDOWN.get(m, 0) <= time.monotonic()]
    if available and not ready:
        wait = max(1, int(min(_COOLDOWN[m] for m in available) - time.monotonic()) + 1)
        raise RuntimeError(f"Gemini failed: HTTP 429; all models cooling down, retry after {wait}s")
    for model in ready:
        for attempt in range(2):
            try:
                r = requests.post(GEMINI_URL.format(model=model), json=body, timeout=(15, timeout),
                                  headers={"x-goog-api-key": key})
            except requests.RequestException as e:
                last = f"{model}: {e}"
                time.sleep(3 * (attempt + 1))
                continue
            if r.status_code in (404,) or (r.status_code == 400 and "not found" in r.text.lower()):
                last = f"{model}: model not available"
                _MISSING_MODELS.add(model)
                break  # try next model
            if r.status_code == 429:
                # Quota is per model: go to the next model now and skip this one for a while.
                last = f"{model}: HTTP 429"
                _COOLDOWN[model] = time.monotonic() + _cooldown_seconds(r)
                break
            if r.status_code >= 500:
                last = f"{model}: HTTP {r.status_code}"
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code != 200:
                last = f"{model}: HTTP {r.status_code} {r.text[:300]}"
                break
            try:
                data = r.json()
                parts = data["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts)
                return json.loads(text)
            except (KeyError, IndexError, json.JSONDecodeError) as e:
                last = f"{model}: bad response ({e})"
                time.sleep(2)
        log(f"  Gemini {last}")
    raise RuntimeError(f"Gemini failed: {last}")


# ───────────────────────────── Wikipedia ─────────────────────────────
def wiki_article(title: str, cfg: dict):
    params = {
        "action": "query", "format": "json", "formatversion": 2, "redirects": 1,
        "prop": "extracts|pageprops|info", "explaintext": 1, "inprop": "url", "titles": title,
    }
    r = requests.get(WIKI_API, params=params, headers={"User-Agent": user_agent(cfg)}, timeout=30)
    r.raise_for_status()
    pages = r.json().get("query", {}).get("pages", [])
    if not pages:
        return None
    page = pages[0]
    if page.get("missing") or "disambiguation" in page.get("pageprops", {}):
        return None
    text = page.get("extract", "") or ""
    # drop reference-ish tail sections
    text = re.split(r"\n\s*(See also|References|External links|Further reading|Notes)\s*\n", text)[0]
    if len(text) < 1200:
        return None
    return {"title": page["title"], "url": page.get("fullurl", ""), "text": text[:14000]}


# ───────────────────────────── Rotation ─────────────────────────────
def cat_info(c) -> dict:
    return c if isinstance(c, dict) else {"name": c, "kind": "wiki"}


def pick_category_and_format(cfg: dict, history: dict, offset: int = 0):
    n = len(history["videos"]) + offset
    cats = [cat_info(c) for c in cfg["categories"]]
    fmts = cfg["formats"]
    enabled = cfg.get("content_strategy", {}).get("formats")
    if enabled:
        fmts = [f for f in fmts if f["name"] in enabled]
    # Explainer rotation only runs in categories that are explicitly built for it.
    explain_fmts = [f for f in cfg["formats"] if f.get("explainer")]
    fmts = [f for f in fmts if not f.get("explainer")]
    if not cats or not fmts:
        raise ValueError("At least one active category and format are required")
    rng = random.Random(n // len(cats))
    order = cats[:]
    rng.shuffle(order)
    category = order[n % len(cats)]
    if category.get("explain") and explain_fmts:
        return category, explain_fmts[(n * 7 + 3) % len(explain_fmts)]
    if not fmts:
        raise ValueError("At least one active category and format are required")
    fmt_weights = learn.weights(history, "format")
    if fmt_weights:
        return category, learn.pick(fmts, lambda f: f["name"], fmt_weights, n)
    fmt = fmts[(n * 7 + 3) % len(fmts)]
    return category, fmt


def used_urls(history: dict):
    return {v.get("source_url", "") for v in history["videos"] if v.get("source_url")}


def rejected_topics(history: dict):
    """Skip quality failures within this slot, without consuming future topics."""
    run_id = os.environ.get("TECHPOP_GENERATION_RUN")
    return {v["topic"].split(" — Part ")[0].lower() for v in history["videos"]
            if run_id and v.get("generation_run") == run_id
            and v.get("upload_blocked") and v.get("topic")}


def used_topics(history: dict):
    return {v.get("topic", "").split(" — Part ")[0].lower() for v in history["videos"]
            if v.get("topic") and not v.get("upload_blocked", False)} | rejected_topics(history)


# ───────────────────────────── Validation ─────────────────────────────
def _norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("–", "-").replace("—", "-")
    s = re.sub(r"[^a-z0-9%.' -]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def evidence_ok(quote: str, source_norm: str) -> bool:
    q = _norm(quote)
    if len(q) < 12:
        return False
    # Evidence must be a contiguous source fragment. Normalization only ignores
    # typography and punctuation; it does not permit paraphrased "quotes".
    return q in source_norm


def clean_sentence(s: str) -> str:
    s = s.replace("“", '"').replace("”", '"').replace("’", "'")
    s = re.sub(r"[#*_~`<>\[\]{}|\\]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def validate_script(script: dict, cfg: dict, source_text: str | None = None) -> list[str]:
    problems = []
    sents = script.get("sentences", [])
    if not 5 <= len(sents) <= 12:
        problems.append(f"needs 5-12 sentences, got {len(sents)}")
    words = sum(len(s["text"].split()) for s in sents)
    lo, hi = cfg["video"]["min_words"], cfg["video"]["max_words"]
    if not lo <= words <= hi:
        problems.append(f"needs {lo}-{hi} words, got {words}")
    for s in sents:
        if len(s["text"].split()) > 10:
            problems.append("a sentence exceeds 10 words and may hold one visual too long")
            break
    if sents and not shorts_playbook.hook_ok(sents[0].get("text", "")):
        problems.append("hook must contain 5-7 words")
    if not shorts_playbook.title_ok(script.get("title", "")):
        problems.append("title must contain 20-40 characters")
    if cfg.get("engagement", {}).get("humor", False):
        if sum(s.get("kind") == "humor" for s in sents) != 1:
            problems.append("include exactly one brief topic-specific humor sentence")
    full = " ".join(s["text"] for s in sents) + " " + script.get("title", "")
    if BANNED.search(full):
        problems.append("sensitive wording")
    if FIN_HYPE.search(full):
        problems.append("investment-advice wording")
    if source_text is not None:
        claims = script.get("claims", [])
        if len(claims) < 2:
            problems.append("no evidence given")
        else:
            src = _norm(source_text)
            ok = sum(1 for c in claims if evidence_ok(c.get("evidence", ""), src))
            if ok != len(claims):
                problems.append(f"only {ok}/{len(claims)} claims backed by the article")
    return problems


EXPLAIN_FLOWS = [
    {"name": "everyday example first", "hook": "open on a moment from daily life where this tech quietly works",
     "arc": "daily moment → the question it raises → plain-word explanation → source-backed detail → recap in one line",
     "pacing": "calm and clear, one idea per sentence, a beat of silence before the key word", "voice": "patient friend who explains simply"},
    {"name": "stuck-puzzle explainer", "hook": "pose the one question beginners always ask about this tech",
     "arc": "question → wrong guess → the simple rule → everyday analogy → what it means for you",
     "pacing": "question, pause, short answer, then one slower example", "voice": "friendly teacher who never uses jargon"},
    {"name": "before you press the button", "hook": "name what happens in the hidden second after a tap or click",
     "arc": "tap → step one → step two → step three → result in plain words",
     "pacing": "tight step-by-step counting beats, final step slower", "voice": "calm guide walking through a hidden process"},
]

SUSPENSE_FLOWS = [
    {"name": "ticking clue", "hook": "lead with the single most unsettling documented detail and hold its cause",
     "arc": "strange detail → clue one → clue two (the obvious answer fails) → quiet beat → cause revealed last",
     "pacing": "sentences get shorter as tension rises, then one slow line for the reveal", "voice": "low, hushed late-night narrator"},
    {"name": "the door that stayed locked", "hook": "name a question nobody could answer for years, in plain words",
     "arc": "unanswered question → failed attempts → turning point → the answer that was hiding in plain sight",
     "pacing": "slow build, sudden pivot at the turning point, short final line", "voice": "suspense-thriller narrator who never overacts"},
    {"name": "countdown to the reveal", "hook": "promise that the last line changes how the viewer sees the object",
     "arc": "promise → two ordinary facts → one that does not fit → the fit revealed in the final sentence",
     "pacing": "steady rhythm that tightens, reveal lands in the last three seconds", "voice": "calm storyteller with a secret"},
]


def draft_feedback(script: dict, cfg: dict, source_text: str) -> str:
    """Exact, countable notes on a rejected draft: per-line word counts, the lines to split and unbacked evidence."""
    sents = script.get("sentences", [])
    if not sents:
        return ""
    lo, hi = cfg["video"]["min_words"], cfg["video"]["max_words"]
    counts = [len(x["text"].split()) for x in sents]
    total = sum(counts)
    lines = [f"Your last draft, with word counts: total {total} (allowed {lo}-{hi})."]
    lines += [f"  {i + 1}. [{n}] {x['text']}" for i, (x, n) in enumerate(zip(sents, counts))]
    if total < lo:
        lines.append(f"Add {lo - total + 3} words: one more short sentence with a concrete SOURCE detail.")
    elif total > hi:
        lines.append(f"Remove {total - hi + 3} words: cut the weakest sentence or trim adjectives.")
    long_ones = [i + 1 for i, n in enumerate(counts) if n > 10]
    if long_ones:
        lines.append(f"Split sentence(s) {long_ones} into two sentences of 4-8 words each.")
    if counts and not shorts_playbook.hook_ok(sents[0]["text"]):
        lines.append(f"Sentence 1 has {counts[0]} words; rewrite it with exactly 6 words.")
    src = _norm(source_text)
    bad = [c.get("evidence", "") for c in script.get("claims", []) if not evidence_ok(c.get("evidence", ""), src)]
    if bad:
        lines.append("These evidence fragments are NOT word-for-word in the SOURCE; copy exact text or drop the claim "
                     "and its sentence: " + " | ".join(f'"{b[:90]}"' for b in bad[:3]))
    return "\n".join(lines) + "\n"


def creative_direction(article_title: str, fmt_name: str, explain: bool = False) -> dict:
    """Stable creative brief: different subjects get different story mechanics."""
    seed = int(hashlib.sha256(f"{article_title}|{fmt_name}".encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)
    flows = EXPLAIN_FLOWS if explain else [
        {"name": "cold-open mystery", "hook": "show the strange object or result before naming it",
         "arc": "unexplained image → two clues → false assumption removed → late identity reveal",
         "pacing": "short-short-long beats, then a one-line reveal", "voice": "curious investigator"},
        {"name": "reverse timeline", "hook": "open in the present with an old technology still at work",
         "arc": "modern result → step backward → origin moment → return to today",
         "pacing": "fast opening, measured history, sharp present-day payoff", "voice": "confident documentarian"},
        {"name": "myth trial", "hook": "state the familiar belief as a question, not a fact",
         "arc": "popular claim → source evidence → complication → precise verdict",
         "pacing": "rapid claim, slower evidence, decisive ending", "voice": "fair-minded fact checker"},
        {"name": "object biography", "hook": "introduce one physical object through its strangest feature",
         "arc": "object close-up → original problem → design choice → modern legacy",
         "pacing": "steady discovery with one visual change per sentence", "voice": "enthusiastic museum guide"},
        {"name": "cause withheld", "hook": "lead with a surprising documented outcome",
         "arc": "outcome → failed guesses → mechanism → cause revealed near the end",
         "pacing": "escalating clues with increasingly shorter lines", "voice": "playful puzzle setter"},
        {"name": "number ladder", "hook": "open with the smallest or strangest verified number",
         "arc": "number → concrete scale → larger consequence → strongest number last",
         "pacing": "crisp numerical beats separated by plain-language context", "voice": "excited explainer"},
        {"name": "split-screen contrast", "hook": "put the old and modern versions side by side immediately",
         "arc": "then versus now → one similarity → key difference → surprising surviving link",
         "pacing": "alternating old/new beats with a pause before the connection", "voice": "visual storyteller"},
        {"name": "chain reaction", "hook": "begin with the final consequence without exaggerating it",
         "arc": "consequence → decision → technical constraint → origin of the chain",
         "pacing": "each sentence reveals one earlier link", "voice": "precise dramatic narrator"},
        {"name": "three doors", "hook": "offer three plausible explanations visually",
         "arc": "three possibilities → eliminate one → eliminate another → sourced answer",
         "pacing": "quick options followed by a clean reveal", "voice": "interactive host"},
        {"name": "mini documentary", "hook": "open on a specific date, place, or prototype",
         "arc": "scene setting → problem → breakthrough → overlooked consequence",
         "pacing": "cinematic opening, brisk middle, reflective final beat", "voice": "compact documentary narrator"},
    ]
    if not explain:
        flows = flows + SUSPENSE_FLOWS * 2  # suspense is a channel signature: ~half of non-explainer reels
    flow = dict(rng.choice(flows))
    flow.update({
        "cta": rng.choice([
            "end on a two-option question about this exact object (old design or new design?)",
            "end by challenging viewers to spot the quirk on the device they own",
            "end on whether the odd design choice was brilliant or a mistake",
            "end with one line promising a new everyday-tech origin every day",
            "end on a callback to the hook's exact noun, then a one-line promise of tomorrow's discovery",
        ]),
        "visual_rhythm": rng.choice([
            "macro detail, wide context, human reaction, product detail",
            "archive-like image, modern comparison, close-up mechanism, scale shot",
            "person using tech, interface detail, physical component, real-world consequence",
        ]),
    })
    return flow


def quality_score(script: dict) -> tuple[int, list[str]]:
    """Score retention/originality signals without making unsupported factual judgments."""
    sents = script.get("sentences", [])
    if not sents:
        return 0, ["missing sentences"]
    score, misses = 15, []
    hook = sents[0].get("text", "")
    hook_n = len(hook.split())
    if 5 <= hook_n <= 7:
        score += 12
    else:
        misses.append("make the hook 5-7 words")
    if not re.match(r"(?i)^(did you know|imagine|in today|hey|hello|welcome)", hook):
        score += 8
    else:
        misses.append("replace the generic opening")
    lengths = [len(x.get("text", "").split()) for x in sents]
    if max(lengths) - min(lengths) >= 6 and len(set(lengths)) >= 4:
        score += 10
    else:
        misses.append("vary sentence rhythm more")
    visuals = [_norm(x.get("visual", "")) for x in sents if x.get("visual")]
    if visuals and len(set(visuals)) / len(visuals) >= 0.8:
        score += 12
    else:
        misses.append("use distinct literal visual searches for each beat")
    callouts = [x.get("onscreen", "").strip() for x in sents if x.get("onscreen", "").strip()]
    if 2 <= len(callouts) <= 3 and all(2 <= len(x.split()) <= 5 and len(x) <= 32 for x in callouts):
        score += 8
    else:
        misses.append("use exactly 2-3 concise knowledge callouts")
    ending = sents[-1].get("text", "").lower()
    if shorts_playbook.loop_echo(script) or re.search(r"\b(follow|subscribe|every day|daily|part \d)\b", ending):
        score += 10
    else:
        misses.append("end with a natural callback or one relevant follow invitation")
    if shorts_playbook.title_ok(script.get("title", "")):
        score += 7
    else:
        misses.append(f"make the title {shorts_playbook.TITLE_MIN}-{shorts_playbook.TITLE_MAX} characters with the keyword first")
    label_n = len(script.get("label", ""))
    if 5 <= label_n <= 22:
        score += 6
    else:
        misses.append("make the label short and meaningful")
    craft, craft_misses = copyedit.craft_score(script)
    score += craft
    misses.extend(craft_misses)
    return min(score, 100), misses


# ───────────────────────────── Online writer ─────────────────────────────
CANDIDATE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "candidates": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "wikipedia_title": {"type": "STRING"},
                    "fact_teaser": {"type": "STRING"},
                },
                "required": ["wikipedia_title", "fact_teaser"],
            },
        }
    },
    "required": ["candidates"],
}

SCRIPT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "usable": {"type": "BOOLEAN"},
        "label": {"type": "STRING"},
        "title": {"type": "STRING"},
        "sentences": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "text": {"type": "STRING"},
                    "visual": {"type": "STRING"},
                    "emoji": {"type": "STRING"},
                    "onscreen": {"type": "STRING"},
                    "kind": {"type": "STRING", "enum": ["fact", "humor", "cta"]},
                },
                "required": ["text", "visual", "emoji", "onscreen", "kind"],
            },
        },
        "claims": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {"claim": {"type": "STRING"}, "evidence": {"type": "STRING"}},
                "required": ["claim", "evidence"],
            },
        },
        "description": {"type": "STRING"},
        "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
        "product": {"type": "STRING"},
        "discussion_question": {"type": "STRING"},
        "title_variants": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {"style": {"type": "STRING", "enum": list(shorts_playbook.TITLE_STYLES)},
                               "title": {"type": "STRING"}},
                "required": ["style", "title"],
            },
        },
    },
    "required": ["usable", "label", "title", "sentences", "claims", "description", "tags", "product"],
}


def _candidates(cfg, category, history):
    used = sorted(used_topics(history))[-250:]
    people = category.get("people")
    who = ("- Living public figures are allowed, but ONLY for documented career, business or technology facts. "
           "No health, family, relationships, scandal, rumours or controversy.\n") if people else \
          "- Avoid living people.\n"
    strategy = cfg.get("content_strategy", {})
    angles = strategy.get("priority_angles", []) if category.get("origins") else []
    leads = strategy.get("research_leads", []) if category.get("origins") else []
    if category.get("explain"):
        strategy_text_explain = ("\nThis is an EXPLAINER video: pick articles about one core tech CONCEPT a beginner uses daily "
                                 "(Wi-Fi, RAM, encryption, cloud storage, GPS, QR codes, compression, cache, Bluetooth, CAPTCHA...). "
                                 "The article must define the concept and how it works in enough detail to teach it simply.\n")
    else:
        strategy_text_explain = ""
    strategy_text = strategy_text_explain
    if strategy.get("niche"):
        strategy_text += "\nEditorial niche: " + strategy["niche"] + ".\n"
    if angles:
        strategy_text += "\nPrioritize these editorial angles (not verified performance winners):\n" + "\n".join(f"- {x}" for x in angles)
    if leads:
        strategy_text += "\nTreat these only as research leads, not facts:\n" + "\n".join(f"- {x}" for x in leads)
    bank = ideas.leads_for(category["name"], set(used), n=4, seed=len(history["videos"]))
    if bank:
        strategy_text += ("\nUnused article ideas for this category. Research leads only: pick one only if its article "
                          "supports the angle, otherwise ignore it:\n"
                          + "\n".join(f"- {b['article']}: {b['angle']}" for b in bank))
    prompt = f"""You are the head writer of "{cfg['channel']['name']}", a YouTube Shorts / Instagram Reels series about {strategy.get('series', 'technology history')}.

Category for the next video: {category['name']}

Suggest 10 different, specific English Wikipedia article titles. Each article must contain one genuinely surprising, verifiable fact that a general audience would love and share.
- Prefer concrete subjects (one company, device, chip, protocol, invention, person's career) over broad topics.
{who}- Avoid violence, tragedies, politics, religion, medical advice and anything commonly mistaken as true.
- Prefer a subject with a strong physical before-and-after visual: an old device, mechanism, storage medium, interface, or prototype beside its modern descendant.
- Never assume a popular origin story is true. Prefer an article that can correct a myth when the evidence is disputed.
- Reject sensational angles that depend on an unsupported cause, motive, price tag, superlative, or historical connection.
{strategy_text}
- Do NOT suggest any of these already covered titles: {json.dumps(used)}
Return exact article titles as they appear on English Wikipedia."""
    data = gemini_json(prompt, CANDIDATE_SCHEMA, cfg, temperature=1.0)
    return data.get("candidates", [])


def _write_from_article(cfg, article, category, fmt, teaser, direction, feedback=""):
    src_name = article.get('source_name') or 'Wikipedia'
    extra = []
    if category.get('rumour'):
        extra.append('- This is about unconfirmed reports. Say clearly that it is a rumour or leak, attribute it to the source, and never present it as confirmed.')
    if category.get('finance'):
        extra.append('- Share company information only. Never say a stock will rise or fall and never tell anyone to buy, sell or invest. End the video with: This is not financial advice.')
    if category.get('people'):
        extra.append('- Only documented career/business/technology facts about public figures. No gossip, health, family or invented quotes.')
    extra.append('- Never invent or paraphrase direct quotes from people; no quotation of anyone unless it is word-for-word in the SOURCE.')
    extra.append('- "product": if the video is about one specific buyable gadget (phone, laptop, RAM kit, GPU...), give its plain name (e.g. "Samsung Galaxy S26"); otherwise an empty string.')
    extra_rules = chr(10).join(extra)
    vis_rule = 'People and company names ARE allowed in visual queries (they are searched on Wikimedia Commons).' if category.get('people') else 'No names of people in visual queries.'
    lo, hi = cfg["video"]["min_words"], cfg["video"]["max_words"]
    # Leave a small validation margin without allowing narrow configurations
    # to produce an inverted target such as 80-75 words.
    margin = min(5, max(0, (hi - lo - 8) // 2))
    target_lo, target_hi = lo + margin, hi - margin
    hook = shorts_playbook.hook_mechanism(f"{article['title']}|{fmt['name']}", cfg.get("_hook_weights"))
    outcome = shorts_playbook.viewer_outcome(article['title'], cfg.get("_outcome_weights"))
    series = cfg.get("content_strategy", {}).get("series", "technology history")
    humor_rule = ("Include exactly one short, original, topic-specific joke or playful aside. "
                  "Mark that sentence kind=humor. Prefer wordplay or an obviously subjective reaction. "
                  "Never invent a quote, comparison, number, event, motive or product capability for a joke. "
                  "Keep the joke inside the word budget and let the narration sound like a relaxed storyteller."
                  if cfg.get("engagement", {}).get("humor", True) else "")
    if humor_rule:
        humor_rule += (f" Humor is the signature of this series. Comic device for this reel: "
                       f"{cfg.get('engagement', {}).get('humor_mode', 'dry understatement')}. "
                       "Build a tiny setup before the humor sentence and deliver a short punchline after the viewer "
                       "understands the real fact. Make the joke about this specific device or design quirk. "
                       "Avoid generic AI jokes, insults, forced slang and repeated punchlines. "
                       "The last payoff may echo the joke, but must still answer the opening promise.")
    if fmt.get("explainer"):
        mode_rules = f"""
EXPLAINER MODE (teach one tech concept to a total beginner):
- Teach exactly ONE idea. Use plain words a 12-year-old knows; define any technical word the moment it appears, in under 8 words.
- Include one everyday example (a daily-life situation the viewer has lived). Introduce it with "Think of it like..." or "It's like...". Such an analogy is a teaching aid, not a factual claim: keep it free of numbers, dates and invented specifics, and do not list it in "claims".
- Build real understanding: what it is, how it works in one simple step chain, why it matters to the viewer. Every factual statement still comes from the SOURCE.
- Finish with a short recap the viewer can repeat to a friend. It may only restate facts already in the SOURCE.
- Suspense still applies: open on the question the viewer secretly wonders, and hold the clean answer until the middle.
- HARD LIMITS still apply to explainers, and teaching must fit inside them: {target_lo}-{target_hi} words in total, 6-9 sentences, EVERY sentence at most 10 words (split long definitions into two short sentences), sentence 1 exactly 5-7 words, title 20-40 characters. Teach ONE idea only. Aim for 8 sentences of 7-8 words each (about {(target_lo + target_hi) // 2} words): fewer than {target_lo} words is rejected, so add a concrete SOURCE detail rather than stopping early.
- Every factual sentence needs a matching claim with evidence copied word-for-word from the SOURCE. If a sentence is only the everyday analogy, mark it kind=fact but leave it out of claims and keep it free of facts.
- Sound like a friend talking, not a citation: never say "Wikipedia records", "according to the article" or similar in explainers.
- Hook: a 6-word question with the concept's everyday object in it (e.g. "How does a scratched QR code scan?"). Count: exactly 5-7 words.
- If you add a follow line (kind=cta), promise the explainer series, e.g. "Follow for one tech idea made simple daily." Never promise tech history or origins here.
- Fewer, simpler claims are safer: copy each evidence fragment exactly as it appears in the SOURCE (same words, same order), never stitched from two places.
- SHAPE EXAMPLE (structure and length only; its topic and facts are NOT in your SOURCE, never reuse them). 8 sentences, 60 words, word count per line in brackets:
  1. Why is the second visit faster? [6] (hook: the question)
  2. Your browser quietly keeps a copy of pages. [8] (what it does)
  3. That saved copy is called a cache. [7] (jargon defined)
  4. Think of it like a kitchen shelf. [7] (everyday example)
  5. You keep salt close, not in the warehouse. [8] (example continued)
  6. So the browser skips the long trip. [7] (how it works)
  7. Fetching from the shelf takes far less time. [8] (why it matters)
  8. Next time a page loads fast, thank the cache. [9] (recap, kind=humor, loops to the hook)"""
    else:
        mode_rules = """
SUSPENSE MODE (every reel): treat the story like a mini thriller. Open a question in sentence 1 and do not answer it until the last third. Tighten sentences as tension rises, use one quiet short line right before the reveal, and make the reveal land in the final 3-5 seconds. Tension comes from withheld true context, never from fear, exaggeration or invented drama."""
    prompt = f"""Write the voiceover for a vertical YouTube Short on the channel "{cfg['channel']['name']}".{mode_rules}
Use ONLY facts stated in the SOURCE (an article from {src_name}: "{article['title']}"). Never add outside facts or numbers.
Series promise: {series}. A viewer should know what related discovery subscribing will bring.
TITLE EVIDENCE (this channel's own view counts, ~1000 vs ~100): the best titles name ONE concrete physical object and a surprising, specific claim, e.g. "Your IBM PC keyboard hides a calculator", "MagSafe Came From Deep Fryers", "The first computer mouse was made of wood". Weak titles are vague: "The Hidden History of X", "X Origin Revealed", "X Origin Story". Always put the object plus the odd detail in the title, and address the viewer ("Your ...") when the fact is true of a device they own. Never use "Hidden History", "Origin Revealed" or "Origin Story" in a title.
Tone: deep-voiced, conversational, curious and lightly witty. Use natural contractions and punctuation.
Target runtime is 22-30 seconds with a four-part arc: immediate hook (0-3s), context and tension,
the main reveal, then a short callback that flows into the opening. Timings are editorial targets,
not instructions to speed up a supplied recording. Keep humor central without replacing the reveal.
{humor_rule}
Angle to look for: {teaser}
Format: {fmt['name']} — {fmt['brief']}
Creative direction for THIS video:
- Flow identity: {direction['name']}
- Hook device: {direction['hook']}
- Story arc: {direction['arc']}
- Pacing: {direction['pacing']}
- Narrator mode: {direction['voice']}
- Interaction: {direction['cta']}
- Suggested visual rhythm: {direction['visual_rhythm']}

Writing rules:
- {target_lo}-{target_hi} words in total, 6-10 sentences, each sentence 4-10 words. Spoken English, simple words, energetic, curious, friendly. Split any longer thought into two visual beats.
- Sentence 1 is a specific 5-7 word curiosity hook that stops the scroll in about 3 seconds at the actual voice speed. Never start with "Did you know", "Imagine", "In today's video", or a generic greeting.
- The first visual must show the concrete contradiction immediately: old versus modern hardware, an unusual mechanism, or the object whose origin is being questioned. Do not begin with generic typing, server-room, or smartphone filler when a more specific subject is available.
- Do not reveal every key detail in the hook. Build context and tension after the hook, deliver the core insight around seconds 13-22 of a 22-30 second story, and reserve the ending for a short callback. These are approximate story beats; do not withhold the answer beyond the ending.
- Make the ending loop smoothly back into sentence 1 whenever it can sound natural: the final thought should set up, complete, or reframe the opening so a replay feels continuous. Never force a confusing loop or repeat the hook word-for-word.
- Make every sentence earn its place: hook, clue, escalation, reveal, consequence, or interaction. Remove throat-clearing, repeated facts, vague hype, and filler transitions.
- Create curiosity with withheld context, not deception. Each new sentence must answer one question while opening the next; the late reveal must fully satisfy the promise made by the hook.
- Credibility ("receipts"): within the first three sentences, plant one verifiable anchor taken from the SOURCE (a year, a named person, company or device, or a measured number) so the viewer feels the claim is checkable. Attribute the central claim once in plain speech ("{src_name} records that...") only if it fits in the word budget. Use exact qualifiers ("about", "reportedly", "according to") whenever the source does. Never sound more certain than the source. Say what the source documents ("records", "describes", "reports"); never imply the narrator tested, used, saw or verified anything personally. Keep the hook's count or number consistent with every later mention.
- Intrigue ladder: sentence 1 opens ONE specific question the viewer wants answered (not a vague teaser). Around the middle, add a turn that breaks the viewer's first guess ("But that was not the real reason", only if the SOURCE supports it) so the question deepens instead of stalling. When the source allows, voice the plausible wrong guess once, as a quick pick-a-side beat, before the reveal; it invites replies without a begging call to action. Close with the answer plus one concrete detail the viewer can repeat to a friend.
- Deliver the single strongest fact in the plainest, shortest words, with no hype adjectives ("incredible", "insane"); understatement makes a verified fact feel more credible, and the surprise carries itself.
- Follow this video's assigned flow identity instead of defaulting to the same hook-explanation-summary formula. Let sentence lengths, transitions, and visual scale reflect its assigned pacing and narrator mode.
- Vary sentence rhythm: mix very short punch lines with explanatory lines. Use one vivid comparison to everyday things only when the source supports both sides of it.
- Deliver the promised answer before the ending. Use one short, natural invitation to subscribe or follow for the related discovery. A compact niche-specific follow strip is added by the editor, so never recite a list of commands. Mark the invitation kind=cta and factual sentences kind=fact. Never tease another part unless the episode brief explicitly provides it.
- No lists, emojis, hashtags, URLs, brackets or abbreviations inside the sentences. Write numbers as digits or words the way a narrator would say them.
- For every sentence also give:
  "visual": a 2-6 word literal archival-media query naming the actual device or mechanism (e.g. "Engelbart wooden computer mouse", "Apollo guidance computer core rope"). Prefer relevant historical photos over generic stock footage. Keep the specific subject name in each query. {vis_rule}
  "emoji": one emoji that fits the sentence.
  "onscreen": usually an empty string. For EXACTLY 2 or 3 of the strongest sentences, provide a 2-5 word knowledge card (max 32 characters) containing its key number, contrast, mechanism, or takeaway. It must add learning value, not repeat the headline.
- "label": an ALL-CAPS on-screen headline of 2-4 words (max 22 characters), e.g. "NEW CHIP LEAK".
{shorts_playbook.prompt_block(hook)}
{shorts_playbook.outcome_block(outcome)}
{copyedit.prompt_block()}
{_storytelling_rules(cfg)}
- "tags": 8-12 lowercase search phrases tied to the actual device, mechanism and story. Include its precise name and common search spellings. No unrelated trends, celebrity names, viral/fyp tags or unverified @mentions.
- "discussion_question": one easy-to-answer choice, personal-use or redesign question about this device, at most 18 words, ending in a question mark. Invite a real opinion in a few words. No generic 'thoughts?', engagement rewards, invented release dates or promises about another part.
{extra_rules}
- Accuracy is more important than drama. Preserve exact dates, names, quantities, chronology and qualifiers. Never invent motives, causal links, dollar values, consequences, superlatives, or connections between separate source facts. If the source is uncertain or disputed, say so plainly.
- "claims": list EVERY factual assertion in the narration and title, including implied comparisons and causal claims. Split compound assertions into separate claims. For each, give "evidence" = one contiguous sentence fragment copied word-for-word from the SOURCE that directly proves it (at least 8 words). Do not paraphrase evidence.
- If the SOURCE has nothing surprising enough, set "usable" to false.
{feedback}
SOURCE:
\"\"\"{article['text']}\"\"\""""
    result = gemini_json(prompt, SCRIPT_SCHEMA, cfg, temperature=0.65)
    if isinstance(result, dict):
        result["hook_type"] = hook["name"]
        result["viewer_outcome"] = outcome["name"]
    return result


def _normalize(s: dict, cfg: dict | None = None) -> dict:
    s["sentences"] = [
        {"text": copyedit.polish(clean_sentence(x["text"])), "visual": x.get("visual", ""), "emoji": x.get("emoji", ""),
         "onscreen": clean_sentence(x.get("onscreen", ""))[:32], "kind": x.get("kind", "fact")}
        for x in s.get("sentences", []) if clean_sentence(x.get("text", ""))
    ]
    return shorts_playbook.choose_title(s, (cfg or {}).get("_title_weights"))


def _storytelling_rules(cfg):
    """Shared editorial direction for writing and revising, within existing fact gates."""
    return chr(10).join(f"- {rule}" for rule in
                       cfg.get("content_strategy", {}).get("storytelling_rules", []))


def _edit_prompt(cfg, article, draft, misses):
    lo, hi = cfg["video"]["min_words"], cfg["video"]["max_words"]
    count = sum(len(x['text'].split()) for x in draft['sentences'])
    numbered = chr(10).join(f"{i + 1}. [{x['kind']}] {x['text']}" for i, x in enumerate(draft["sentences"]))
    notes = chr(10).join(f"- {m}" for m in misses) or "- none flagged; still look for the weakest line"
    return f"""You are the senior script editor of "{cfg['channel']['name']}". Below is a verified draft voiceover for a vertical Short.
Make it measurably better for a scrolling viewer, without adding any fact that is not in the SOURCE.

Title: {draft.get('title', '')}
Draft:
{numbered}

Copy-desk notes to fix:
{notes}

Edit like this:
- Sharpen the hook to the strangest true detail in 5-7 words. Cut any sentence that repeats another.
- Replace abstract words with the concrete name, date or number already in the SOURCE.
- Put the sharpest fact last; make each line at least as surprising as the one before.
- Keep exactly one kind=humor sentence (if the draft has one), make it funnier through understatement or irony drawn from the facts.
- HARD LENGTH LIMIT: the draft has {count} words. Your version must have {lo + 3}-{hi - 3} words in total (count them), 6-10 sentences, each 4-10 words. Tightening is fine, but replace every cut line with a concrete fact from the SOURCE so you stay inside the range. Keep kind=cta only if it exists.
- Do not weaken accuracy: preserve dates, names, quantities and qualifiers. Do not invent quotes, motives or numbers.
- Return the FULL script in the same JSON shape: usable=true, label, title ({shorts_playbook.TITLE_MIN}-{shorts_playbook.TITLE_MAX} chars), sentences with visual/emoji/onscreen/kind (keep 2-3 onscreen cards), claims (EVERY factual assertion with evidence copied word-for-word from the SOURCE, 8+ words), description, tags, product, discussion_question, title_variants (3: {', '.join(shorts_playbook.TITLE_STYLES)}).
- Keep the visual query for any sentence you did not change.

{copyedit.prompt_block()}
{_storytelling_rules(cfg)}
SOURCE:
\"\"\"{article['text']}\"\"\""""


def _editor_pass(cfg, art, draft, score, misses):
    """Second model pass. The result only replaces the draft if it passes every validator and scores higher.

    A rewrite rejected for a fixable reason (word count, hook length, unbacked claim) gets one retry
    that tells the editor exactly what failed.
    """
    if not cfg.get("content_strategy", {}).get("editor_pass", True):
        return draft, score
    prompt = _edit_prompt(cfg, art, draft, misses)
    for attempt in range(2):
        try:
            edited = gemini_json(prompt, SCRIPT_SCHEMA, cfg, temperature=0.5)
        except RuntimeError as e:
            log(f"  Editor pass skipped: {e}")
            return draft, score
        if not edited.get("usable", True):
            return draft, score
        edited = _normalize(edited, cfg)
        problems = validate_script(edited, cfg, art["text"])
        new_score, _ = quality_score(edited)
        if not problems and new_score > score:
            for key in ("topic", "product", "hook_type", "viewer_outcome"):
                edited.setdefault(key, draft.get(key, ""))
            if not edited.get("title_alternatives"):
                # Editor returned no variants: keep the draft's, if they still fit the edited narration.
                edited["title_alternatives"] = [
                    a for a in draft.get("title_alternatives", [])
                    if a["title"].lower() != edited["title"].lower() and shorts_playbook.title_grounded(a["title"], edited)]
            log(f"  Editor pass improved quality {score} -> {new_score}")
            return edited, new_score
        why = "; ".join(problems) if problems else f"score {new_score} <= {score}"
        log(f"  Editor pass attempt {attempt + 1} rejected ({why})")
        prompt = (_edit_prompt(cfg, art, draft, misses)
                  + chr(10) + "YOUR PREVIOUS EDIT WAS REJECTED: " + why
                  + ". Fix exactly that, keep the improvements, and stay inside every limit above." + chr(10)
                  + draft_feedback(edited, cfg, art["text"]))
    return draft, score


HOOK_SCHEMA = {"type": "object", "properties": {"hooks": {"type": "array", "items": {"type": "object", "properties": {
    "text": {"type": "string"}, "mechanism": {"type": "string"}, "why": {"type": "string"}},
    "required": ["text", "mechanism"]}}}, "required": ["hooks"]}

_GENERIC_OPEN = re.compile(r"(?i)^(did you know|imagine|in today|hey|hello|welcome)")


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d[\d,.]*", text.replace(",", "")))


def hook_ok_for(hook: str, script: dict, source_text: str) -> bool:
    """A replacement hook may only re-word what the script already says: right length, no generic opener,
    every number already spoken later in the narration, and on the same subject as the rest of the script."""
    rest = " ".join(s["text"] for s in script["sentences"][1:])
    if not shorts_playbook.hook_ok(hook) or _GENERIC_OPEN.match(hook) or BANNED.search(hook) or FIN_HYPE.search(hook):
        return False
    if not _numbers(hook) <= _numbers(rest):
        return False
    return bool(shorts_playbook._content_words(hook) & shorts_playbook._content_words(rest + " " + script.get("title", "")))


def hook_pass(cfg, art, script, score):
    """Script first, hooks second: once the story is written, ask for N hooks for that exact script and keep
    the strongest one that passes every gate. The writer's hook stays unless a candidate scores at least as
    well, keeps the replay loop and leaves the script valid."""
    n = int(cfg.get("content_strategy", {}).get("hook_candidates", 10))
    if n < 2 or not cfg.get("content_strategy", {}).get("hook_pass", True):
        return script
    sents = script["sentences"]
    narration = chr(10).join(f"{i + 1}. {s['text']}" for i, s in enumerate(sents))
    names = ", ".join(h["name"] for h in shorts_playbook.HOOK_TYPES)
    prompt = f"""You write the first line of a YouTube Short about "{art['title']}". The script is finished:

{narration}

Sentence 1 is the current hook. Write {n} NEW alternative hooks for this exact script, each in a different way.
Rules:
- 5-7 words, spoken in under 3 seconds, makes a fast scroller stop.
- Use only facts the script already states in sentences 2-{len(sents)}. No new facts, numbers, names, quotes or promises.
- Keep the payoff for the end: tease it, never reveal it.
- Never start with "Did you know", "Imagine", "In today's video", or a greeting.
- "mechanism" is one of: {names}.
Return the hooks ranked from strongest to weakest."""
    try:
        result = gemini_json(prompt, HOOK_SCHEMA, cfg, temperature=0.9)
    except RuntimeError as e:
        log(f"  Hook pass skipped: {e}")
        return script
    cands = [clean_sentence(h.get("text", "")) for h in (result.get("hooks") or [])][:n]
    mechs = {clean_sentence(h.get("text", "")): h.get("mechanism", "") for h in (result.get("hooks") or [])}
    script["hook_candidates"] = [sents[0]["text"]] + cands
    keep_loop = shorts_playbook.loop_echo(script)
    valid_types = {h["name"] for h in shorts_playbook.HOOK_TYPES}
    for hook in cands:
        if hook == sents[0]["text"] or not hook_ok_for(hook, script, art["text"]):
            continue
        trial = {**script, "sentences": [{**sents[0], "text": copyedit.polish(hook)}] + sents[1:]}
        if keep_loop and not shorts_playbook.loop_echo(trial):
            continue
        if validate_script(trial, cfg, art["text"]):
            continue
        new_score, _ = quality_score(trial)
        if new_score < score:
            continue
        log(f"  Hook pass: '{sents[0]['text']}' -> '{trial['sentences'][0]['text']}' (best of {len(cands)})")
        trial["hook_origin"] = "hook pass"
        if mechs.get(hook) in valid_types:
            trial["hook_type"] = mechs[hook]
        return trial
    log(f"  Hook pass: kept the writer's hook ({len(cands)} alternatives did not beat it)")
    return script


def _finish(s, art, category, fmt, source_label):
    s.update({
        "topic": art["title"], "wiki_title": art["title"] if source_label == "Wikipedia" else "",
        "source_url": art["url"], "source_name": source_label,
        "category": category["name"], "format": fmt["name"], "origin": "gemini",
        "people": bool(category.get("people")),
        "finance": bool(category.get("finance")),
    })
    return s


def _try_write(cfg, art, category, fmt, teaser):
    feedback = ""
    direction = creative_direction(art["title"], fmt["name"], explain=bool(fmt.get("explainer")))
    best = None
    best_score = -1
    for attempt in range(3):
        try:
            s = _write_from_article(cfg, art, category, fmt, teaser, direction, feedback)
        except RuntimeError as e:
            log(f"  {e}")
            return None
        if not s.get("usable", False):
            log("  Writer said the article is not surprising enough")
            return None
        s = _normalize(s, cfg)
        problems = validate_script(s, cfg, art["text"])
        score, creative_misses = quality_score(s)
        if not problems and score > best_score:
            best, best_score = s, score
        # First two drafts must also close the loop (replay-friendly ending); the last draft accepts the best.
        if not problems and (score < 96 or creative_misses):
            s, score = _editor_pass(cfg, art, s, score, creative_misses)
            creative_misses = quality_score(s)[1]
            if score > best_score:
                best, best_score = s, score
        loop_ok = attempt == 2 or not any("callback" in m for m in creative_misses)
        if not problems and loop_ok and score >= max(88, int(cfg.get("content_strategy", {}).get("minimum_quality_score", 80))):
            s = hook_pass(cfg, art, s, score)
            s["quality_score"] = score
            log(f"  Creative quality: {score}/100")
            return s
        log(f"  Rejected draft: {'; '.join(problems)}")
        all_feedback = problems + creative_misses
        if not problems:
            log(f"  Draft quality {score}/100; requesting a stronger version")
        feedback = ("\nIMPROVE THE NEXT DRAFT: " + "; ".join(all_feedback) + ". Preserve source accuracy.\n"
                    + draft_feedback(s, cfg, art["text"]))
    if best is not None and best_score >= int(cfg.get("content_strategy", {}).get("minimum_quality_score", 80)):
        best = hook_pass(cfg, art, best, best_score)
        best["quality_score"] = best_score
        log(f"  Creative quality: {best_score}/100 (best verified draft)")
        return best
    log(f"  No draft passed the creative quality gate (best {best_score}/100)")
    return None


def online_script_for(cfg, history, offset):
    cfg["_hook_weights"] = learn.weights(history, "hook_type")
    cfg["_title_weights"] = learn.weights(history, "title_style")
    cfg["_outcome_weights"] = learn.weights(history, "viewer_outcome")
    category, fmt = pick_category_and_format(cfg, history, offset)
    log(f"Category: {category['name']} ({category.get('kind', 'wiki')}) | Format: {fmt['name']}")
    used = used_topics(history)
    tried = 0
    if category.get("kind") == "news":
        items = news.fresh_articles(cfg, used_urls(history), used, category=category)
        log(f"  {len(items)} fresh headlines found")
        for it in items:
            art = news.load_article(it, cfg)
            if not art:
                continue
            tried += 1
            log(f"  Writing from {art['source_name']}: {art['title'][:80]}")
            teaser = f"the key news in: {art['title']} (category: {category['name']})"
            s = _try_write(cfg, art, category, fmt, teaser)
            if s:
                return _finish(s, art, category, fmt, art["source_name"])
            if tried >= 5:
                break
        raise RuntimeError("no usable fresh news article")
    cands = _candidates(cfg, category, history)
    random.shuffle(cands)
    for c in cands:
        title = c.get("wikipedia_title", "").strip()
        if not title or title.lower() in used:
            continue
        try:
            art = wiki_article(title, cfg)
        except requests.RequestException as e:
            log(f"  Wikipedia error for {title}: {e}")
            continue
        if not art or art["title"].lower() in used:
            continue
        art["source_name"] = "Wikipedia"
        tried += 1
        log(f"  Writing from Wikipedia: {art['title']}")
        s = _try_write(cfg, art, category, fmt, c.get("fact_teaser", ""))
        if s:
            return _finish(s, art, category, fmt, "Wikipedia")
        if tried >= 4:
            break
    raise RuntimeError("Could not produce a verified script online")


def online_script(cfg: dict, history: dict) -> dict:
    tries = int(cfg.get("fallback", {}).get("max_category_tries", 3))
    last = None
    for off in range(tries):
        try:
            return online_script_for(cfg, history, off)
        except Exception as e:  # noqa: BLE001
            last = e
            log(f"  Category attempt {off + 1} failed: {e}")
    raise RuntimeError(f"all {tries} category attempts failed: {last}")


# ───────────────────────────── Fallback bank ─────────────────────────────
def fallback_script(cfg: dict, history: dict, fact_id: str | None = None) -> dict:
    fb = cfg.get("fallback", {})
    bank_file = ROOT / fb.get("file", "assets/fallback_facts.json")
    with open(bank_file, encoding="utf-8") as f:
        bank = json.load(f)
    if fact_id:
        pick = next((b for b in bank if b["id"] == fact_id), None)
        if not pick:
            raise SystemExit(f"No fallback fact with id {fact_id}")
    else:
        used = used_topics(history)
        fresh = [b for b in bank if b["topic"].lower() not in used]
        if not fresh:
            if not fb.get("allow_repeats", False):
                raise RuntimeError("Fallback bank exhausted; skipping a repeat. Add a researched topic or restore the online writer.")
            order = {v.get("topic", "").lower(): i for i, v in enumerate(history["videos"])}
            fresh = sorted(bank, key=lambda b: order.get(b["topic"].lower(), -1))[:5]
        pick = random.choice(fresh)
    s = json.loads(json.dumps(pick))
    s.setdefault("category", "fallback")
    s.setdefault("format", "single fact deep-dive")
    s.setdefault("product", "")
    s.setdefault("source_name", "Wikipedia")
    s["origin"] = "fallback"
    return s


def get_script(cfg: dict, history: dict, offline: bool = False, fact_id: str | None = None) -> dict:
    if not offline and not fact_id:
        try:
            return online_script(cfg, history)
        except Exception as e:  # noqa: BLE001
            log(f"Online writer failed ({e}).")
            if not cfg.get("fallback", {}).get("enabled", True):
                raise SystemExit("No script produced and fallback is disabled – skipping this slot.")
            log("Using a hand-checked fallback fact.")
    return fallback_script(cfg, history, fact_id)
