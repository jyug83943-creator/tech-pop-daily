// Sketch boards for the 16:9 sketch look: one hand-drawn diagram per scene (flow, compare, timeline, table, bars,
// lineup). Each item draws itself on from the frame Python timed to the narration (board.at[i]): ink strokes first,
// then its words. Strokes wobble from a seeded random source, so every frame is a pure function of its number.
const INK = '#2b2a33', RED = '#c8452f', BLUE = '#2f5f9a', HI = 'rgba(255,214,64,.55)', SOFT = '#6b6460';
export const FONT = (w, px, fam = 'FilmBold') => `${w} ${px}px ${fam}, FilmHindi`;
const DRAW = 12; // frames a stroke takes to draw on
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const ease = (t) => 1 - (1 - t) ** 3;
const rnd = (seed) => { let s = (seed * 2654435761) >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); };

/** A wobbly ink polyline drawn up to `p` (0..1) of its length. */
export function ink(g, pts, seed, p = 1, width = 4, color = INK) {
  if (p <= 0 || pts.length < 2) return;
  const r = rnd(seed), j = () => (r() - .5) * 3.2;
  const segs = []; let total = 0;
  for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); segs.push(d); total += d; }
  let left = total * clamp(p);
  g.save(); g.strokeStyle = color; g.lineWidth = width; g.lineCap = 'round'; g.lineJoin = 'round';
  for (const pass of [0, 1]) { // a second, thinner pass makes it read as pen, not vector
    let budget = left; g.globalAlpha = pass ? .45 : 1; g.lineWidth = pass ? width * .5 : width;
    g.beginPath(); g.moveTo(pts[0][0] + j(), pts[0][1] + j());
    for (let i = 1; i < pts.length && budget > 0; i++) {
      const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], t = Math.min(1, budget / segs[i - 1]);
      const mx = (x0 + x1) / 2 + j() * 1.6, my = (y0 + y1) / 2 + j() * 1.6;
      if (t < 1) g.lineTo(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t); else g.quadraticCurveTo(mx, my, x1 + j(), y1 + j());
      budget -= segs[i - 1];
    }
    g.stroke();
  }
  g.restore();
}
export function roughRect(g, x, y, w, h, seed, p = 1, width = 4, color = INK, fill = null) {
  if (fill && p > .3) { g.save(); g.globalAlpha = clamp((p - .3) / .5); g.fillStyle = fill; g.fillRect(x + 3, y + 3, w - 6, h - 6); g.restore(); }
  ink(g, [[x - 4, y], [x + w + 3, y + 1], [x + w, y + h + 3], [x - 1, y + h], [x + 1, y - 5]], seed, p, width, color);
}
function arrow(g, x0, y0, x1, y1, seed, p) {
  ink(g, [[x0, y0], [x1, y1]], seed, p, 4, RED);
  if (p >= 1) { const a = Math.atan2(y1 - y0, x1 - x0), L = 20;
    ink(g, [[x1 - L * Math.cos(a - .45), y1 - L * Math.sin(a - .45)], [x1, y1], [x1 - L * Math.cos(a + .45), y1 - L * Math.sin(a + .45)]], seed + 1, 1, 4, RED); }
}

/** Lines of `text` that fit `maxW`, shrinking the font from `px` down to `min` before wrapping to `rows` lines. */
export function fit(g, text, weight, px, maxW, rows = 2, min = 22, fam = 'FilmBold') {
  for (let size = px; size >= min; size -= 2) {
    g.font = FONT(weight, size, fam); const lines = []; let cur = '';
    for (const w of String(text).split(' ')) { const t = cur ? cur + ' ' + w : w; if (g.measureText(t).width > maxW && cur) { lines.push(cur); cur = w; } else cur = t; }
    if (cur) lines.push(cur);
    if (lines.length <= rows && lines.every(l => g.measureText(l).width <= maxW)) return { lines, size };
  }
  g.font = FONT(weight, min, fam); return { lines: [String(text)], size: min };
}
function words(g, text, x, y, maxW, { px = 34, weight = 800, rows = 2, color = INK, align = 'center', a = 1, fam = 'FilmBold' } = {}) {
  if (a <= 0) return 0;
  const { lines, size } = fit(g, text, weight, px, maxW, rows, 22, fam), lh = size * 1.22;
  g.save(); g.globalAlpha *= clamp(a); g.font = FONT(weight, size, fam); g.fillStyle = color; g.textAlign = align; g.textBaseline = 'middle';
  lines.forEach((l, i) => g.fillText(l, x, y + (i - (lines.length - 1) / 2) * lh, maxW)); g.restore();
  return lines.length * lh;
}
const prog = (f, t, len = DRAW) => ease(clamp((f - t) / len));
const after = (f, t) => clamp((f - t - DRAW * .7) / 8); // words fade in as their stroke finishes

// ───────────── board types ─────────────
function flow(g, b, f, x, y, w, h) {
  const n = b.items.length, gap = n > 4 ? 46 : 70, bw = Math.min(330, (w - gap * (n - 1)) / n), total = bw * n + gap * (n - 1), bh = Math.min(300, h * .6);
  const x0 = x + (w - total) / 2, cy = y + h / 2;
  b.items.forEach((it, i) => {
    const bx = x0 + i * (bw + gap), t = b.at[i];
    if (i) arrow(g, bx - gap + 10, cy, bx - 12, cy, 40 + i, prog(f, t - 6, 8));
    roughRect(g, bx, cy - bh / 2, bw, bh, 10 + i, prog(f, t), 5, INK, i === n - 1 ? HI : '#fffaf0');
    g.save(); g.font = FONT(800, 30, 'FilmTitle'); g.fillStyle = RED; g.globalAlpha = after(f, t); g.textAlign = 'left'; g.textBaseline = 'top'; g.fillText(String(i + 1), bx + 14, cy - bh / 2 + 10); g.restore();
    words(g, it.label, bx + bw / 2, cy + 8, bw - 28, { px: 44, rows: 4, a: after(f, t) });
  });
}
function compare(g, b, f, x, y, w, h) {
  const cw = (w - 140) / 2;
  b.items.forEach((it, i) => {
    const cx = x + i * (cw + 140), t = b.at[i], col = i ? BLUE : RED;
    roughRect(g, cx, y + 10, cw, 96, 20 + i, prog(f, t), 5, col, i ? 'rgba(47,95,154,.12)' : 'rgba(200,69,47,.12)');
    words(g, it.label, cx + cw / 2, y + 58, cw - 40, { px: 44, rows: 1, color: col, a: after(f, t) });
    (it.points || []).forEach((pt, k) => {
      const py = y + 170 + k * Math.min(130, (h - 190) / 3), tk = t + 10 + k * 10;
      ink(g, [[cx + 18, py], [cx + 36, py]], 60 + i * 5 + k, prog(f, tk, 6), 6, col);
      words(g, pt, cx + 60, py, cw - 80, { px: 36, rows: 2, align: 'left', a: after(f, tk) });
    });
  });
  const vs = prog(f, Math.min(...b.at) + 4); if (vs > 0) {
    g.save(); g.translate(x + w / 2, y + h / 2 - 20); g.scale(vs, vs); g.beginPath(); g.arc(0, 0, 50, 0, 7); g.fillStyle = INK; g.fill();
    g.font = FONT(400, 46, 'FilmTitle'); g.fillStyle = '#f4ecd8'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('VS', 0, 3); g.restore();
  }
}
function timeline(g, b, f, x, y, w, h) {
  const n = b.items.length, ly = y + h * .5, step = (w - 120) / (n - 1 || 1), x0 = x + 60;
  const lastT = b.at[n - 1] + DRAW, lineP = clamp((f - b.at[0] + 6) / (lastT - b.at[0] + 6));
  ink(g, [[x0 - 30, ly], [x0 + step * (n - 1) + 30, ly]], 77, lineP, 5, INK);
  b.items.forEach((it, i) => {
    const tx = x0 + i * step, t = b.at[i], p = prog(f, t, 8);
    if (p > 0) { g.save(); g.beginPath(); g.arc(tx, ly, 14 * p, 0, 7); g.fillStyle = i === n - 1 ? RED : INK; g.fill(); g.restore(); }
    words(g, it.when, tx, ly - 70, step - 20, { px: 46, rows: 1, color: RED, a: after(f, t), fam: 'FilmTitle', weight: 400 });
    words(g, it.label, tx, ly + 90, Math.min(step - 16, 300), { px: 32, rows: 3, a: after(f, t) });
  });
}
function asOf(g, b, f, x, y, w, h) {
  if (!b.as_of) return;
  g.save(); g.globalAlpha = after(f, b.at[0]); g.font = FONT(600, 34, 'FilmHand'); g.fillStyle = SOFT; g.textAlign = 'right'; g.textBaseline = 'alphabetic';
  g.fillText('as of ' + b.as_of, x + w - 8, y + h - 4); g.restore();
}
function table(g, b, f, x, y, w, h) {
  const cols = b.columns, rows = b.items.length, rh = Math.min(78, (h - 50) / (rows + 1)), cw = w / cols.length;
  const head = prog(f, b.at[0] - 10, 10);
  roughRect(g, x, y, w, rh, 90, head, 4, INK, 'rgba(43,42,51,.9)');
  cols.forEach((c, k) => words(g, c, x + cw * k + cw / 2, y + rh / 2, cw - 24, { px: 32, rows: 1, color: '#f4ecd8', a: after(f, b.at[0] - 10) }));
  b.items.forEach((it, i) => {
    const ry = y + rh * (i + 1), t = b.at[i], p = prog(f, t);
    const live = f >= t && (i === rows - 1 || f < b.at[i + 1]);
    if (live && p > .5) { g.save(); g.fillStyle = HI; g.globalAlpha = clamp((p - .5) * 2); g.fillRect(x + 4, ry + 6, w * p - 8, rh - 12); g.restore(); }
    ink(g, [[x, ry + rh], [x + w, ry + rh]], 100 + i, p, 3, SOFT);
    it.cells.forEach((c, k) => words(g, c, x + cw * k + cw / 2, ry + rh / 2, cw - 24, { px: 32, rows: 1, a: after(f, t) }));
  });
  asOf(g, b, f, x, y, w, h);
}
function bars(g, b, f, x, y, w, h) {
  const n = b.items.length, max = Math.max(...b.items.map(it => it.value), 1), lw = Math.min(300, w * .26), bh = Math.min(64, (h - 60) / n - 16);
  const area = w - lw - 190, step = (h - 50) / n;
  b.items.forEach((it, i) => {
    const by = y + i * step + (step - bh) / 2, t = b.at[i], grow = prog(f, t, 20), len = area * it.value / max;
    words(g, it.label, x + lw - 16, by + bh / 2, lw - 20, { px: 34, rows: 1, align: 'right', a: after(f, t - 8) });
    if (grow > 0) { g.save(); g.fillStyle = i % 2 ? 'rgba(47,95,154,.75)' : 'rgba(200,69,47,.78)'; g.fillRect(x + lw, by + 4, len * grow, bh - 8); g.restore();
      roughRect(g, x + lw, by, Math.max(8, len * grow), bh, 120 + i, 1, 3); }
    const dec = String(it.value).includes('.') ? String(it.value).split('.')[1].length : 0;
    const shown = (it.value * grow).toFixed(dec) + (b.unit ? ' ' + b.unit : '');
    if (grow > 0) { g.save(); g.font = FONT(400, 40, 'FilmTitle'); g.fillStyle = INK; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(shown, x + lw + len * grow + 16, by + bh / 2 + 2); g.restore(); }
  });
  asOf(g, b, f, x, y, w, h);
}
function lineup(g, b, f, x, y, w, h) {
  const half = Math.ceil(b.items.length / 2), cw = w / 2, rh = Math.min(96, (h - 20) / half);
  b.items.forEach((it, i) => {
    const col = i < half ? 0 : 1, row = col ? i - half : i, rx = x + col * cw + 16, ry = y + row * rh, t = b.at[i];
    const p = prog(f, t, 8); if (p <= 0) return;
    g.save(); g.globalAlpha = p; g.beginPath(); g.arc(rx + 26, ry + rh / 2, 24, 0, 7); g.fillStyle = i >= 11 ? SOFT : INK; g.fill();
    g.font = FONT(400, 28, 'FilmTitle'); g.fillStyle = '#f4ecd8'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(i >= 11 ? 'IP' : String(i + 1), rx + 26, ry + rh / 2 + 2); g.restore();
    words(g, it.label, rx + 66, ry + rh / 2 - (it.role ? 13 : 0), cw - 110, { px: 34, rows: 1, align: 'left', a: after(f, t - 4) });
    if (it.role) words(g, it.role, rx + 66, ry + rh / 2 + 22, cw - 110, { px: 24, rows: 1, align: 'left', color: SOFT, weight: 600, fam: 'FilmSemi', a: after(f, t - 4) });
  });
}
const TYPES = { flow, compare, timeline, table, bars, lineup };

/** Draw `board` as it stands at frame f inside box {x, y, w, h}: a handwritten title, then the diagram. */
export function drawBoard(g, board, f, box) {
  if (!board || !TYPES[board.type]) return;
  const { x, y, w, h } = box, t0 = Math.min(...board.at) - 14;
  const tp = clamp((f - t0) / 10);
  if (tp > 0) {
    g.save(); g.globalAlpha *= tp; const { size } = fit(g, board.title, 600, 64, w - 40, 1, 34, 'FilmHand');
    g.font = FONT(600, size, 'FilmHand'); g.fillStyle = INK; g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillText(board.title, x + 4, y + 56);
    const tw = Math.min(w - 40, g.measureText(board.title).width); g.restore();
    ink(g, [[x, y + 70], [x + tw + 16, y + 66]], 3, tp, 5, RED);
  }
  TYPES[board.type](g, board, f, x, y + 100, w, h - 100);
}
