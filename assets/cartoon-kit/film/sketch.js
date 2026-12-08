// Sketch look: a 16:9 hand-drawn explainer. Paper, a host on the left who acts out the narration, one animated board
// per scene on the right (boards.js), and the information cards: title, chapter chip, SPECULATION-style tag, big
// number, verdict stamp, the answer and two-line captions. Every frame is a pure function of spec.json + the frame
// number. Characters and acting come from stage.js, resized for the wide frame.
import * as T from './toon.js';
import * as S from './stage.js';
import { drawBoard, fit, ink, FONT } from './boards.js';

S.setStage({ W: 1920, H: 1080, GY: 1010, SCALE: 0.8, SLOT: { farleft: 230, left: 400, center: 960, right: 1520, farright: 1690 } });
const spec = await (await fetch('./spec.json')).json();
await Promise.all(['800 40px FilmBold', '600 40px FilmSemi', '40px FilmTitle', '800 40px FilmHindi', '600 40px FilmHand'].map(f => document.fonts.load(f)));
const cv = document.getElementById('c'), g = cv.getContext('2d');
S.init(spec, g, T);
const { W, H, GY, clamp } = S;
const PAPER = '#f4ecd8', INK = '#2b2a33', RED = '#c8452f', GOLD = '#f2c14e', CREAM = '#fff8ea';
const BOARD = { x: 600, y: 130, w: 1260, h: 720 }, CAP_Y = 885;
const VERDICT = { 'TRUE': '#3f7d4a', 'MOSTLY TRUE': '#5f8a3f', 'HALF TRUE': '#c98a1e', 'MOSTLY FALSE': '#b5522a', 'FALSE': '#a8322a' };
const ease = (t) => 1 - (1 - t) ** 3, back = (t) => { const c = 1.7; return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2; };
const box = (x, y, w, h, r) => { g.beginPath(); g.roundRect(x, y, w, h, r); };

function paper() {
  g.fillStyle = PAPER; g.fillRect(0, 0, W, H);
  const r = S.rnd(7); g.fillStyle = 'rgba(120,96,60,.06)';
  for (let i = 0; i < 1400; i++) g.fillRect(r() * W, r() * H, 2, 2);
  g.strokeStyle = 'rgba(90,120,160,.10)'; g.lineWidth = 2;
  for (let y = 64; y < H; y += 54) { g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); }
  g.strokeStyle = 'rgba(200,69,47,.18)'; g.beginPath(); g.moveTo(96, 0); g.lineTo(96, H); g.stroke();
  const v = g.createRadialGradient(W / 2, H / 2, 600, W / 2, H / 2, 1200); v.addColorStop(0, 'rgba(60,40,20,0)'); v.addColorStop(1, 'rgba(60,40,20,.22)');
  g.fillStyle = v; g.fillRect(0, 0, W, H);
}

function characters(seg, f) {
  for (const a of S.actorStates(seg, f)) {
    const card = S.cardFor(a.id, a.opts);
    g.fillStyle = 'rgba(60,40,20,.16)'; g.beginPath(); g.ellipse(a.x, GY + 8, 150 * a.scale, 20, 0, 0, 7); g.fill();
    g.save(); g.translate(a.x + a.shake, GY + a.hop + a.walkBob); g.scale(a.dir * a.scale, a.scale); g.drawImage(card, -300, -975); g.restore();
    if (a.emote) S.emote(a.emote.kind, a.x, GY + (S.headY(a.id) - 975) * a.scale - 150, a.emote.p, a.emote.t);
  }
}

// ───────────── chips and cards ─────────────
function chip(text, x, y, p, { right = false, center = false, fill = INK, color = CREAM, stripes = false } = {}) {
  if (p <= 0) return; g.save(); g.globalAlpha = clamp(p); g.font = FONT(800, 30);
  const w = g.measureText(text).width + (stripes ? 100 : 44), h = 56, x0 = right ? x - w : center ? x - w / 2 : x;
  g.fillStyle = fill; box(x0, y, w, h, 8); g.fill();
  if (stripes) { g.save(); box(x0 + 8, y + 8, 48, h - 16, 4); g.clip(); g.fillStyle = GOLD; g.fillRect(x0 + 8, y + 8, 48, h - 16);
    g.strokeStyle = INK; g.lineWidth = 8; for (let i = -2; i < 5; i++) { g.beginPath(); g.moveTo(x0 + 8 + i * 16, y + h); g.lineTo(x0 + 8 + i * 16 + 36, y); g.stroke(); } g.restore(); }
  g.fillStyle = color; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(text, x0 + (stripes ? 72 : 22), y + h / 2 + 2); g.restore();
}
function counted(value, p) {
  const m = /^([^\d]*)([\d][\d,]*(?:\.\d+)?)(.*)$/.exec(value);
  if (!m || /^(1[0-9]{3}|20[0-9]{2})$/.test(m[2])) return value; // years stay still
  const n = parseFloat(m[2].replace(/,/g, '')), dec = (m[2].split('.')[1] || '').length;
  let s = (n * ease(p)).toFixed(dec);
  if (m[2].includes(',')) s = Number(s).toLocaleString('en-IN', { minimumFractionDigits: dec, maximumFractionDigits: dec });
  return m[1] + s + m[3];
}
function statCard(stat, l, a) {
  const p = clamp(l / 12); if (a <= 0) return;
  const cx = BOARD.x + BOARD.w / 2, cy = BOARD.y + BOARD.h / 2 - 20, w = 760, h = stat.label ? 360 : 290;
  g.save(); g.globalAlpha = a * clamp(p * 1.5); g.translate(cx, cy + (1 - ease(p)) * 40); g.rotate(-.025);
  g.fillStyle = 'rgba(0,0,0,.14)'; g.fillRect(-w / 2 + 12, -h / 2 + 14, w, h);
  g.fillStyle = '#fff3b0'; g.fillRect(-w / 2, -h / 2, w, h); g.fillStyle = 'rgba(200,69,47,.85)'; g.fillRect(-w / 2, -h / 2, w, 16);
  const { size } = fit(g, stat.value, 400, 170, w - 80, 1, 60, 'FilmTitle');
  g.font = FONT(400, size, 'FilmTitle'); g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.fillText(counted(stat.value, clamp(l / 26)), 0, stat.label ? -30 : 0, w - 60);
  if (stat.label) { const fl = fit(g, stat.label, 800, 40, w - 80, 1, 24); g.font = FONT(800, fl.size); g.fillStyle = '#5a4634'; g.fillText(stat.label, 0, 110, w - 60); }
  g.restore();
}
function verdictStamp(verdict, l, a, y) {
  if (a <= 0 || l < 0) return;
  const col = VERDICT[verdict] || RED, slam = clamp(l / 9), s = 1 + (1 - ease(slam)) * .7;
  g.font = FONT(400, 120, 'FilmTitle'); const w = g.measureText(verdict).width + 110, h = 230;
  g.save(); g.globalAlpha = a * clamp(slam * 2); g.translate(BOARD.x + BOARD.w / 2, y); g.rotate(-.08); g.scale(s, s);
  g.fillStyle = 'rgba(244,236,216,.94)'; box(-w / 2, -h / 2, w, h, 12); g.fill();
  g.strokeStyle = col; g.lineWidth = 10; box(-w / 2 + 8, -h / 2 + 8, w - 16, h - 16, 8); g.stroke();
  g.textAlign = 'center'; g.fillStyle = col; g.font = FONT(800, 32); g.textBaseline = 'alphabetic'; g.fillText('VERDICT', 0, -46);
  g.font = FONT(400, 120, 'FilmTitle'); g.fillText(verdict, 0, 74); g.restore();
}

// ───────────── captions ─────────────
/** Two-line captions under the board that page through the spoken line, the current word highlighted. */
function caption(sc, f) {
  const beat = S.beatAt(sc, f); if (!beat || !beat.text) return;
  const a = clamp((f - beat.a) / 6) * (1 - clamp((f - (beat.b - 4)) / 4)); if (a <= 0) return;
  g.font = FONT(800, 44); const maxW = BOARD.w - 60, toks = beat.text.split(' '), lines = []; let cur = [];
  toks.forEach((t, i) => { const line = [...cur.map(k => toks[k]), t].join(' '); if (g.measureText(line).width > maxW && cur.length) { lines.push(cur); cur = [i]; } else cur.push(i); });
  if (cur.length) lines.push(cur);
  const words = beat.words || [];
  let live = words.findIndex(w => f >= w.a && f < w.b);
  if (live < 0) live = words.length && f >= words[words.length - 1].b ? toks.length - 1 : (words.length && f < words[0].a ? 0 : -1);
  const at = Math.max(0, lines.findIndex(l => l.includes(Math.max(0, live))));
  const shown = lines.slice(at - (at % 2), at - (at % 2) + 2), lh = 72, cx = BOARD.x + BOARD.w / 2;
  g.save(); g.globalAlpha = a; g.textAlign = 'left'; g.textBaseline = 'middle';
  shown.forEach((l, r) => {
    const text = l.map(k => toks[k]).join(' '), tw = Math.min(maxW, g.measureText(text).width), x0 = cx - tw / 2, y = CAP_Y + r * lh;
    g.fillStyle = 'rgba(43,42,51,.88)'; box(x0 - 22, y, tw + 44, lh - 8, 12); g.fill();
    let x = x0;
    for (const k of l) { g.fillStyle = k === live ? GOLD : CREAM; g.fillText(toks[k], x, y + (lh - 8) / 2 + 2); x += g.measureText(toks[k] + ' ').width; }
  });
  g.restore();
}

// ───────────── title and answer ─────────────
function titleCard(f) {
  const t = spec.title, p = clamp(f / 16), cx = BOARD.x + BOARD.w / 2;
  chip(t.series, cx, 170, clamp(f / 8), { fill: RED, center: true });
  const { lines, size } = fit(g, t.text.toUpperCase(), 400, 120, BOARD.w - 80, 3, 60, 'FilmTitle');
  g.save(); g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = FONT(400, size, 'FilmTitle');
  lines.forEach((ln, i) => { const q = clamp((f - 4 - i * 5) / 12), y = 340 + i * size * 1.1 + (1 - ease(q)) * 30;
    g.globalAlpha = q; g.fillStyle = 'rgba(0,0,0,.12)'; g.fillText(ln, cx + 5, y + 5); g.fillStyle = i === lines.length - 1 ? RED : INK; g.fillText(ln, cx, y); });
  g.restore();
  const ly = 340 + lines.length * size * 1.1 + 30;
  ink(g, [[cx - 300, ly - 20], [cx + 300, ly - 24]], 9, clamp((f - 18) / 12), 6, RED);
  g.save(); g.globalAlpha = clamp((f - 22) / 14); const lg = fit(g, t.logline, 600, 46, BOARD.w - 160, 2, 28, 'FilmSemi');
  g.font = FONT(600, lg.size, 'FilmSemi'); g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'middle';
  lg.lines.forEach((ln, i) => g.fillText(ln, cx, ly + 40 + i * lg.size * 1.3)); g.restore();
}
function answerCard(f) {
  const m = spec.moral, l = f - m.a, cx = BOARD.x + BOARD.w / 2, s = back(clamp(l / 18));
  g.save(); g.translate(cx, 230); g.scale(s, s); g.font = FONT(400, 80, 'FilmTitle'); const lw = g.measureText(m.label).width + 90;
  g.fillStyle = INK; box(-lw / 2, -60, lw, 120, 10); g.fill(); g.fillStyle = GOLD; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(m.label, 0, 4); g.restore();
  g.save(); g.globalAlpha = clamp((l - 12) / 14); const tx = fit(g, m.text, 800, 54, BOARD.w - 120, 5, 30);
  g.font = FONT(800, tx.size); g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'middle';
  tx.lines.forEach((ln, i) => g.fillText(ln, cx, 400 + i * tx.size * 1.35)); g.restore();
  g.save(); g.globalAlpha = clamp((l - (m.b - m.a - 90)) / 20); const ct = fit(g, m.cta, 800, 40, BOARD.w - 120, 2, 24);
  g.font = FONT(800, ct.size); g.fillStyle = RED; g.textAlign = 'center'; g.textBaseline = 'middle';
  ct.lines.forEach((ln, i) => g.fillText(ln, cx, 880 + i * ct.size * 1.3)); g.restore();
}

// ───────────── scenes ─────────────
function sceneLayer(seg, f) {
  const sc = seg.sc, beat = S.beatAt(sc, f), l = f - sc.a;
  const busyIn = beat && (beat.stat || beat.verdict) ? clamp((f - beat.a) / 8) * (1 - clamp((f - (beat.b - 8)) / 8)) : 0;
  // the previous board fades out as the new scene starts
  if (seg.i > 0 && l < 12) { const prev = spec.scenes[seg.i - 1]; g.save(); g.globalAlpha = 1 - l / 12; drawBoard(g, prev.board, prev.b - 1, BOARD); g.restore(); }
  g.save(); g.globalAlpha = 1 - busyIn * .82; drawBoard(g, sc.board, f, BOARD); g.restore();
  if (sc.label) chip(`${String(seg.i + 1).padStart(2, '0')}  ·  ${sc.label}`, BOARD.x, 40, clamp(l / 10));
  if (sc.tag) chip(sc.tag, BOARD.x + BOARD.w, 40, clamp((l - 4) / 10), { right: true, stripes: true });
  if (beat && beat.stat) statCard(beat.stat, f - beat.a, 1 - clamp((f - (beat.b - 8)) / 8));
  if (beat && beat.verdict) {
    const w = beat.words || [], hit = w.length ? w[Math.max(0, w.length - 3)].a : beat.a;
    verdictStamp(beat.verdict, f - hit, 1 - clamp((f - (beat.b - 8)) / 8), beat.stat ? BOARD.y + BOARD.h - 140 : BOARD.y + BOARD.h / 2);
  }
  caption(sc, f);
}

window.renderFrame = (f) => {
  const seg = S.segmentAt(f);
  g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; paper(); characters(seg, f);
  if (seg.kind === 'title') titleCard(f); else if (seg.kind === 'moral') answerCard(f); else sceneLayer(seg, f);
  g.fillStyle = RED; g.fillRect(0, H - 6, W * f / spec.frames, 6);
  return true;
};
window.renderFrame(0); window.ready = true;
