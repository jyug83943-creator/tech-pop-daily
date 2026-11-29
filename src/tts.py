"""Voiceover: turns sentences into one WAV plus word-level timings for captions.

Engines
  kokoro – free open-source neural voice (Apache-2.0), runs offline on the GitHub runner.
  edge   – free Microsoft Edge online voices (exact word timings, needs their servers).
"""
import asyncio
import copy
import hashlib
import re
from functools import lru_cache

import numpy as np
import soundfile as sf

from .common import MODELS, log

SR = 24000
_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
         "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
         "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _two(n: int) -> str:
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return _TENS[t] + (f"-{_ONES[o]}" if o else "")


def year_words(n: int) -> str:
    if n == 1000:
        return "one thousand"
    if 2000 <= n <= 2009:
        return "two thousand" + (f" {_ONES[n % 100]}" if n % 100 else "")
    hi, lo = divmod(n, 100)
    if lo == 0:
        return f"{_two(hi)} hundred"
    if lo < 10:
        return f"{_two(hi)} oh {_ONES[lo]}"
    return f"{_two(hi)} {_two(lo)}"


_YEAR_RE = re.compile(r"(?<![\d,.])(1[0-9]\d\d|20\d\d)(s?)(?!\d|,\d|\.\d)")


def spoken(text: str, lang: str = "en") -> str:
    """Make text easier for the voice: say years like a narrator (1969 -> nineteen sixty-nine)."""
    if lang == "hi":  # Hindi voices read digits natively; English year words would be wrong
        return re.sub(r"\s+", " ", text.replace("&", " और ").replace("%", " प्रतिशत")).strip()
    def rep(m):
        w = year_words(int(m.group(1)))
        if m.group(2):
            w = w[:-1] + "ies" if w.endswith("y") else w + "s"
        return w
    t = _YEAR_RE.sub(rep, text)
    t = t.replace("&", " and ").replace("%", " percent")
    return re.sub(r"\s+", " ", t).strip()


# ───────────────────────── Kokoro ─────────────────────────
@lru_cache(maxsize=1)
def _kokoro():
    from kokoro_onnx import Kokoro
    model = MODELS / "kokoro-v1.0.int8.onnx"
    voices = MODELS / "voices-v1.0.bin"
    if not model.exists() or not voices.exists():
        raise FileNotFoundError("Voice model missing. Run: python -m src.download_models")
    return Kokoro(str(model), str(voices))


_VOWELS = re.compile(r"[aeiouyæɑɐɒɔəɛɜɪʊʌɚɝᵻɨ]+")


@lru_cache(maxsize=4096)
def _syllables(token: str, lang: str) -> float:
    """Rough spoken length of one token (counts vowel sounds in its phonemes)."""
    core = re.sub(r"[^\w'.,-]", "", token)
    if not core:
        return 0.3
    if re.search("[ऀ-ॿ]", core):  # Devanagari: roughly one syllable per consonant/vowel letter
        return max(1, len(re.findall("[ऄ-ह]", core))) * 0.9 + 0.35
    try:
        ph = _kokoro().tokenizer.phonemize(spoken(core), lang)
        n = len(_VOWELS.findall(ph))
    except Exception:  # noqa: BLE001
        n = max(1, len(re.findall(r"[aeiouy]+", core.lower())))
    return max(1, n) + 0.35


def _frame_rms(x: np.ndarray, hop: int):
    n = len(x) // hop
    if n == 0:
        return np.zeros(1)
    return np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)


def _trim(x: np.ndarray, sr: int):
    hop = sr // 100
    rms = _frame_rms(x, hop)
    thr = max(rms.max() * 0.04, 1e-4)
    idx = np.where(rms > thr)[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] * hop - int(0.03 * sr))
    b = min(len(x), (idx[-1] + 1) * hop + int(0.07 * sr))
    return x[a:b]


def _distribute(tokens, t0, t1, lang):
    """Spread tokens over [t0, t1] by spoken length."""
    w = [_syllables(t, lang) for t in tokens]
    total = sum(w) or 1
    out, t = [], t0
    for tok, wi in zip(tokens, w):
        d = (t1 - t0) * wi / total
        out.append({"text": tok, "start": t, "end": t + d})
        t += d
    return out


def clauses(tokens):
    """Split a sentence's tokens into clauses at , ; : and dashes (keeps every token)."""
    out, cur = [], []
    for i, tok in enumerate(tokens):
        cur.append(tok)
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if re.search(r"[,;:]$", tok) or tok in ("\u2014", "\u2013", "-") \
                or nxt in ("\u2014", "\u2013", "-"):
            if any(re.search(r"\w", t) for t in cur):
                out.append(cur)
                cur = []
    if cur:
        if out and not any(re.search(r"\w", t) for t in cur):
            out[-1] += cur
        else:
            out.append(cur)
    return out


def _kokoro_sentences(sentences, cfg):
    """Returns per-sentence audio and exact clause-level word timings (relative to sentence start)."""
    k = _kokoro()
    vc = cfg["voice"]
    voice = vc.get("kokoro_voice", "af_heart")
    lang = "hi" if vc.get("lang") == "hi" else "en-gb" if voice.startswith("b") else "en-us"
    speed = float(vc.get("speed", 1.05))
    pause = np.zeros(int(float(vc.get("clause_gap", 0.06)) * SR), dtype=np.float32)
    chunks, timings = [], []
    # The hook must land inside ~3s on slow voices; boost only sentence 1 (config: voice.hook_speed_boost).
    hook_boost = float(vc.get("hook_speed_boost", 1.1))
    for si, s in enumerate(sentences):
        pieces, words, t = [], [], 0.0
        s_speed = speed * hook_boost if si == 0 else speed
        for ci, toks in enumerate(clauses(s.split())):
            text = " ".join(x for x in toks if re.search(r"\w", x))
            samples, sr = k.create(spoken(text, lang), voice=voice, speed=s_speed, lang=lang)
            assert sr == SR, sr
            a = _trim(np.asarray(samples, dtype=np.float32), sr)
            if ci:
                pieces.append(pause)
                t += len(pause) / SR
            d = len(a) / SR
            # leave ~40 ms of the trimmed padding outside the words
            words += _distribute(toks, t + 0.03, t + d - 0.05, lang)
            pieces.append(a)
            t += d
        chunks.append(np.concatenate(pieces))
        timings.append(words)
    return chunks, timings, lang


# ───────────────────────── Edge ─────────────────────────
async def _edge_one(text, voice, rate):
    import edge_tts
    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    audio, bounds = bytearray(), []
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio += chunk["data"]
        elif chunk["type"] == "WordBoundary":
            bounds.append((chunk["offset"] / 1e7, (chunk["offset"] + chunk["duration"]) / 1e7, chunk["text"]))
    return bytes(audio), bounds


def _edge_sentences(sentences, cfg, workdir):
    import subprocess
    vc = cfg["voice"]
    pct = int(round((float(vc.get("speed", 1.0)) - 1) * 100))
    rate = f"{pct:+d}%"
    chunks, all_bounds = [], []
    for i, s in enumerate(sentences):
        mp3, bounds = asyncio.run(_edge_one(spoken(s, vc.get("lang", "en")), vc.get("edge_voice", "en-US-AndrewMultilingualNeural"), rate))
        mp3_path = workdir / f"edge_{i}.mp3"
        mp3_path.write_bytes(mp3)
        wav_path = workdir / f"edge_{i}.wav"
        from .common import run
        run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3_path), "-ac", "1", "-ar", str(SR), str(wav_path)])
        x, _ = sf.read(wav_path, dtype="float32")
        # trim leading silence but keep boundary offsets consistent
        hop = SR // 100
        rms = _frame_rms(x, hop)
        idx = np.where(rms > max(rms.max() * 0.04, 1e-4))[0]
        lead = max(0, idx[0] * hop - int(0.03 * SR)) if len(idx) else 0
        tail = min(len(x), (idx[-1] + 1) * hop + int(0.07 * SR)) if len(idx) else len(x)
        chunks.append(x[lead:tail])
        all_bounds.append([(a - lead / SR, b - lead / SR, t) for a, b, t in bounds])
    return chunks, all_bounds


# ───────────────────────── Public ─────────────────────────
def select_profile(cfg, identity):
    """Stable per story/series; one narrator throughout a reel and its parts."""
    result = copy.deepcopy(cfg)
    profiles = cfg["voice"].get("profiles", [])
    if profiles:
        index = int(hashlib.sha256(identity.encode("utf-8")).hexdigest()[:8], 16) % len(profiles)
        profile = profiles[index]
        result["voice"].update(kokoro_voice=profile["voice"],
                               speed=profile.get("speed", cfg["voice"].get("speed", 1.02)),
                               pitch_semitones=profile.get("pitch_semitones", 0),
                               profile_name=profile["name"])
    return result


def synthesize(sentences: list[str], cfg: dict, workdir) -> dict:
    engine = cfg["voice"].get("engine", "kokoro")
    gap = float(cfg["voice"].get("sentence_gap", 0.14))
    bounds = ktimes = None
    if engine == "edge":
        try:
            chunks, bounds = _edge_sentences(sentences, cfg, workdir)
            lang = "hi" if cfg["voice"].get("lang") == "hi" else "en-us"
        except Exception as e:  # noqa: BLE001
            log(f"Edge voice failed ({e}); switching to Kokoro")
            chunks, ktimes, lang = _kokoro_sentences(sentences, cfg)
            bounds = None
    else:
        chunks, ktimes, lang = _kokoro_sentences(sentences, cfg)

    lead_in = 0.12
    pieces = [np.zeros(int(lead_in * SR), dtype=np.float32)]
    t = lead_in
    sent_info, words = [], []
    for i, (text, audio) in enumerate(zip(sentences, chunks)):
        d = len(audio) / SR
        if bounds is not None and bounds[i] and len(bounds[i]) == len(text.split()):
            ws = [{"text": tok, "start": a + t, "end": b + t} for tok, (a, b, _) in zip(text.split(), bounds[i])]
        elif ktimes is not None:
            ws = [dict(w, start=w["start"] + t, end=w["end"] + t) for w in ktimes[i]]
        else:
            ws = _distribute(text.split(), t + 0.03, t + d - 0.05, lang)
        for w in ws:
            w["sent"] = i
        words += ws
        sent_info.append({"text": text, "start": t, "end": t + d})
        pieces.append(audio)
        t += d
        g = gap * (1.6 if i == 0 else 1.0)  # small beat after the hook
        pieces.append(np.zeros(int(g * SR), dtype=np.float32))
        t += g
    audio = np.concatenate(pieces)
    peak = np.abs(audio).max() or 1
    audio = (audio / peak * 0.89).astype(np.float32)
    path = workdir / "voice.wav"
    sf.write(path, audio, SR)
    semitones = max(-4.0, min(2.0, float(cfg["voice"].get("pitch_semitones", 0))))
    if semitones:
        from .common import run
        ratio = 2 ** (semitones / 12)
        deep = workdir / "voice_deep.wav"
        run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-af",
             f"asetrate={int(SR * ratio)},aresample={SR},atempo={1 / ratio:.6f}",
             "-ar", str(SR), str(deep)])
        altered, _ = sf.read(deep, dtype="float32")
        # Align every timestamp with the exact processed sample count.
        scale = len(altered) / len(audio)
        for item in sent_info + words:
            item["start"] *= scale
            item["end"] *= scale
        audio = altered
        sf.write(path, audio, SR)
    return {"wav": path, "duration": len(audio) / SR, "sentences": sent_info, "words": words,
            "voice_profile": cfg["voice"].get("profile_name", cfg["voice"].get("kokoro_voice")),
            "pitch_semitones": semitones}
