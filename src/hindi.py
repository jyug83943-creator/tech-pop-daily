"""Hindi / Hinglish edition of a Short.

`localize(script, cfg)` rewrites a finished English script as spoken Hinglish: Hindi in Devanagari (so the
voice reads it right) with English tech names and brands kept in Latin. Facts, numbers and sentence order
are unchanged; the visuals, sources and credits are reused as they are. `apply_voice(cfg)` swaps in a Hindi
voice and a Devanagari caption font.
"""
import copy
import re

from .common import log

EDGE_VOICES = {"male": "hi-IN-MadhurNeural", "female": "hi-IN-SwaraNeural"}
KOKORO_VOICE = "hm_omega"        # offline fallback (Kokoro lang "hi")
CAPTION_FONT = "Noto Sans Devanagari Bold"
HASHTAGS = ["#hindi", "#hinglish"]
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_NUM = re.compile(r"\d[\d,.]*")


def _schema(n: int) -> dict:
    return {"type": "OBJECT", "required": ["title", "description", "sentences", "pinned_comment"],
            "properties": {
                "title": {"type": "STRING"}, "description": {"type": "STRING"},
                "pinned_comment": {"type": "STRING"},
                "sentences": {"type": "ARRAY", "minItems": n, "maxItems": n, "items": {"type": "STRING"}}}}


def _prompt(script: dict) -> str:
    lines = "\n".join(f"{i + 1}. {s['text']}" for i, s in enumerate(script["sentences"]))
    return f"""Rewrite this YouTube Short as spoken Hinglish for Indian viewers.

Rules:
- Write Hindi in Devanagari script. Keep brand names, product names, people and technical nouns in English (Latin), the way Indians say them: "Apple ने iPhone launch किया".
- Same number of sentences, same order, same facts. Never add a fact, number, quote or promise. Keep every number and year exactly as written (digits).
- Casual, friendly, spoken tone ("आप", "दोस्तों" sparingly). Short sentences, 4-12 words each. No English sentences, no transliterated Hindi in Latin letters.
- title: under 60 characters, same promise as the English title, no "#shorts".
- description: 1-2 sentences in Hinglish, same facts as the English one.
- pinned_comment: one friendly question in Hinglish.

TITLE: {script['title']}
DESCRIPTION: {script.get('description', '')}
PINNED COMMENT QUESTION: {script.get('pinned_comment', '')}
SENTENCES:
{lines}"""


def check(original: dict, hindi: dict) -> list[str]:
    """Problems that would make the Hindi edition unsafe to publish (empty list = fine)."""
    problems = []
    if len(hindi["sentences"]) != len(original["sentences"]):
        problems.append("sentence count changed")
    for i, (a, b) in enumerate(zip(original["sentences"], hindi["sentences"]), 1):
        if not _DEVANAGARI.search(b):
            problems.append(f"sentence {i} has no Devanagari")
        want = {n.strip(".,") for n in _NUM.findall(a["text"])}
        have = {n.strip(".,") for n in _NUM.findall(b)}
        if want - have:
            problems.append(f"sentence {i} lost number(s) {sorted(want - have)}")
        if have - want:
            problems.append(f"sentence {i} added number(s) {sorted(have - want)}")
    return problems


def localize(script: dict, cfg: dict, tries: int = 3) -> dict:
    """Return a Hinglish copy of the script. Raises RuntimeError if Gemini can't give a faithful one."""
    from .script_gen import gemini_json
    last = []
    for attempt in range(1, tries + 1):
        out = gemini_json(_prompt(script) + ("\n\nFix these problems from the last try: " + "; ".join(last) if last else ""),
                          _schema(len(script["sentences"])), cfg, temperature=0.4, timeout=60)
        last = check(script, out)
        if not last:
            break
        log(f"  Hinglish try {attempt} rejected: {'; '.join(last)}")
    else:
        raise RuntimeError("Hinglish translation failed checks: " + "; ".join(last))
    result = copy.deepcopy(script)
    result["lang"] = "hi"
    result["english_title"] = script["title"]
    result["title"] = out["title"].strip()
    result["description"] = out["description"].strip()
    result["pinned_comment"] = out["pinned_comment"].strip()
    for s, text in zip(result["sentences"], out["sentences"]):
        s["text"] = text.strip()
    # Title-grounding / SEO helpers are English-keyword based; Hindi title is the writer's own.
    result["title_variants"] = []
    result["tags"] = list(dict.fromkeys(list(script.get("tags", [])) + ["hindi", "hinglish"]))
    return result


def apply_voice(cfg: dict, gender: str = "male") -> dict:
    """Config copy with a Hindi voice, Devanagari captions and language hi on the upload."""
    out = copy.deepcopy(cfg)
    voice = out["voice"]
    voice.update(engine="edge", edge_voice=EDGE_VOICES.get(gender, EDGE_VOICES["male"]),
                 kokoro_voice=KOKORO_VOICE, lang="hi", pitch_semitones=0, profiles=[])
    voice.pop("profile_name", None)
    out["upload"]["language"] = "hi"
    out["upload"]["extra_hashtags"] = list(out["upload"].get("extra_hashtags", [])) + HASHTAGS
    return out
