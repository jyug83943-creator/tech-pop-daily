"""Animated word-by-word captions (ASS subtitles rendered by ffmpeg/libass)."""
import re

WHITE = "&H00FFFFFF"
YELLOW = "&H0000E6FF"   # #FFE600 in ASS BGR order
BLACK = "&H00000000"


def _ass_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _display(token: str) -> str:
    t = token.strip()
    t = re.sub(r"^[\"'(]+|[\"')]+$", "", t)
    t = re.sub(r"[.,;:]+$", "", t)
    t = t.replace("{", "").replace("}", "").replace("\\", "")
    return t.upper()


def _groups(words, max_words=3, max_chars=14):
    groups, cur = [], []
    for w in words:
        disp = _display(w["text"])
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
              sentence_timings=None, script_sentences=None, end_overlay="", overlay_seconds=2.2):
    themes = [
        ("Poppins Black", 100, YELLOW, 8, 5),
        ("Anton", 108, "&H004CFF6B", 7, 3),
        ("Poppins ExtraBold", 92, "&H00FF9A35", 9, 6),
        ("Poppins Black", 96, "&H00FF66E8", 6, 7),
        ("Anton", 112, "&H0000A5FF", 10, 1),
        ("Poppins ExtraBold", 88, "&H00FFFFFF", 4, 0),
    ]
    font, font_size, accent, outline, shadow = themes[theme % len(themes)]
    label_y, handle_y = 200, 315
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{font_size},{WHITE},{WHITE},{BLACK},&H96000000,0,0,0,0,100,100,1,0,1,{outline},{shadow},5,50,50,0,1
Style: Label,Anton,66,{BLACK},{BLACK},{accent},&H00000000,0,0,0,0,100,100,2,0,3,18,0,8,40,40,0,1
Style: Handle,Poppins SemiBold,40,&H40FFFFFF,&H40FFFFFF,&H80000000,&H00000000,0,0,0,0,100,100,1,0,1,2,0,8,40,40,0,1
Style: Fact,Poppins ExtraBold,54,{BLACK},{BLACK},{accent},&HCC000000,0,0,0,0,100,100,1,0,3,14,0,8,70,70,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    if end_overlay:
        text = end_overlay.replace("{", "").replace("}", "").replace("\\", "")[:75]
        overlay_seconds = max(0.5, min(4.0, float(overlay_seconds)))
        lines.append(f"Dialogue: 4,{_ass_time(max(0, duration - overlay_seconds))},{_ass_time(duration)},Handle,,0,0,0,,"
                     f"{{\\an5\\pos(540,1570)\\fs32\\c&H00FFFFFF\\bord3\\shad1\\fad(120,180)}}{text}")
    end_all = _ass_time(duration)
    if label:
        lab = label.upper().replace("{", "").replace("}", "")
        lines.append(f"Dialogue: 2,{_ass_time(0)},{end_all},Label,,0,0,0,,"
                     f"{{\\pos(540,{label_y})\\fscx70\\fscy70\\t(0,180,\\fscx106\\fscy106)\\t(180,300,\\fscx100\\fscy100)}}{lab}")
    if handle:
        lines.append(f"Dialogue: 1,{_ass_time(0)},{end_all},Handle,,0,0,0,,{{\\pos(540,{handle_y})}}{handle}")

    # Two or three editorial knowledge cards create visual hierarchy beyond
    # captions and leave the viewer with memorable facts/numbers.
    cards = 0
    for timing, sentence in zip(sentence_timings or [], script_sentences or []):
        card = sentence.get("onscreen", "").strip().upper()
        if not card or cards >= 3:
            continue
        card = card.replace("{", "").replace("}", "").replace("\\", "")[:32]
        start = float(timing.get("start", 0)) + 0.12
        end = min(float(timing.get("end", start + 1.8)), start + 2.1)
        if end - start < 0.45:
            continue
        x, y = 540, 420
        anim = "\\fad(100,140)\\fscx84\\fscy84\\t(0,140,\\fscx100\\fscy100)"
        lines.append(f"Dialogue: 3,{_ass_time(start)},{_ass_time(end)},Fact,,0,0,0,,"
                     f"{{\\an5\\pos({x},{y}){anim}}}{card}")
        cards += 1

    groups = _groups(words)
    for gi, g in enumerate(groups):
        g_start = g[0]["start"]
        next_start = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else duration
        g_end = min(next_start, g[-1]["end"] + 0.35)
        if g_end - g_start < 0.12:
            g_end = g_start + 0.12
        for wi, w in enumerate(g):
            a = w["start"] if wi else g_start
            b = g[wi + 1]["start"] if wi + 1 < len(g) else g_end
            if b <= a:
                continue
            parts = []
            for wj, x in enumerate(g):
                col = accent if wj == wi else WHITE
                parts.append(f"{{\\c{col}}}{x['disp']}")
            text = " ".join(parts)
            anim = ""
            chars = sum(len(x["disp"]) for x in g)
            est = chars * 0.71 * 100 + (len(g) - 1) * 0.3 * 100
            if est > 950:
                anim += f"\\fs{int(100 * 950 / est)}"
            if wi == 0:
                entrances = [
                    "\\fscx82\\fscy82\\t(0,90,\\fscx108\\fscy108)\\t(90,170,\\fscx100\\fscy100)",
                    "\\frz-3\\fscx88\\fscy88\\t(0,130,\\frz0\\fscx100\\fscy100)",
                    "\\fsp8\\fscx94\\t(0,150,\\fsp1\\fscx100)",
                    "\\fscx112\\fscy112\\t(0,120,\\fscx100\\fscy100)",
                ]
                anim += entrances[theme % len(entrances)]
            lines.append(f"Dialogue: 0,{_ass_time(a)},{_ass_time(b)},Cap,,0,0,0,,{{\\an5\\pos(540,{cap_y}){anim}}}{text}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines) + "\n")
    return out_path
