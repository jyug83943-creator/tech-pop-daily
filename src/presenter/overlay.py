"""Text graphics drawn over the presenter: topic chip, beat cards, word-by-word captions."""
from __future__ import annotations

import re
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from src.common import FONTS

ANTON = str(FONTS / "Anton-Regular.ttf")
POP_X = str(FONTS / "Poppins-ExtraBold.ttf")
POP_S = str(FONTS / "Poppins-SemiBold.ttf")


@lru_cache(maxsize=64)
def font(path: str, size: int):
    return ImageFont.truetype(path, size)


def _rgb(bgr):
    return (int(bgr[2]), int(bgr[1]), int(bgr[0]))


def fit(text: str, path: str, size: int, max_w: int, min_size: int = 28) -> ImageFont.FreeTypeFont:
    while size > min_size:
        f = font(path, size)
        if f.getlength(text) <= max_w:
            return f
        size -= 4
    return font(path, min_size)


def wrap(text: str, f, max_w: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if f.getlength(t) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


class Layer:
    """Ready-to-blend graphic: uint8 BGR colour + float32 alpha (0..1). Converted once, pasted every frame."""

    def __init__(self, col: np.ndarray, a: np.ndarray):
        self.col = np.ascontiguousarray(col, dtype=np.uint8)
        self.a = np.ascontiguousarray(a, dtype=np.float32)
        self.shape = (*self.a.shape, 4)

    @classmethod
    def from_bgra(cls, bgra: np.ndarray) -> "Layer":
        return cls(np.clip(bgra[..., :3], 0, 255), bgra[..., 3] / 255.0)

    def rgba_image(self) -> Image.Image:
        return Image.fromarray(np.dstack([self.col[..., ::-1], (self.a * 255).astype(np.uint8)]), "RGBA")


def to_rgba(img: Image.Image) -> Layer:
    """PIL RGBA -> Layer."""
    a = np.asarray(img)
    return Layer(a[..., 2::-1], a[..., 3].astype(np.float32) / 255.0)


def paste(frame: np.ndarray, layer: Layer, x: int, y: int, alpha: float = 1.0):
    """Alpha-blend a Layer onto a BGR uint8 frame in place."""
    h, w = layer.a.shape
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    a = layer.a[y0 - y:y1 - y, x0 - x:x1 - x]
    if alpha < 0.999:
        a = a * np.float32(alpha)
    col = layer.col[y0 - y:y1 - y, x0 - x:x1 - x]
    frame[y0:y1, x0:x1] = cv2.blendLinear(col, frame[y0:y1, x0:x1], np.ascontiguousarray(a), 1.0 - a)


# ───────────────────────────── chip ─────────────────────────────

def chip(text: str, accent, ink, scale: float = 1.0) -> Layer:
    f = font(POP_X, int(38 * scale))
    tw = int(f.getlength(text.upper()))
    pad = int(26 * scale)
    h = int(66 * scale)
    img = Image.new("RGBA", (tw + pad * 2 + int(30 * scale), h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, img.width - 1, h + 4), radius=h // 2, fill=(0, 0, 0, 120))
    d.rounded_rectangle((0, 0, img.width - 5, h), radius=h // 2, fill=_rgb(accent) + (255,))
    dot = int(14 * scale)
    d.ellipse((pad - 4, h // 2 - dot // 2, pad - 4 + dot, h // 2 + dot // 2), fill=_rgb(ink) + (255,))
    d.text((pad + dot + 6, h // 2), text.upper(), font=f, fill=_rgb(ink) + (255,), anchor="lm")
    return to_rgba(img)


# ───────────────────────────── beat card ─────────────────────────────

def _lh(f, gap: float) -> int:
    """Line height from real glyph extents, so tall Anton lines never touch the next line."""
    return int(f.getbbox("AQgy0")[3] + f.size * gap)


def card(c: dict, accent, ink, width: int, scale: float = 1.0) -> Layer:
    """kicker (small, accent), big (huge Anton), sub (one line of context)."""
    kicker = (c.get("kicker") or "").upper()
    big = (c.get("big") or "").upper()
    sub = c.get("sub") or ""
    inner = width - int(80 * scale)
    parts = []
    if kicker:
        fk = font(POP_X, int(40 * scale))
        parts.append(("k", [kicker], fk, _lh(fk, 0.25)))
    if big:
        fb = fit(big, ANTON, int(190 * scale), inner, int(90 * scale))
        lines = wrap(big, fb, inner)
        if len(lines) > 2:
            fb = font(ANTON, max(int(80 * scale), int(fb.size * 0.75)))
            lines = wrap(big, fb, inner)
        parts.append(("b", lines, fb, _lh(fb, 0.10)))
    if sub:
        fs = font(POP_S, int(46 * scale))
        parts.append(("s", wrap(sub, fs, inner)[:3], fs, _lh(fs, 0.18)))
    h = sum(len(l) * lh for _, l, _, lh in parts) + int(60 * scale)
    img = Image.new("RGBA", (width, h + int(16 * scale)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = int(36 * scale)
    d.rounded_rectangle((int(10 * scale), int(14 * scale), width - 1, h + int(14 * scale)), radius=r, fill=(0, 0, 0, 110))
    d.rounded_rectangle((0, 0, width - int(10 * scale), h), radius=r, fill=(14, 14, 18, 228))
    d.rounded_rectangle((0, 0, int(14 * scale), h), radius=r // 3, fill=_rgb(accent) + (255,))
    y = int(30 * scale)
    for kind, lines, f, lh in parts:
        for ln in lines:
            if kind == "k":
                d.text((width // 2, y), ln, font=f, fill=_rgb(accent) + (255,), anchor="ma")
            elif kind == "b":
                d.text((width // 2 + int(5 * scale), y + int(6 * scale)), ln, font=f, fill=_rgb(accent) + (255,), anchor="ma")
                d.text((width // 2, y), ln, font=f, fill=(255, 255, 255, 255), anchor="ma")
            else:
                d.text((width // 2, y), ln, font=f, fill=(225, 225, 232, 255), anchor="ma")
            y += lh
    return to_rgba(img)


def pop(t: float, dur: float = 0.28) -> tuple[float, float]:
    """(scale, alpha) for a card that appeared t seconds ago: overshoot then settle."""
    if t <= 0:
        return 0.0, 0.0
    if t >= dur:
        return 1.0, 1.0
    p = t / dur
    s = 1 + 2.2 * (p - 1) ** 3 + 1.2 * (p - 1) ** 2      # back-out ease
    return max(0.0, s), min(1.0, p * 2)


def scaled(layer: Layer, s: float) -> Layer:
    if abs(s - 1) < 1e-3:
        return layer
    h, w = layer.a.shape
    size = (max(1, int(w * s)), max(1, int(h * s)))
    return Layer(cv2.resize(layer.col, size, interpolation=cv2.INTER_LINEAR),
                 cv2.resize(layer.a, size, interpolation=cv2.INTER_LINEAR))


# ───────────────────────────── captions ─────────────────────────────

def words_with_times(text: str, start: float, end: float) -> list[tuple[str, float, float]]:
    """Spread a beat's words over its speech span, weighted by length and punctuation pauses."""
    words = text.split()
    if not words:
        return []
    weights = []
    for w in words:
        core = re.sub(r"[^\w]", "", w)
        wt = 0.6 + len(core) * 0.13 + (0.9 if re.search(r"\d", core) else 0)
        if re.search(r"[,;:]$", w):
            wt += 0.35
        if re.search(r"[.!?]$", w):
            wt += 0.55
        weights.append(wt)
    tot = sum(weights)
    out, t = [], start
    for w, wt in zip(words, weights):
        d = (end - start) * wt / tot
        out.append((w, t, t + d))
        t += d
    return out


_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if w != "_"}
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
        "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
        "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19,
        "twentieth": 20, "thirtieth": 30}
_SCALE = {"hundred": 100, "thousand": 1000, "million": 1_000_000}


def _core(w):
    return re.sub(r"[^a-z\-]", "", w.lower())


def _is_num(w):
    c = _core(w)
    return c in _ONES or c in _TENS or c in _SCALE or c in _ORD or (
        "-" in c and all(x in _ONES or x in _TENS or x in _ORD for x in c.split("-")))


def _value(tokens):
    """Spoken number -> (int, ordinal?). Handles years said in pairs ("nineteen ninety seven")."""
    parts = []
    for t in tokens:
        parts += _core(t).split("-")
    ordinal = parts[-1] in _ORD
    vals = [(_ORD.get(x) or _ONES.get(x) or _TENS.get(x) or _SCALE.get(x)) for x in parts]
    if any(x in _SCALE for x in parts):
        total, cur = 0, 0
        for x, v in zip(parts, vals):
            if x in _SCALE:
                cur = max(cur, 1) * v
                if v >= 1000:
                    total, cur = total + cur, 0
            else:
                cur += v
        return total + cur, ordinal
    if len(vals) > 1 and all(v < 10 for v in vals):          # digit by digit: "nine six seven"
        return int("".join(map(str, vals))), ordinal
    # pairs: [teen|tens(+ones)] [tens(+ones)|teen]  -> year-style, e.g. 19|97, 20|13
    groups, cur = [], 0
    for x, v in zip(parts, vals):
        if cur == 0:
            cur = v
        elif x in _TENS or v >= 10:                       # a new pair starts ("ninety" after "nineteen")
            groups.append(cur); cur = v
        else:
            cur += v                                      # "ninety" + "seven"
    groups.append(cur)
    if len(groups) == 2 and groups[0] >= 10:
        return groups[0] * 100 + groups[1], ordinal
    return sum(groups), ordinal


def digits(words):
    """Merge spoken numbers in timed words into digits for captions: 'six hundred and eighty five' -> '685'.
    Small numbers (under 10) stay words; they read better that way."""
    out, i = [], 0
    while i < len(words):
        if _is_num(words[i][0]):
            j = i + 1
            while j < len(words) and (_is_num(words[j][0]) or (
                    _core(words[j][0]) == "and" and j + 1 < len(words) and _is_num(words[j + 1][0])
                    and _core(words[j - 1][0]) in _SCALE)):
                if re.search(r"[.!?,;:]$", words[j - 1][0]):
                    break
                j += 1
            n, ordinal = _value([w[0] for w in words[i:j] if _core(w[0]) != "and"])
            if n >= 10 or j - i > 1:
                tail = re.search(r"[.!?,;:]+$", words[j - 1][0])
                txt = f"{n:,}" if n >= 10000 else str(n)
                if ordinal:
                    txt += "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
                out.append((txt + (tail.group(0) if tail else ""), words[i][1], words[j - 1][2]))
                i = j
                continue
        out.append(words[i])
        i += 1
    return out


def groups(words, max_words=3, max_chars=16):
    gs, cur = [], []
    for w in words:
        txt = " ".join(x[0] for x in cur + [w])
        if cur and (len(cur) >= max_words or len(txt) > max_chars or re.search(r"[.!?,]$", cur[-1][0])):
            gs.append(cur); cur = []
        cur.append(w)
    if cur:
        gs.append(cur)
    return gs


def _clean(w: str) -> str:
    return re.sub(r"[^\w'%$#&\-.]", "", w).rstrip(".").upper()


@lru_cache(maxsize=512)
def caption(words: tuple, active: int, hi_bgr: tuple, size: int, max_w: int) -> Layer:
    toks = [_clean(w) for w in words]
    line = " ".join(toks)
    f = fit(line, ANTON, size, max_w, int(size * 0.6))
    stroke = max(4, f.size // 11)
    sp = f.getlength(" ")
    total = sum(f.getlength(t) for t in toks) + sp * (len(toks) - 1)
    pad = stroke * 3
    img = Image.new("RGBA", (int(total + pad * 2), int(f.size * 1.45 + pad)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x = pad
    for i, t in enumerate(toks):
        col = _rgb(hi_bgr) + (255,) if i == active else (255, 255, 255, 255)
        d.text((x, pad // 2), t, font=f, fill=col, stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
        x += f.getlength(t) + sp
    layer = to_rgba(img)
    sh = cv2.GaussianBlur(layer.a, (0, 0), stroke) * 0.55               # soft drop shadow
    sh = cv2.warpAffine(sh, np.float32([[1, 0, 0], [0, 1, stroke]]), (sh.shape[1], sh.shape[0]))
    out_a = np.maximum(layer.a, sh)
    col = (layer.col.astype(np.float32) * (layer.a / np.maximum(out_a, 1e-4))[..., None])  # shadow is black
    return Layer(col, out_a)


def progress_bar(frame: np.ndarray, p: float, accent, h: int = 8):
    W = frame.shape[1]
    frame[:h, :] = (frame[:h, :] * 0.4).astype(np.uint8)
    frame[:h, : int(W * p)] = accent
