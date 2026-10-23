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
import os
import random
import re
import time

import requests

from .common import ASSETS, log, user_agent

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
WIKI_API = "https://en.wikipedia.org/w/api.php"

_MISSING_MODELS: set[str] = set()
BANNED = re.compile(r"\b(kill(ed|ing)?|murder|suicide|massacre|genocide|rape|terror|bomb(ing)?|war crime|abuse)\b", re.I)


# ───────────────────────────── Gemini ─────────────────────────────
def gemini_json(prompt: str, schema: dict, cfg: dict, temperature: float = 0.9) -> dict:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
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
    for model in cfg["gemini"]["models"]:
        if model in _MISSING_MODELS:
            continue
        for attempt in range(3):
            try:
                r = requests.post(GEMINI_URL.format(model=model), json=body, timeout=120,
                                  headers={"x-goog-api-key": key})
            except requests.RequestException as e:
                last = f"{model}: {e}"
                time.sleep(4 * (attempt + 1))
                continue
            if r.status_code in (404,) or (r.status_code == 400 and "not found" in r.text.lower()):
                last = f"{model}: model not available"
                _MISSING_MODELS.add(model)
                break  # try next model
            if r.status_code == 429 or r.status_code >= 500:
                last = f"{model}: HTTP {r.status_code}"
                time.sleep(10 * (attempt + 1))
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
def pick_category_and_format(cfg: dict, history: dict):
    n = len(history["videos"])
    cats = cfg["categories"]
    fmts = cfg["formats"]
    # deterministic rotation with a little shuffle so neighbours differ
    rng = random.Random(n // len(cats))
    order = cats[:]
    rng.shuffle(order)
    category = order[n % len(cats)]
    fmt = fmts[(n * 7 + 3) % len(fmts)]
    return category, fmt


def used_topics(history: dict):
    return {v.get("topic", "").lower() for v in history["videos"] if v.get("topic")}


# ───────────────────────────── Validation ─────────────────────────────
def _norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("–", "-").replace("—", "-")
    s = re.sub(r"[^a-z0-9%.' -]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def evidence_ok(quote: str, source_norm: str) -> bool:
    q = _norm(quote)
    if len(q) < 12:
        return False
    if q in source_norm:
        return True
    # tolerate small differences: require 85% of 5-word shingles to appear
    words = q.split()
    if len(words) < 6:
        return False
    shingles = [" ".join(words[i:i + 5]) for i in range(len(words) - 4)]
    hits = sum(1 for sh in shingles if sh in source_norm)
    return hits / len(shingles) >= 0.85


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
        if len(s["text"].split()) > 26:
            problems.append("a sentence is too long")
            break
    full = " ".join(s["text"] for s in sents) + " " + script.get("title", "")
    if BANNED.search(full):
        problems.append("sensitive wording")
    if source_text is not None:
        claims = script.get("claims", [])
        if len(claims) < 2:
            problems.append("no evidence given")
        else:
            src = _norm(source_text)
            ok = sum(1 for c in claims if evidence_ok(c.get("evidence", ""), src))
            if ok / len(claims) < 0.8:
                problems.append(f"only {ok}/{len(claims)} claims backed by the article")
    return problems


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
                },
                "required": ["text", "visual", "emoji"],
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
    },
    "required": ["usable", "label", "title", "sentences", "claims", "description", "tags"],
}


def _candidates(cfg, category, history):
    used = sorted(used_topics(history))[-250:]
    prompt = f"""You are the head writer of "{cfg['channel']['name']}", a YouTube Shorts channel of mind-blowing but TRUE facts about everything.

Category for the next video: {category}

Suggest 10 different, specific English Wikipedia article titles. Each article must contain one genuinely surprising, verifiable fact that a general audience (13+) would love and share.
- Prefer concrete subjects (one specific animal, object, place, invention, event, phenomenon) over broad topics.
- Mix famous subjects with lesser-known gems.
- Avoid violence, tragedies, politics, religion, medical advice, living people and anything commonly mistaken as true.
- Do NOT suggest any of these already covered titles: {json.dumps(used)}
Return exact article titles as they appear on English Wikipedia."""
    data = gemini_json(prompt, CANDIDATE_SCHEMA, cfg, temperature=1.0)
    return data.get("candidates", [])


def _write_from_article(cfg, article, category, fmt, teaser, feedback=""):
    lo, hi = cfg["video"]["min_words"], cfg["video"]["max_words"]
    target_lo, target_hi = lo + 10, hi - 15
    prompt = f"""Write the voiceover for a vertical YouTube Short on the channel "{cfg['channel']['name']}".
Use ONLY facts stated in the SOURCE (the Wikipedia article "{article['title']}"). Never add outside facts or numbers.
Angle to look for: {teaser}
Format: {fmt['name']} — {fmt['brief']}

Writing rules:
- {target_lo}-{target_hi} words in total, 6-10 sentences, each sentence 4-18 words. Spoken English, simple words, energetic, curious, friendly.
- Sentence 1 is the hook: a jaw-dropping statement or question that stops the scroll in 2 seconds. Do not start with "Did you know".
- Then the payoff: explain how or why, with one vivid comparison to everyday things.
- Final sentence: a short, natural sign-off that invites people to follow for more facts (vary the wording).
- No lists, emojis, hashtags, URLs, brackets or abbreviations inside the sentences. Write numbers as digits or words the way a narrator would say them.
- For every sentence also give:
  "visual": a 1-3 word stock-footage search query for something literally filmable that matches the sentence (e.g. "octopus swimming", "ancient pyramid", "city traffic night"). No abstract words, no names of people.
  "emoji": one emoji that fits the sentence.
- "label": an ALL-CAPS on-screen headline of 2-4 words (max 22 characters), e.g. "OCTOPUS HEARTS".
- "title": a curiosity-driven YouTube title, max 60 characters, honest (no fake claims), may include one emoji.
- "description": two short sentences teasing the fact.
- "tags": 8-12 lowercase search tags.
- "claims": list EVERY factual claim in the script; for each give "evidence" = an exact sentence fragment copied word-for-word from the SOURCE that proves it (at least 8 words).
- If the SOURCE has nothing surprising enough, set "usable" to false.
{feedback}
SOURCE:
\"\"\"{article['text']}\"\"\""""
    return gemini_json(prompt, SCRIPT_SCHEMA, cfg, temperature=0.8)


def online_script(cfg: dict, history: dict) -> dict:
    category, fmt = pick_category_and_format(cfg, history)
    log(f"Category: {category} | Format: {fmt['name']}")
    used = used_topics(history)
    cands = _candidates(cfg, category, history)
    random.shuffle(cands)
    tried = 0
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
        tried += 1
        log(f"  Writing from Wikipedia: {art['title']}")
        feedback = ""
        for attempt in range(2):
            try:
                s = _write_from_article(cfg, art, category, fmt, c.get("fact_teaser", ""), feedback)
            except RuntimeError as e:
                log(f"  {e}")
                break
            if not s.get("usable", False):
                log("  Writer said the article is not surprising enough")
                break
            s["sentences"] = [
                {"text": clean_sentence(x["text"]), "visual": x.get("visual", ""), "emoji": x.get("emoji", "")}
                for x in s["sentences"] if clean_sentence(x.get("text", ""))
            ]
            problems = validate_script(s, cfg, art["text"])
            if not problems:
                s.update({
                    "topic": art["title"], "wiki_title": art["title"], "source_url": art["url"],
                    "category": category, "format": fmt["name"], "origin": "gemini",
                })
                return s
            log(f"  Rejected draft: {'; '.join(problems)}")
            feedback = "\nYOUR PREVIOUS DRAFT WAS REJECTED because: " + "; ".join(problems) + ". Fix that.\n"
        if tried >= 4:
            break
    raise RuntimeError("Could not produce a verified script online")


# ───────────────────────────── Fallback bank ─────────────────────────────
def fallback_script(cfg: dict, history: dict, fact_id: str | None = None) -> dict:
    with open(ASSETS / "fallback_facts.json", encoding="utf-8") as f:
        bank = json.load(f)
    if fact_id:
        pick = next((b for b in bank if b["id"] == fact_id), None)
        if not pick:
            raise SystemExit(f"No fallback fact with id {fact_id}")
    else:
        used = used_topics(history)
        fresh = [b for b in bank if b["topic"].lower() not in used]
        if not fresh:  # every fallback used once: reuse the least recently used
            order = {v.get("topic", "").lower(): i for i, v in enumerate(history["videos"])}
            fresh = sorted(bank, key=lambda b: order.get(b["topic"].lower(), -1))[:5]
        pick = random.choice(fresh)
    s = json.loads(json.dumps(pick))
    s.setdefault("category", "fallback")
    s.setdefault("format", "single fact deep-dive")
    s["origin"] = "fallback"
    return s


def get_script(cfg: dict, history: dict, offline: bool = False, fact_id: str | None = None) -> dict:
    if not offline and not fact_id:
        try:
            return online_script(cfg, history)
        except Exception as e:  # noqa: BLE001 – any failure falls back
            log(f"Online writer failed ({e}). Using a hand-checked fallback fact.")
    return fallback_script(cfg, history, fact_id)
