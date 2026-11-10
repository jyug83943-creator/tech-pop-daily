"""Copy editor for Short narration. Pure functions, no network.

Three jobs:
  polish(text)        safe deterministic fixes (filler words, wordy phrases). Never touches
                      negations, numbers, names or quotes, so source accuracy is unchanged.
  lint(script, ...)   finds weak writing: cliches, vague hype, passive voice, repeated
                      openers, repeated words, hard-to-say words, no concrete detail.
  craft_score(...)    points for quality_score in script_gen, plus a list of misses that is
                      fed back to the writer on the next draft.
"""
import re

# ── Deterministic polish ──────────────────────────────────────────────
_FILLER = re.compile(r"\b(?:really|actually|basically|literally|honestly|totally|simply)\b,?\s*", re.I)
_VERY = re.compile(r"(?<!\bthe\s)\bvery\s+", re.I)
_LEAD_FILLER = re.compile(r"^(?:so|well|okay|ok|alright|anyway)\s*,\s*", re.I)
_PHRASES = [
    (re.compile(r"\bin order to\b", re.I), "to"),
    (re.compile(r"\bdue to the fact that\b", re.I), "because"),
    (re.compile(r"\bat this point in time\b", re.I), "now"),
    (re.compile(r"\bit is important to note that\s*", re.I), ""),
    (re.compile(r"\bit turns out that\s*", re.I), ""),
    (re.compile(r"\bthe fact that\b", re.I), "that"),
]


_ART_FILLER = re.compile(r"\b(an?)\s+(?:really|actually|basically|literally|honestly|totally|simply|very)\s+(\w)", re.I)


def _fix_article(m: re.Match) -> str:
    art = "an" if m.group(2).lower() in "aeiou" else "a"
    if m.group(1)[0].isupper():
        art = art.capitalize()
    return f"{art} {m.group(2)}"


def polish(text: str) -> str:
    """Remove filler without changing meaning. Idempotent."""
    out = _ART_FILLER.sub(_fix_article, text)
    for pattern, repl in _PHRASES:
        out = pattern.sub(repl, out)
    out = _FILLER.sub("", out)
    out = _VERY.sub("", out)
    out = _LEAD_FILLER.sub("", out.strip())
    out = re.sub(r"\s+", " ", out).strip()
    out = re.sub(r"\s+([,.!?;:])", r"\1", out)
    if out and out[0].islower():
        out = out[0].upper() + out[1:]
    return out or text


# ── Lint ──────────────────────────────────────────────────────────────
CLICHES = re.compile(
    r"\b(game[- ]?changer|mind[- ]?blowing|you won'?t believe|what if i told you|let that sink in|buckle up|"
    r"unlock(?:ed|ing|s)?|revolutioni[sz]\w*|little did|fast forward|stay tuned|without further ado|"
    r"here'?s the thing|deep dive|dive in(?:to)?|in a world|jaw[- ]?dropping|shocking truth|"
    r"changed everything|you'?ll never guess|blew my mind|tip of the iceberg)\b", re.I)
HYPE = re.compile(r"\b(amazing|incredible|insane|crazy|massive|huge|unbelievable|epic|legendary|wild)\b", re.I)
VAGUE = re.compile(r"\b(a lot of|lots of|tons of|a bunch of|some people|many people|things|stuff|something|somehow)\b", re.I)
WEAK_END = re.compile(r"(thanks for watching|see you|and that'?s (?:it|all)|so yeah|that'?s all|anyway)\W*$", re.I)
WEAK_HOOK = re.compile(r"^(this is|here is|here'?s|so\b|today|meet|let'?s|welcome|have you|ever wonder)", re.I)
FLAT_HOOK = re.compile(r"^(?:in|on|by|back in|during|around)\s+(?:\w+\s+)?(?:1[0-9]{3}|20[0-9]{2})\b|"
                       r"^(?:researchers|engineers|scientists|developers|a team|a group)\b", re.I)
TENSION = re.compile(r"\?|\b(never|only|wrong|myth|secret|hidden|almost|nobody|no one|why|how|first|last|worst|"
                     r"banned|accident|mistake|broke|failed|stole|stolen|forgot|lie|lied|real reason|"
                     r"not|didn'?t|wasn'?t|couldn'?t|can'?t|without|instead|but)\b", re.I)
STOCK_JOKE = re.compile(r"\b(talk about|race against time|high[- ]stakes|who knew|plot twist|spoiler|fun fact|"
                        r"not bad for|pretty cool|to say the least|needless to say|the rest is history|"
                        r"game on|mic drop|say what|oh boy|yikes)\b", re.I)
BEGGING_CTA = re.compile(r"\b(like (?:and|if|this)|smash|hit (?:the )?(?:like|bell)|please (?:like|subscribe|follow)|"
                         r"don'?t forget to|subscribe for|follow for|share (?:this|with)|comment below)\b", re.I)
PASSIVE = re.compile(r"\b(?:is|are|was|were|been|being)\s+(?:\w+(?:ed|en|wn)|built|made|sold|held|laid|taught|found|kept|sent|lost|won)\s+by\b", re.I)
_STOP = frozenset("that this with from have were been they their what when which about into than then them "
                  "your just more most only also very over after before there these those would could "
                  "because while where still every first".split())


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9']+", text)


def _content(text: str) -> set[str]:
    return {w.lower() for w in _words(text) if len(w) >= 5 and w.lower() not in _STOP}


def has_anchor(text: str, topic_words: set[str] | None = None) -> bool:
    """A concrete detail: a digit, a proper noun inside the sentence, or a topic word."""
    if re.search(r"\d", text):
        return True
    words = _words(text)
    if any(w[0].isupper() and w.lower() not in ("i",) for w in words[1:]):
        return True
    if topic_words and _content(text) & topic_words:
        return True
    return False


_LINK_WORDS = frozenset("it its they their them he his she her that this these those but so then and now still yet why how "
                        "here there while because instead later once after before until meanwhile one another".split())


def _linked(prev: str, cur: str) -> bool:
    """True when a sentence visibly continues the previous one: shared noun, pronoun or bridge word."""
    words = [w.lower() for w in _words(cur)]
    if not words:
        return True
    if words[0] in _LINK_WORDS or any(w in ("it", "its", "they", "their", "them", "he", "his", "she", "her") for w in words):
        return True
    return bool(_content(prev) & _content(cur))


def lint(script: dict, topic: str = "") -> list[dict]:
    """Return [{index, kind, message}] for weak writing. index is 0-based, or -1 for the whole script."""
    sents = [s.get("text", "") for s in script.get("sentences", [])]
    if not sents:
        return []
    topic_words = _content(topic or script.get("topic", ""))
    found: list[dict] = []

    def add(i, kind, msg):
        found.append({"index": i, "kind": kind, "message": msg})

    for i, t in enumerate(sents):
        if m := CLICHES.search(t):
            add(i, "cliche", f"cliche '{m.group(0)}': say the concrete thing instead")
        if (m := HYPE.search(t)) and not re.search(r"\d", t):
            add(i, "hype", f"hype word '{m.group(0)}' with no proof: show the fact, let the viewer judge")
        if m := VAGUE.search(t):
            add(i, "vague", f"vague '{m.group(0)}': name the exact thing or number from the source")
        if PASSIVE.search(t):
            add(i, "passive", "passive voice: name who did it, subject first")
        long_words = [w for w in _words(t) if len(w) >= 12]
        if long_words:
            add(i, "hard-to-say", f"hard to say aloud: '{long_words[0]}'; use a shorter word")
    hook = sents[0]
    if WEAK_HOOK.search(hook.strip()):
        add(0, "weak-hook", "hook opens with a stock phrase; start on the strange object, date or result")
    if FLAT_HOOK.search(hook.strip()):
        add(0, "flat-hook", "hook is a flat statement (a date or 'researchers did X'): open on the strange RESULT or "
            "contradiction, and hold the date for later")
    if not has_anchor(hook, topic_words):
        add(0, "vague-hook", "hook has no concrete detail (name, number, object); make it specific")
    for i, item in enumerate(script.get("sentences", [])):
        kind, t = item.get("kind", "fact"), item.get("text", "")
        if kind == "humor" and (m := STOCK_JOKE.search(t)):
            add(i, "stock-joke", f"stock joke '{m.group(0)}': make the punchline about this exact device or quirk, "
                "using a detail the viewer just learned")
        if kind == "cta" and (m := BEGGING_CTA.search(t)):
            add(i, "begging-cta", f"begging line '{m.group(0)}': give a reason instead, e.g. name the next specific "
                "reveal or end on a question the viewer can answer")
    if WEAK_END.search(sents[-1].strip()):
        add(len(sents) - 1, "weak-end", "ending fades out; end on the sharpest line or a callback")
    starts = [" ".join(_words(t)[:1]).lower() for t in sents]
    for word in set(starts):
        if word and starts.count(word) >= 3 and word not in ("the",):
            add(-1, "same-start", f"{starts.count(word)} sentences start with '{word}': vary the openings")
    repeats = {}
    for t in sents:
        for w in _content(t) - topic_words:
            repeats[w] = repeats.get(w, 0) + 1
    for w, n in sorted(repeats.items()):
        if n >= 4:
            add(-1, "repeat-word", f"'{w}' appears in {n} sentences: cut or replace one")
    broken = [i for i in range(1, len(sents)) if not _linked(sents[i - 1], sents[i])]
    if len(broken) >= 3:
        add(broken[0], "choppy", f"{len(broken)} sentences do not connect to the line before: add a bridge word "
            "(but, so, then, that) or repeat the key noun so the story flows")
    anchored = sum(has_anchor(t, topic_words) for t in sents)
    if anchored < max(3, len(sents) // 2):
        add(-1, "low-specificity", f"only {anchored}/{len(sents)} sentences carry a name, number or object; add concrete detail")
    return found


def craft_score(script: dict, topic: str = "") -> tuple[int, list[str]]:
    """Up to 12 points for quality_score, plus miss messages for the rewrite prompt."""
    issues = lint(script, topic)
    sents = [s.get("text", "") for s in script.get("sentences", [])]
    kinds = {x["kind"] for x in issues}
    points, misses = 0, []

    def quote(issue):
        i = issue["index"]
        return f'sentence {i + 1} ("{sents[i]}"): {issue["message"]}' if 0 <= i < len(sents) else issue["message"]

    detail = {"vague-hook", "low-specificity"}
    if kinds & detail:
        misses += [quote(x) for x in issues if x["kind"] in detail]
    else:
        points += 5
    voice = {"cliche", "hype", "vague", "weak-hook", "weak-end", "flat-hook", "stock-joke", "begging-cta"}
    if kinds & voice:
        misses += [quote(x) for x in issues if x["kind"] in voice][:4]
    else:
        points += 4
    flow = {"passive", "hard-to-say", "same-start", "repeat-word", "choppy"}
    if kinds & flow:
        misses += [quote(x) for x in issues if x["kind"] in flow][:3]
    else:
        points += 3
    return points, misses


def prompt_block() -> str:
    """Craft rules appended to the writer prompt."""
    return (
        "Craft rules (a copy editor will check every one):\n"
        "- Concrete over abstract: every sentence names an object, person, date, place or number from the SOURCE. "
        "Swap 'a device' for the device's name, 'long ago' for the year.\n"
        "- One idea per sentence, subject first, active verb. 'Engineers chose the layout' beats 'The layout was chosen by engineers'.\n"
        "- Write for the ear: short Anglo-Saxon words, no word over 11 letters, read it aloud in your head. "
        "Start sentences differently; never start three sentences with the same word.\n"
        "- Never use filler or stock phrases: really, actually, basically, literally, game-changer, mind-blowing, "
        "unlock, revolutionize, here's the thing, let that sink in, buckle up, you won't believe. "
        "No hype adjectives (amazing, insane, crazy, huge) unless a number in the same sentence earns them.\n"
        "- Hook: show the strangest true detail in 5-7 words. Good shapes: a contradiction ('The QWERTY myth has a plot hole.'), "
        "a precise oddity ('A wooden box moved the cursor.'), a stakes line. Bad: 'Let's talk about keyboards.'\n"
        "- Escalate: each sentence should be at least as surprising as the one before it, and the reveal must be the "
        "sharpest line. If the best fact is in the middle, move it to the end.\n"
        "- Ending: either a callback that re-frames the hook, or one tight payoff line. Never 'and that's it', "
        "'thanks for watching', or a summary of what was just said.\n"
        "- Flow: each sentence must pick up from the one before it (repeat the key noun, or use it, they, that, but, so, then). "
        "Read it as a stranger: every sentence must make sense without context. Name a person by full name or role on first mention, "
        "never first name alone, and never use a detail the viewer has not been told yet.\n"
        "- Humor must come from the facts (an ironic contrast, a deadpan understatement), never from filler slang.\n"
        "Script bible (shapes only; never reuse these words or facts):\n"
        "- HOOK = the strangest RESULT, not the setup. Bad: 'In 1984, researchers timed hand movements.' "
        "Good shapes: 'Your [object] was secretly slowing you down.' / 'Nobody asked for the [object], yet it won.' / "
        "'[Object] has a [odd feature]. Here is why.' The hook states a claim the viewer wants proven. Date and names come second.\n"
        "- JOKE = one line, placed right after the viewer learns the odd fact, about THAT object or decision. "
        "Bad: 'Talk about a race against time!' (fits any story). Good shapes: the object gets a job title, a deadpan "
        "understatement of the odd fact, or a petty reaction from the object's point of view. If the joke would still work "
        "on a different topic, rewrite it.\n"
        "- MIDDLE TURN = one line that breaks the viewer's first guess ('But the real reason was smaller.').\n"
        "- CLOSE = answer + callback to the hook's exact noun, in under 10 words, then at most one seven-word value promise "
        "(kind=cta) such as 'New hidden tech origin every day.' Never write 'like', 'subscribe for', 'follow for', "
        "'comment below' or 'share this'; the on-screen end card already asks. Give a reason to return instead of a request.\n"
    )
