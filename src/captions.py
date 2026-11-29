"""Animated word-by-word captions (ASS subtitles rendered by ffmpeg/libass)."""
import re
from functools import lru_cache

from PIL import ImageFont

from .common import FONTS

WHITE = "&H00FFFFFF"
YELLOW = "&H0000E6FF"   # #FFE600 in ASS BGR order
BLACK = "&H00000000"


def _ass_time(t: float) -> str:
    ticks = max(0, round(t * 100))
    h, ticks = divmod(ticks, 360000)
    m, ticks = divmod(ticks, 6000)
    s, cs = divmod(ticks, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _safe_text(text):
    return re.sub(r"[{}\\\\\r\n]", "", str(text))


@lru_cache(maxsize=12)
def _font(name, size):
    target = re.sub(r"[^a-z]", "", name.lower())
    for path in sorted(FONTS.glob("*.ttf")):
        if re.sub(r"[^a-z]", "", path.stem.lower()).removesuffix("regular") == target:
            return ImageFont.truetype(str(path), size)
    return None


def _fit_size(text, name, size, width, spacing=1, scale=1.12):
    """Reserve room for the widest entrance animation, using the bundled font."""
    font = _font(name, size)
    measured = font.getlength(text) if font else len(text) * size * 0.71
    letter_spacing = max(0, len(text) - 1) * spacing
    available = max(1, width / scale - letter_spacing)
    fitted = max(1, min(size, int(size * available / max(1, measured))))
    # Font hinting can round glyph advances up at a smaller size.
    while font and fitted > 1 and (_font(name, fitted).getlength(text) + letter_spacing) * scale > width:
        fitted -= 1
    return fitted


_DEV_RUN = re.compile("[ऀ-ॿ]+|[^ऀ-ॿ]+")


def _mixed_fonts(text: str, dev_font: str, latin_font: str = "Poppins ExtraBold") -> str:
    """Devanagari fonts have no Latin letters: switch font per script run so mixed Hinglish stays one look."""
    out = []
    for run in _DEV_RUN.findall(text):
        name = dev_font if "ऀ" <= run[0] <= "ॿ" else latin_font
        out.append(run if run.isspace() or run.startswith("{") else f"{{\\fn{name}}}{run}")
    return "".join(out)


def _display(token: str, uppercase=True) -> str:
    t = token.strip()
    t = re.sub(r"^[\"'(]+|[\"')]+$", "", t)
    t = re.sub(r"[.,;:]+$", "", t)
    t = t.replace("{", "").replace("}", "").replace("\\", "")
    return t.upper() if uppercase else t


def _groups(words, max_words=3, max_chars=14, uppercase=True):
    groups, cur = [], []
    for w in words:
        disp = _display(w["text"], uppercase=uppercase)
        if not re.search(r"\w", disp):
            continue
        item = dict(w, disp=disp)
        if cur:
            chars = sum(len(x["disp"]) for x in cur) + len(cur) + len(disp)
            prev = cur[-1]
            if (len(cur) >= max_words or chars > max_chars or prev["sent"] != w["sent"]
                    or re.search(r"[.,;:!?—]$", prev["text"])):
                groups.append(cur)
                cur = []
        cur.append(item)
    if cur:
        groups.append(cur)
    return groups


def build_ass(words, label, handle, duration, out_path, cap_y=1380, theme=0,
              sentence_timings=None, script_sentences=None, end_overlay="", overlay_seconds=2.2,
              max_words=3, max_chars=14, caption_width=860, font_name="", accent_hex="",
              entrance=None, pattern="outline", series_tag="", layout="center", casing="upper",
              headline_style="filled", headline_seconds=2.4, overlay_y=1570):
    themes = [
        ("Poppins Black", 100, YELLOW, 8, 5),
        ("Anton", 108, "&H004CFF6B", 7, 3),
        ("Poppins ExtraBold", 92, "&H00FF9A35", 9, 6),
        ("Poppins Black", 96, "&H00FF66E8", 6, 7),
        ("Anton", 112, "&H0000A5FF", 10, 1),
        ("Poppins ExtraBold", 88, "&H00FFFFFF", 4, 0),
        ("Anton", 110, "&H00FFD54F", 9, 4),
        ("Poppins Black", 94, "&H00A0FF7A", 7, 5),
    ]
    font, font_size, accent, outline, shadow = themes[theme % len(themes)]
    if font_name:
        font = font_name
    if accent_hex:
        value = accent_hex.lstrip("#")
        accent = "&H00" + value[4:6] + value[2:4] + value[:2]
    border_style = 3 if pattern == "box" else 1
    if pattern == "box":
        outline, shadow = 10, 0
    elif pattern == "shadow":
        outline, shadow = 4, 7
    if headline_style == "minimal":
        outline, shadow = min(outline, 4), min(shadow, 2)
    label_primary = BLACK if headline_style == "filled" else WHITE
    label_border, label_outline = (3, 12) if headline_style == "filled" else (1, 3)
    label_outline_color = accent if headline_style == "filled" else BLACK
    cap_anchor = r"\an4\pos(110," + str(cap_y) + ")" if layout == "left" else r"\an5\pos(500," + str(cap_y) + ")"
    # Preserve room for right-side player controls in both layouts.
    caption_width = min(caption_width, 790 if layout == "left" else 800)
    label_y, handle_y = 260, 365
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{font_size},{WHITE},{WHITE},{BLACK},&H96000000,0,0,0,0,100,100,1,0,{border_style},{outline},{shadow},5,50,50,0,1
Style: Label,Anton,66,{label_primary},{label_primary},{label_outline_color},&H00000000,0,0,0,0,100,100,2,0,{label_border},{label_outline},0,8,40,40,0,1
Style: Handle,Poppins SemiBold,40,&H40FFFFFF,&H40FFFFFF,&H80000000,&H00000000,0,0,0,0,100,100,1,0,1,2,0,8,40,40,0,1
Style: Fact,Poppins ExtraBold,54,{BLACK},{BLACK},{accent},&HCC000000,0,0,0,0,100,100,1,0,3,14,0,8,70,70,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    if series_tag:
        badge = _safe_text(series_tag.upper())[:28]
        size = _fit_size(badge, "Poppins SemiBold", 28, 700)
        lines.append(f"Dialogue: 1,{_ass_time(0)},{_ass_time(duration)},Handle,,0,0,0,,"
                     f"{{\\an5\\pos(540,180)\\fs{size}\\c&H00FFFFFF\\bord2\\shad1}}{badge}")
    if end_overlay:
        text = _safe_text(end_overlay)[:75]
        overlay_size = _fit_size(text, "Poppins ExtraBold", 54, 880)
        overlay_seconds = max(0.5, min(4.0, float(overlay_seconds)))
        # Accent plate (Fact style) so the closer reads as an end card, not a footnote.
        lines.append(f"Dialogue: 4,{_ass_time(max(0, duration - overlay_seconds))},{_ass_time(duration)},Fact,,0,0,0,,"
                     f"{{\\an5\\pos(540,{int(overlay_y)})\\fs{overlay_size}\\fad(120,180)"
                     f"\\fscx86\\fscy86\\t(0,160,\\fscx100\\fscy100)}}{text}")
    end_all = _ass_time(duration)
    if label:
        lab = _safe_text(label if headline_style == "minimal" else label.upper())
        label_size = _fit_size(lab, "Anton", 66, 880, spacing=2)
        title_end = _ass_time(min(duration, headline_seconds))
        title_anim = ("\\fad(0,140)" if headline_style == "minimal" else
                      "\\fad(0,120)\\fscx94\\fscy94\\t(0,150,\\fscx100\\fscy100)")
        lines.append(f"Dialogue: 2,{_ass_time(0)},{title_end},Label,,0,0,0,,"
                     f"{{\\pos(540,{label_y})\\fs{label_size}{title_anim}}}{lab}")
        if headline_style == "underline":
            lines.append(f"Dialogue: 1,{_ass_time(0)},{title_end},Handle,,0,0,0,,"
                         f"{{\\an7\\pos(430,345)\\p1\\bord0\\shad0\\c{accent}\\fad(0,120)}}m 0 0 l 220 0 220 6 0 6{{\\p0}}")
    if handle:
        handle = _safe_text(handle)
        handle_size = _fit_size(handle, "Poppins SemiBold", 40, 900)
        lines.append(f"Dialogue: 1,{_ass_time(0)},{end_all},Handle,,0,0,0,,{{\\pos(540,{handle_y})\\fs{handle_size}}}{handle}")

    # Two or three editorial knowledge cards create visual hierarchy beyond
    # captions and leave the viewer with memorable facts/numbers.
    cards = 0
    for timing, sentence in zip(sentence_timings or [], script_sentences or []):
        card = sentence.get("onscreen", "").strip().upper()
        if not card or cards >= 3:
            continue
        card = _safe_text(card)[:32]
        card_size = _fit_size(card, "Poppins ExtraBold", 54, 880)
        start = float(timing.get("start", 0)) + 0.12
        end = min(float(timing.get("end", start + 1.8)), start + 2.1)
        if end - start < 0.45:
            continue
        x, y = 540, 420
        anim = "\\fad(100,140)\\fscx84\\fscy84\\t(0,140,\\fscx100\\fscy100)"
        lines.append(f"Dialogue: 3,{_ass_time(start)},{_ass_time(end)},Fact,,0,0,0,,"
                     f"{{\\an5\\pos({x},{y})\\fs{card_size}{anim}}}{card}")
        cards += 1

    groups = _groups(words, max_words=max_words, max_chars=max_chars, uppercase=casing == "upper")
    for gi, g in enumerate(groups):
        g_start = g[0]["start"]
        next_start = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else duration
        g_end = min(duration, next_start, max(g_start + 0.12, g[-1]["end"] + 0.35))
        group_size = _fit_size(" ".join(x["disp"] for x in g), font, font_size, caption_width, spacing=8)
        for wi, w in enumerate(g):
            a = w["start"] if wi else g_start
            b = min(duration, g[wi + 1]["start"]) if wi + 1 < len(g) else g_end
            if b <= a:
                continue
            parts = []
            for wj, x in enumerate(g):
                col = accent if wj == wi else WHITE
                disp = _mixed_fonts(x["disp"], font) if "Devanagari" in font else x["disp"]
                parts.append(f"{{\\c{col}}}{disp}")
            text = " ".join(parts)
            anim = f"\\fs{group_size}"
            if wi == 0:
                entrances = [
                    "\\fscx82\\fscy82\\t(0,90,\\fscx108\\fscy108)\\t(90,170,\\fscx100\\fscy100)",
                    "\\frz-3\\fscx88\\fscy88\\t(0,130,\\frz0\\fscx100\\fscy100)",
                    "\\fsp8\\fscx94\\t(0,150,\\fsp1\\fscx100)",
                    "\\fscx112\\fscy112\\t(0,120,\\fscx100\\fscy100)",
                    "\\fscx100\\fscy85\\t(0,140,\\fscy100)\\fad(45,0)",
                    "\\fscx85\\fscy100\\t(0,140,\\fscx100)\\fad(45,0)",
                ]
                anim += entrances[(theme if entrance is None else entrance) % len(entrances)]
            lines.append(f"Dialogue: 0,{_ass_time(a)},{_ass_time(b)},Cap,,0,0,0,,{{{cap_anchor}{anim}}}{text}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines) + "\n")
    return out_path
