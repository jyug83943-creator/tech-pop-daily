"""Generates the channel logo, banner and video watermark.

Optional: needs `pip install playwright` and a Chromium browser (`playwright install chromium`).
Change NAME / TAGLINE below and rerun to rebrand.
"""
import base64
import math
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "assets" / "fonts"
NAME_TOP, NAME_BOTTOM = "MIND", "POP"
HANDLE = "@MindPopFacts"
TAGLINE = "Mind-blowing facts about everything"
PILL = "5 NEW SHORTS EVERY DAY"

YELLOW, PINK, VIOLET, DEEP, CYAN = "#FFE600", "#FF3D8B", "#3B0F7A", "#14062B", "#2EE6FF"


def burst(cx, cy, r_out, r_in, n=18, rot=-8):
    pts = []
    for i in range(2 * n):
        r = r_out if i % 2 == 0 else r_in
        a = math.radians(rot + i * 180 / n)
        pts.append(f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}")
    return " ".join(pts)


def mark_svg(size=800, bg=True):
    c = size / 2
    sparkle = lambda x, y, s, col: (  # noqa: E731
        f'<path d="M{x},{y - s} Q{x},{y} {x + s},{y} Q{x},{y} {x},{y + s} Q{x},{y} {x - s},{y} Q{x},{y} {x},{y - s}Z" fill="{col}"/>')
    back = (f'<defs><radialGradient id="g" cx="50%" cy="42%" r="70%"><stop offset="0" stop-color="{VIOLET}"/>'
            f'<stop offset="1" stop-color="{DEEP}"/></radialGradient></defs><rect width="{size}" height="{size}" fill="url(#g)"/>') if bg else ""
    s = size / 800
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">
{back}
<polygon points="{burst(c + 10 * s, c + 16 * s, 312 * s, 250 * s)}" fill="#000" opacity="0.35"/>
<polygon points="{burst(c, c, 312 * s, 250 * s)}" fill="{YELLOW}"/>
<circle cx="{c + 8 * s}" cy="{c + 12 * s}" r="{198 * s}" fill="#000" opacity="0.25"/>
<circle cx="{c}" cy="{c}" r="{198 * s}" fill="{PINK}"/>
<text x="{c + 10 * s}" y="{c + 118 * s}" text-anchor="middle" font-family="Anton" font-size="{330 * s}" fill="#000" opacity="0.35">?!</text>
<text x="{c}" y="{c + 106 * s}" text-anchor="middle" font-family="Anton" font-size="{330 * s}" fill="#fff"
      stroke="#1a0533" stroke-width="{10 * s}" paint-order="stroke">?!</text>
{sparkle(c + 250 * s, c - 250 * s, 44 * s, CYAN)}{sparkle(c - 262 * s, c + 236 * s, 30 * s, "#fff")}
</svg>"""


def _font(name):
    data = base64.b64encode((FONTS / name).read_bytes()).decode()
    return f"url(data:font/ttf;base64,{data}) format('truetype')"


def page(body, w, h, transparent=False):
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:Anton;src:{_font("Anton-Regular.ttf")}}}
@font-face{{font-family:PoppinsB;src:{_font("Poppins-Black.ttf")}}}
@font-face{{font-family:PoppinsS;src:{_font("Poppins-SemiBold.ttf")}}}
html,body{{margin:0;width:{w}px;height:{h}px;overflow:hidden;background:{'transparent' if transparent else DEEP}}}
</style></head><body>{body}</body></html>"""


def banner_html():
    W, H = 2560, 1440
    dots = []
    import random
    rng = random.Random(7)
    for _ in range(140):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        r = rng.choice([3, 4, 6, 8, 12])
        col = rng.choice([YELLOW, PINK, CYAN, "#ffffff"])
        dots.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="{col}" opacity="{rng.uniform(0.25, 0.8):.2f}"/>')
    qmarks = []
    for _ in range(22):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        if 420 < x < 2140 and 440 < y < 1000:
            continue
        qmarks.append(f'<text x="{x:.0f}" y="{y:.0f}" font-family="Anton" font-size="{rng.choice([90, 130, 180])}" '
                      f'fill="#fff" opacity="0.06" transform="rotate({rng.uniform(-25, 25):.0f} {x:.0f} {y:.0f})">'
                      f'{rng.choice(["?", "!", "?!"])}</text>')
    logo = mark_svg(330, bg=False)
    body = f"""
<div style="position:relative;width:{W}px;height:{H}px;background:radial-gradient(ellipse at 50% 50%, {VIOLET} 0%, #250a52 38%, {DEEP} 75%);">
  <svg width="{W}" height="{H}" style="position:absolute;left:0;top:0">{''.join(qmarks)}{''.join(dots)}</svg>
  <div id="safe" style="position:absolute;left:{(W - 1546) // 2}px;top:{(H - 423) // 2}px;width:1546px;height:423px;
       display:flex;align-items:center;justify-content:center;gap:46px;">
    <div style="flex:none;width:330px;height:330px">{logo}</div>
    <div id="txt" style="display:flex;flex-direction:column;gap:14px">
      <div style="font-family:Anton;font-size:212px;line-height:200px;letter-spacing:4px;white-space:nowrap">
        <span style="color:#fff;text-shadow:9px 9px 0 {PINK}">{NAME_TOP}</span><span style="color:{YELLOW};text-shadow:9px 9px 0 {PINK}"> {NAME_BOTTOM}</span>
      </div>
      <div style="font-family:PoppinsS;font-size:44px;line-height:54px;color:#fff;white-space:nowrap">{TAGLINE}</div>
      <div style="display:flex;gap:22px;align-items:center;white-space:nowrap;margin-top:6px">
        <span style="font-family:PoppinsB;font-size:30px;line-height:30px;background:{YELLOW};color:#14062B;padding:14px 26px;border-radius:40px">{PILL}</span>
        <span style="font-family:PoppinsS;font-size:34px;color:{CYAN}">{HANDLE}</span>
      </div>
    </div>
  </div>
</div>"""
    return page(body, W, H)


def main():
    out = HERE
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_viewport_size({"width": 800, "height": 800})
        pg.set_content(page(mark_svg(800), 800, 800))
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(out / "logo_800.png"))

        pg.set_viewport_size({"width": 2560, "height": 1440})
        pg.set_content(banner_html())
        pg.wait_for_timeout(300)
        box = pg.evaluate("(() => { const s = document.getElementById('safe').getBoundingClientRect();"
                          " const t = document.getElementById('txt').getBoundingClientRect();"
                          " return [s.left, s.top, s.right, s.bottom, t.left, t.top, t.right, t.bottom]; })()")
        sl, st, sr, sb, tl, tt, tr, tb = box
        print(f"banner text box {tl:.0f},{tt:.0f}-{tr:.0f},{tb:.0f} inside safe area {sl:.0f},{st:.0f}-{sr:.0f},{sb:.0f}:",
              tl >= sl and tr <= sr and tt >= st and tb <= sb)
        pg.screenshot(path=str(out / "banner_2560x1440.png"))

        pg.set_viewport_size({"width": 300, "height": 300})
        pg.set_content(page(mark_svg(300, bg=False), 300, 300, transparent=True))
        pg.wait_for_timeout(200)
        pg.screenshot(path=str(out / "watermark_300.png"), omit_background=True)
        b.close()
    print("Saved logo_800.png, banner_2560x1440.png, watermark_300.png")


if __name__ == "__main__":
    main()
