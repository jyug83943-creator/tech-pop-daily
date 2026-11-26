// Explainer look for the flat engine: a narrated, data-backed story in a muted, warm, flat-vector style.
// Adds a colour grade, subtitle captions and the information layer the format needs: a place/date card, an era
// badge, a SPECULATION-style tag, a myth-check verdict stamp, a big-number card, and question/answer cards.
// Pure functions of spec.json + the frame number, like the rest of the engine.
import { M } from './motion.js';
import { W, H, clamp, beatAt } from './stage.js';

const PAPER = '#f2e7cf', DARK = '#2a1f16', RED = '#8e2f22', GOLD = '#e8be55', CREAM = '#fff8ea';
const VERDICT = { 'TRUE': '#3f7d4a', 'MOSTLY TRUE': '#5f8a3f', 'HALF TRUE': '#c98a1e', 'MOSTLY FALSE': '#b5522a', 'FALSE': '#a8322a' };
const HOLD = 8; // frames a card takes to fade at the end of its scene or beat

let buf;
const box = (g, x, y, w, h, r) => { g.beginPath(); g.roundRect(x, y, w, h, r); };
const fadeOut = (f, end) => 1 - clamp((f - (end - HOLD)) / HOLD);

/** Muted warm grade over the drawn world: lower saturation, a sepia lift and a soft brown vignette. */
export function grade(g) {
  if (!buf) { buf = document.createElement('canvas'); buf.width = W; buf.height = H; }
  const b = buf.getContext('2d');
  b.setTransform(1, 0, 0, 1, 0, 0); b.clearRect(0, 0, W, H); b.drawImage(g.canvas, 0, 0);
  g.save(); g.setTransform(1, 0, 0, 1, 0, 0);
  g.filter = 'saturate(.6) sepia(.3) contrast(.92) brightness(1.05)'; g.drawImage(buf, 0, 0); g.filter = 'none';
  g.globalCompositeOperation = 'soft-light'; g.fillStyle = 'rgba(255,210,150,.35)'; g.fillRect(0, 0, W, H);
  g.globalCompositeOperation = 'source-over';
  const v = g.createRadialGradient(540, 900, 560, 540, 960, 1300);
  v.addColorStop(0, 'rgba(40,24,10,0)'); v.addColorStop(1, 'rgba(40,24,10,.3)'); g.fillStyle = v; g.fillRect(0, 0, W, H);
  g.restore();
}

// ───────────── scene cards (top left, stacked) ─────────────
function tagChip(g, text, x, y, p) {
  g.font = '800 38px FilmBold'; const tw = g.measureText(text).width, w = tw + 130, h = 72;
  g.save(); g.translate(x - (1 - p) * 60, y); g.globalAlpha = clamp(p);
  g.fillStyle = 'rgba(28,22,16,.9)'; box(g, 0, 0, w, h, 6); g.fill();
  g.save(); box(g, 10, 10, 56, h - 20, 3); g.clip(); g.fillStyle = GOLD; g.fillRect(10, 10, 56, h - 20);
  g.strokeStyle = DARK; g.lineWidth = 9; for (let i = -2; i < 6; i++) { g.beginPath(); g.moveTo(10 + i * 18, h); g.lineTo(10 + i * 18 + 40, 0); g.stroke(); } g.restore();
  g.fillStyle = PAPER; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(text, 86, h / 2 + 2);
  g.restore(); return h;
}
function placeCard(g, text, x, y, p) {
  g.font = '800 40px FilmBold'; const tw = g.measureText(text).width, w = Math.min(tw + 64, W - 2 * x), h = 78;
  g.save(); g.translate(x - (1 - M.easeOut(p)) * (w + 60), y);
  g.fillStyle = 'rgba(0,0,0,.18)'; box(g, 8, 8, w, h, 4); g.fill();
  g.fillStyle = PAPER; box(g, 0, 0, w, h, 4); g.fill(); g.fillStyle = RED; g.fillRect(0, 0, 12, h);
  g.fillStyle = DARK; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(text, 34, h / 2 + 2, w - 52);
  g.restore(); return h;
}
function eraBadge(g, era, sub, x, y, p) {
  g.font = '86px FilmTitle'; const ew = g.measureText(era).width; g.font = '800 30px FilmBold'; const sw = sub ? g.measureText(sub).width : 0;
  const w = Math.max(ew, sw) + 70, h = sub ? 168 : 124, s = M.back(clamp(p));
  g.save(); g.translate(x + w / 2, y + h / 2); g.scale(s, s); g.translate(-w / 2, -h / 2);
  g.fillStyle = 'rgba(24,18,12,.92)'; box(g, 0, 0, w, h, 6); g.fill();
  g.strokeStyle = GOLD; g.lineWidth = 4; box(g, 10, 10, w - 20, h - 20, 3); g.stroke();
  g.textAlign = 'center'; g.textBaseline = 'alphabetic'; g.fillStyle = GOLD; g.font = '86px FilmTitle'; g.fillText(era, w / 2, 104);
  if (sub) { g.fillStyle = PAPER; g.font = '800 30px FilmBold'; g.fillText(sub, w / 2, 146); }
  g.restore(); return h;
}
function sceneCards(g, sc, f) {
  // a big-number card or verdict stamp takes the top band, so the place and era cards step aside for it
  const b = beatAt(sc, f), busy = b && (b.stat || b.verdict) ? clamp((f - b.a) / HOLD) * fadeOut(f, b.b) : 0;
  const l = f - sc.a, out = fadeOut(f, sc.b) * (1 - busy); if (out <= 0) return;
  let y = 120; const x = 44;
  g.save(); g.globalAlpha = out;
  if (sc.tag) y += tagChip(g, sc.tag, x, y, clamp(l / 12)) + 20;
  if (sc.place) y += placeCard(g, sc.place, x, y, clamp((l - 4) / 16)) + 20;
  if (sc.era) eraBadge(g, sc.era, sc.era_sub, x, y, clamp((l - 10) / 14));
  g.restore();
}

// ───────────── beat cards ─────────────
function counted(value, p) {
  const m = /^([^\d]*)([\d][\d,]*(?:\.\d+)?)(.*)$/.exec(value);
  if (!m || /^(1[0-9]{3}|20[0-9]{2})$/.test(m[2])) return value; // years stay still
  const n = parseFloat(m[2].replace(/,/g, '')), dec = (m[2].split('.')[1] || '').length;
  let s = (n * M.easeOut(p)).toFixed(dec);
  if (m[2].includes(',')) s = Number(s).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
  return m[1] + s + m[3];
}
function statCard(g, stat, l, end, f) {
  const p = clamp(l / 12), a = fadeOut(f, end); if (a <= 0) return;
  g.font = '150px FilmTitle'; const vw = g.measureText(stat.value).width; g.font = '800 36px FilmBold'; const lw = g.measureText(stat.label || '').width;
  const w = Math.min(980, Math.max(vw, lw) + 110), h = stat.label ? 250 : 200, y = 140 + (1 - M.easeOut(p)) * 40;
  g.save(); g.globalAlpha = a * clamp(p * 1.5);
  g.fillStyle = 'rgba(0,0,0,.2)'; box(g, 540 - w / 2 + 10, y + 10, w, h, 10); g.fill();
  g.fillStyle = PAPER; box(g, 540 - w / 2, y, w, h, 10); g.fill(); g.fillStyle = RED; g.fillRect(540 - w / 2, y + h - 14, w, 14);
  g.textAlign = 'center'; g.textBaseline = 'alphabetic'; g.fillStyle = DARK; g.font = '150px FilmTitle';
  g.fillText(counted(stat.value, clamp(l / 26)), 540, y + 160, w - 60);
  if (stat.label) { g.font = '800 36px FilmBold'; g.fillStyle = '#5a4634'; g.fillText(stat.label, 540, y + 214, w - 60); }
  g.restore();
}
function verdictStamp(g, verdict, l, end, f, y) {
  const a = fadeOut(f, end); if (a <= 0 || l < 0) return;
  const col = VERDICT[verdict] || RED, slam = clamp(l / 9), s = 1 + (1 - M.easeOut(slam)) * .7;
  g.font = '118px FilmTitle'; const tw = g.measureText(verdict).width, w = tw + 100, h = 220;
  g.save(); g.globalAlpha = a * clamp(slam * 2); g.translate(540, y); g.rotate(-.08); g.scale(s, s);
  g.fillStyle = 'rgba(242,231,207,.93)'; box(g, -w / 2, -h / 2, w, h, 12); g.fill();
  g.strokeStyle = col; g.lineWidth = 10; box(g, -w / 2 + 8, -h / 2 + 8, w - 16, h - 16, 8); g.stroke();
  g.lineWidth = 3; box(g, -w / 2 + 22, -h / 2 + 22, w - 44, h - 44, 4); g.stroke();
  g.textAlign = 'center'; g.fillStyle = col; g.font = '800 32px FilmBold'; g.textBaseline = 'alphabetic'; g.fillText('VERDICT', 0, -42);
  g.font = '118px FilmTitle'; g.fillText(verdict, 0, 72);
  g.restore();
}
function beatCards(g, sc, f) {
  const b = beatAt(sc, f); if (!b) return;
  if (b.stat) statCard(g, b.stat, f - b.a, b.b, f);
  // the stamp lands as the narrator reaches the verdict at the end of the line
  if (b.verdict) verdictStamp(g, b.verdict, f - (b.words?.length ? b.words[Math.max(0, b.words.length - 3)].a : b.a), b.b, f, b.stat ? 560 : 270);
}

// ───────────── subtitles ─────────────
/** Two-line burned-in subtitles that page through the spoken line, the current word in gold. */
function subtitle(g, sc, f) {
  const beat = beatAt(sc, f); if (!beat || !beat.text) return;
  const a = clamp((f - beat.a) / 6) * (1 - clamp((f - (beat.b - 4)) / 4)); if (a <= 0) return;
  const font = '800 54px FilmBold'; g.font = font;
  const toks = beat.text.split(' '), lines = []; let cur = [];
  toks.forEach((t, i) => { const line = [...cur.map(k => toks[k]), t].join(' '); if (g.measureText(line).width > 920 && cur.length) { lines.push(cur); cur = [i]; } else cur.push(i); });
  if (cur.length) lines.push(cur);
  const words = beat.words || [];
  let live = words.findIndex(w => f >= w.a && f < w.b);
  if (live < 0) live = words.length && f >= words[words.length - 1].b ? toks.length - 1 : (words.length && f < words[0].a ? 0 : -1);
  const at = Math.max(0, lines.findIndex(l => l.includes(Math.max(0, live))));
  const shown = lines.slice(at - (at % 2), at - (at % 2) + 2), lh = 76;
  g.save(); g.globalAlpha = a; g.textAlign = 'left'; g.textBaseline = 'middle';
  shown.forEach((l, r) => {
    const text = l.map(k => toks[k]).join(' '), tw = g.measureText(text).width, x0 = 540 - tw / 2, y = 1560 - (shown.length - r) * lh;
    g.fillStyle = 'rgba(22,15,9,.8)'; box(g, x0 - 22, y, tw + 44, lh - 8, 12); g.fill();
    let x = x0;
    for (const k of l) { g.fillStyle = k === live ? GOLD : CREAM; g.fillText(toks[k], x, y + (lh - 8) / 2 + 3); x += g.measureText(toks[k] + ' ').width; }
  });
  g.restore();
}
function chapter(g, sc, i, f) {
  const l = f - sc.a; if (!sc.label || l > 110) return;
  const p = clamp(l / 12) * (1 - clamp((l - 92) / 18)); const text = `${String(i + 1).padStart(2, '0')}  ·  ${sc.label}`;
  g.save(); g.globalAlpha = p; g.font = '800 34px FilmBold'; const w = g.measureText(text).width + 56;
  g.fillStyle = 'rgba(22,15,9,.72)'; box(g, 540 - w / 2, 1690, w, 62, 31); g.fill();
  g.fillStyle = PAPER; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, 540, 1723); g.restore();
}

// ───────────── question and answer cards ─────────────
function wrapLines(g, text, font, maxW) {
  g.font = font; const out = []; let cur = '';
  for (const w of text.split(' ')) { const t = cur ? cur + ' ' + w : w; if (g.measureText(t).width > maxW && cur) { out.push(cur); cur = w; } else cur = t; }
  if (cur) out.push(cur); return out;
}
function questionCard(g, t, f) {
  g.fillStyle = `rgba(30,20,10,${.62 * M.smooth(clamp(f / 10))})`; g.fillRect(0, 0, W, H);
  g.save(); g.textAlign = 'center'; g.textBaseline = 'middle';
  g.font = '800 36px FilmBold'; const sw = g.measureText(t.series).width + 64; g.globalAlpha = clamp(f / 8);
  g.fillStyle = GOLD; box(g, 540 - sw / 2, 330, sw, 66, 33); g.fill(); g.fillStyle = DARK; g.fillText(t.series, 540, 365);
  const font = '128px FilmTitle', lines = wrapLines(g, t.text.toUpperCase(), font, 940);
  lines.forEach((ln, i) => { const p = clamp((f - 4 - i * 5) / 12); g.globalAlpha = p; g.font = font; g.fillStyle = 'rgba(0,0,0,.35)';
    g.fillText(ln, 546, 560 + i * 140 + 6 + (1 - M.easeOut(p)) * 30); g.fillStyle = i === lines.length - 1 ? GOLD : CREAM; g.fillText(ln, 540, 560 + i * 140 + (1 - M.easeOut(p)) * 30); });
  g.globalAlpha = clamp((f - 24) / 14); g.font = '600 44px FilmSemi'; g.fillStyle = PAPER;
  wrapLines(g, t.logline, '600 44px FilmSemi', 880).forEach((ln, i) => g.fillText(ln, 540, 560 + lines.length * 140 + 30 + i * 60));
  g.restore();
}
function answerCard(g, m, f) {
  const l = f - m.a; g.fillStyle = `rgba(30,20,10,${.7 * M.smooth(clamp(l / 12))})`; g.fillRect(0, 0, W, H);
  g.save(); g.textAlign = 'center'; g.textBaseline = 'middle'; const s = M.back(clamp(l / 18));
  g.font = '80px FilmTitle'; const lw = g.measureText(m.label).width + 90;
  g.translate(540, 420); g.scale(s, s); g.fillStyle = PAPER; box(g, -lw / 2, -60, lw, 120, 8); g.fill(); g.fillStyle = RED; g.fillRect(-lw / 2, 46, lw, 14);
  g.fillStyle = DARK; g.fillText(m.label, 0, 2); g.restore();
  g.save(); g.globalAlpha = clamp((l - 12) / 14); g.textAlign = 'center'; g.textBaseline = 'alphabetic'; g.fillStyle = CREAM;
  wrapLines(g, m.text, '800 60px FilmBold', 900).forEach((ln, i) => { g.font = '800 60px FilmBold'; g.fillText(ln, 540, 600 + i * 84); });
  g.globalAlpha = clamp((l - (m.b - m.a - 70)) / 20); g.font = '800 42px FilmBold'; g.fillStyle = GOLD; g.fillText(m.cta, 540, 1560);
  g.restore();
}

/** Everything drawn over the graded picture in the explainer look. */
export function overlays(g, spec, seg, f) {
  if (seg.kind === 'title') questionCard(g, spec.title, f);
  else if (seg.kind === 'moral') answerCard(g, spec.moral, f);
  else { sceneCards(g, seg.sc, f); beatCards(g, seg.sc, f); chapter(g, seg.sc, seg.i, f); subtitle(g, seg.sc, f); }
  g.fillStyle = 'rgba(232,190,85,.85)'; g.fillRect(0, H - 8, W * f / spec.frames, 8);
}
