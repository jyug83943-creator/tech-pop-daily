// Shared Tech Pop Tales logic: who stands where, how they act, and the 2D overlays (captions, title, moral,
// emotes, weather, transitions). Used by the flat engine (film/main.js) and the 3D world engine (film3d/main.js).
// Everything is a pure function of spec.json + the frame number.
import { M, idle, blinkAt } from './motion.js';
import { drawCritter, critterHeadY } from './critters.js';

export let W = 1080, H = 1920, GY = 1290, SCALE = 0.95;
export let SLOT = { farleft: 150, left: 275, center: 540, right: 805, farright: 930 };
/** Change the stage size for a look with another frame (the 16:9 sketch look). Call before init(). */
export function setStage(o) { ({ W = W, H = H, GY = GY, SCALE = SCALE, SLOT = SLOT } = o); }
export const INK = '#241726';
export const MOVE = 36;
export const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const rnd = (seed) => { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); };
const hex = (h) => { h = h.replace('#', ''); return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16)); };
export const mix = (a, b, t) => { const A = hex(a), B = hex(b); return '#' + A.map((v, i) => Math.round(lerp(v, B[i], t)).toString(16).padStart(2, '0')).join(''); };
export const q = (x, n = 2) => Math.round(x * 10 ** n) / 10 ** n;

let spec, g, T, cast, K = 1;
/** Bind the film spec, the 2D overlay context and the toon library. Call once before anything else.
 *  cardScale > 1 draws the 600x1000 character design onto a sharper canvas (the 3D engine uses 2). */
export function init(s, ctx, toon, { cardScale = 1 } = {}) {
  spec = s; g = ctx; T = toon; K = cardScale;
  cast = Object.fromEntries(Object.entries(spec.cast).map(([id, c], i) => {
    const card = document.createElement('canvas'); card.width = 600 * K; card.height = 1000 * K;
    return [id, { ...c, card, ctx: card.getContext('2d'), key: '', seed: c.seed ?? (3 + i * 5), animal: !!c.species && c.species !== 'human' }];
  }));
  return cast;
}
/** The 600x1000 character card (soles at y=975) for pose `o`; redrawn only when the pose changes. */
export function cardFor(id, o) {
  const c = cast[id]; const key = JSON.stringify(o);
  if (key !== c.key) {
    c.ctx.setTransform(1, 0, 0, 1, 0, 0); c.ctx.clearRect(0, 0, 600 * K, 1000 * K); c.ctx.setTransform(K, 0, 0, K, 0, 0);
    if (c.animal) drawCritter(c.ctx, c, o); else T.romanFront(new T.Pen(c.ctx), c.outfit, { seed: c.seed, ...o });
    c.key = key;
  }
  return c.card;
}
export const headY = (id) => cast[id].animal ? critterHeadY(cast[id].species) : T.headCenter(cast[id].seed);

// ───────────── timeline ─────────────
export function segmentAt(f) {
  if (spec.title && f < spec.title.b) return { kind: 'title', sc: spec.scenes[0], a: 0, b: spec.title.b };
  if (spec.moral && f >= spec.moral.a) return { kind: 'moral', sc: spec.scenes[spec.scenes.length - 1], a: spec.moral.a, b: spec.frames };
  const found = spec.scenes.findIndex(s => f >= s.a && f < s.b);
  const i = found >= 0 ? found : (f < spec.scenes[0].a ? 0 : spec.scenes.length - 1);
  return { kind: 'scene', sc: spec.scenes[i], i, a: spec.scenes[i].a, b: spec.scenes[i].b };
}
export function beatAt(sc, f) { return sc.beats.find(b => f >= b.a && f < b.b) || (f < sc.a ? sc.beats[0] : sc.beats[sc.beats.length - 1]); }
// Where a character stands at frame f: beats carry positions at their start ("at") and after their move ("to").
export function placeOf(seg, sc, id, f) {
  if (seg.kind === 'title') { const s0 = sc.beats[0].to[id]; return { x: s0 === 'off' ? null : SLOT[s0], step: 0, dir: 0 }; }
  if (seg.kind === 'moral') { const s1 = sc.beats[sc.beats.length - 1].to[id]; return { x: s1 === 'off' ? null : SLOT[s1], step: 0, dir: 0 }; }
  const beat = beatAt(sc, f), from = beat.at[id], to = beat.to[id];
  let x, step = 0, dir = 0;
  if (from === to) x = from === 'off' ? null : SLOT[from];
  else {
    const fx = from === 'off' ? (SLOT[to] > W / 2 ? W + 280 : -280) : SLOT[from];
    const tx = to === 'off' ? (SLOT[from] > W / 2 ? W + 300 : -300) : SLOT[to];
    const p = clamp((f - beat.a) / MOVE); x = lerp(fx, tx, M.smooth(p));
    if (p < 1) { step = (((f - beat.a) * .045) % 1) + .001; dir = Math.sign(tx - fx); }
    if (p >= 1 && to === 'off') x = null;
  }
  const st = sc.stage.find(s => s.id === id);
  if (x !== null && st && st.exit === 'walk') { const p = clamp((f - (sc.b - 30)) / 30); if (p > 0) { const tx = x > W / 2 ? W + 300 : -300; dir = Math.sign(tx - x); x = lerp(x, tx, M.easeIn(p)); if (p < 1) step = ((f * .045) % 1) + .001; } }
  return { x, step, dir };
}
export function speakerX(sc, beat) { const who = voiceOf(beat); if (!who || who === 'narrator') return null; const s = beat.to[who]; return s && s !== 'off' ? SLOT[s] : null; }

/** Who acts a beat: the host character takes the narrator's lines when the spec names one (sketch look). */
export function voiceOf(beat) { return beat && beat.who === 'narrator' && spec.host ? spec.host : beat && beat.who; }

// ───────────── acting ─────────────
const EXPR = { neutral: ['smile', 'grin'], happy: ['smile_closed', 'relief_open'], proud: ['smile', 'grin'], sad: ['nervous', 'pained'], worried: ['nervous', 'shock'],
  angry: ['stern', 'pained'], surprised: ['shock', 'shock'], laugh: ['laugh', 'laugh'], thinking: ['neutral', 'whistle'], excited: ['grin', 'laugh'], scared: ['shock', 'nervous'], relieved: ['relief', 'relief_open'] };
const POSES = { neutral: ['hang', 'hip'], happy: ['wave', 'up'], proud: ['hip', 'thumb'], sad: ['cheek', 'hang'], worried: ['cheek', 'hang'], angry: ['hip', 'point'],
  surprised: ['up', 'up'], laugh: ['belly', 'hip'], thinking: ['temple', 'point'], excited: ['up', 'wave'], scared: ['cross', 'shield'], relieved: ['hip', 'thumb'] };

/** Every on-stage character at frame f, sorted left to right, in stage pixels (x, hop, walkBob, shake are px). */
export function actorStates(seg, f) {
  const sc = seg.sc, beat = beatAt(sc, f);
  const sx = seg.kind === 'scene' ? speakerX(sc, beat) : null;
  const people = sc.stage.map(s => ({ s, p: placeOf(seg, sc, s.id, f) })).filter(o => o.p.x !== null).sort((a, b) => a.p.x - b.p.x);
  return people.map(({ s, p }) => {
    const c = cast[s.id], x = p.x;
    const speaking = seg.kind === 'scene' && beat && voiceOf(beat) === s.id;
    const mood = (speaking ? beat.emotion : (beat && beat.react && beat.react[s.id])) || (seg.kind === 'moral' ? 'happy' : 'neutral');
    const [closed, open] = EXPR[mood] || EXPR.neutral;
    let mouthOpen = false;
    if (speaking && beat.words) { const w = beat.words.find(w => f >= w.a && f < w.b); mouthOpen = !!w && Math.floor((f - w.a) / 3) % 2 === 0; }
    const life = idle(f, c.seed), blink = blinkAt(f, c.seed);
    // face the direction of travel, otherwise the speaker, otherwise the middle of the stage
    let dir = p.dir || (sx !== null && !speaking && Math.abs(sx - x) > 20 ? Math.sign(sx - x) : (x > W / 2 ? -1 : 1));
    if (!p.dir && speaking && people.length > 1) { const others = people.filter(o => o.s.id !== s.id); const near = others.reduce((m, o) => Math.abs(o.p.x - x) < Math.abs(m.p.x - x) ? o : m); dir = Math.sign(near.p.x - x) || dir; }
    const look = speaking ? .2 : (sx !== null ? .9 : 0);
    const poses = POSES[mood] || POSES.neutral;
    const long = speaking && (beat.b - beat.a) > 100 && f - beat.a > (beat.b - beat.a) / 2;
    const R = p.step ? 'hang' : speaking ? (beat.pose || poses[long ? 1 : 0]) : (mood === 'scared' ? 'cross' : mood === 'surprised' ? 'up' : 'hang');
    const L = speaking && (mood === 'proud' || mood === 'angry') ? 'hip' : speaking && mood === 'excited' && long ? 'up' : 'hang';
    const hop = speaking && ['excited', 'surprised', 'laugh', 'angry'].includes(mood) ? -22 * Math.abs(Math.sin(clamp((f - beat.a) / 14) * Math.PI)) : 0;
    const walkBob = p.step ? -Math.abs(Math.sin(p.step * Math.PI * 2)) * 10 : 0;
    const shake = mood === 'scared' && (speaking || (beat.react && beat.react[s.id])) ? Math.sin(f * 1.7) * 3 : 0;
    const opts = { expr: speaking && mouthOpen ? open : closed, blink, L, R, bob: q(life.bob, 3), headTilt: q(life.headTilt, 1) + (mood === 'sad' ? 6 : 0) + (mood === 'thinking' ? -5 : 0),
      tilt: q(life.tilt, 1), step: q(p.step, 2), facing: .3, look, wv: q(f * .3, 1), f: c.animal ? f : 0 };
    const scale = SCALE * (speaking ? 1.03 : .97) * (s.scale || 1);
    const emoting = seg.kind === 'scene' && beat && beat.emote && (beat.emote_who || beat.who) === s.id;
    return { id: s.id, x, dir, opts, scale, hop, walkBob, shake, speaking, mood, step: p.step,
      emote: emoting ? { kind: beat.emote, p: clamp((f - beat.a) / 14), t: f - beat.a } : null };
  });
}

// ───────────── weather (screen-space) ─────────────
export function weather(kind, f) {
  const r = rnd(21);
  if (kind === 'rain') { g.strokeStyle = 'rgba(210,225,255,.55)'; g.lineWidth = 3; for (let i = 0; i < 110; i++) { const x = r() * (W + 200) - 100, y = ((r() * H + f * (28 + (i % 7) * 3)) % (H + 100)) - 50; g.beginPath(); g.moveTo(x, y); g.lineTo(x - 14, y + 44); g.stroke(); } }
  else if (kind === 'snow') { g.fillStyle = 'rgba(255,255,255,.9)'; for (let i = 0; i < 90; i++) { const x = r() * W + Math.sin(f * .03 + i) * 30, y = ((r() * H + f * (3 + (i % 5))) % (H + 40)) - 20; g.beginPath(); g.arc(x, y, 4 + (i % 4), 0, 7); g.fill(); } }
  else if (kind === 'fireflies') { for (let i = 0; i < 28; i++) { const x = r() * W + Math.sin(f * .02 + i) * 50, y = 600 + r() * 800 + Math.cos(f * .025 + i * 2) * 40, a = .35 + .65 * Math.abs(Math.sin(f * .06 + i)); const gl = g.createRadialGradient(x, y, 0, x, y, 28); gl.addColorStop(0, `rgba(255,240,140,${a})`); gl.addColorStop(1, 'rgba(255,240,140,0)'); g.fillStyle = gl; g.fillRect(x - 28, y - 28, 56, 56); } }
  else if (kind === 'leaves') { for (let i = 0; i < 18; i++) { const x = (r() * W + f * (1.5 + i % 3) + Math.sin(f * .05 + i) * 40) % (W + 100) - 50, y = ((r() * H + f * (4 + i % 4)) % (H + 60)) - 30; g.fillStyle = ['#e8913f', '#c9482f', '#e8c13f'][i % 3]; g.save(); g.translate(x, y); g.rotate(f * .04 + i); g.beginPath(); g.ellipse(0, 0, 14, 7, 0, 0, 7); g.fill(); g.restore(); } }
  else if (kind === 'bubbles') { for (let i = 0; i < 34; i++) { const x = r() * W + Math.sin(f * .04 + i) * 24, y = H - ((r() * H + f * (2 + i % 5)) % (H + 60)) + 30, rr = 8 + (i % 5) * 5; g.strokeStyle = 'rgba(255,255,255,.7)'; g.lineWidth = 3; g.beginPath(); g.arc(x, y, rr, 0, 7); g.stroke(); g.fillStyle = 'rgba(255,255,255,.18)'; g.fill(); } }
  else if (kind === 'petals') { for (let i = 0; i < 26; i++) { const x = (r() * W + f * (1 + i % 3) + Math.sin(f * .05 + i) * 40) % (W + 100) - 50, y = ((r() * H + f * (3 + i % 3)) % (H + 60)) - 30; g.fillStyle = ['#ffb3c6', '#ffd1e0', '#ff8fb0'][i % 3]; g.save(); g.translate(x, y); g.rotate(f * .05 + i); g.beginPath(); g.ellipse(0, 0, 12, 7, 0, 0, 7); g.fill(); g.restore(); } }
  else if (kind === 'shooting_stars') { for (let i = 0; i < 3; i++) { const ph = ((f + i * 70) % 210) / 210, x = 1100 - ph * 1300 - i * 120, y = 120 + i * 180 + ph * 360; const gl = g.createLinearGradient(x, y, x + 160, y - 90); gl.addColorStop(0, 'rgba(255,255,255,.95)'); gl.addColorStop(1, 'rgba(255,255,255,0)'); g.strokeStyle = gl; g.lineWidth = 6; g.lineCap = 'round'; g.beginPath(); g.moveTo(x, y); g.lineTo(x + 160, y - 90); g.stroke(); } }
  else if (kind === 'sparkles') { for (let i = 0; i < 26; i++) { const x = r() * W, y = 300 + r() * 1200, a = Math.max(0, Math.sin(f * .07 + i * 1.7)); g.fillStyle = `rgba(255,240,170,${a})`; const s = 8 + (i % 4) * 4; g.beginPath(); g.moveTo(x, y - s); g.lineTo(x + s * .3, y - s * .3); g.lineTo(x + s, y); g.lineTo(x + s * .3, y + s * .3); g.lineTo(x, y + s); g.lineTo(x - s * .3, y + s * .3); g.lineTo(x - s, y); g.lineTo(x - s * .3, y - s * .3); g.fill(); } }
  else if (kind === 'lightning') { const ph = f % 150; if (ph < 6) { g.fillStyle = `rgba(255,255,255,${.55 * (1 - ph / 6)})`; g.fillRect(0, 0, W, H); } }
}

// ───────────── overlays ─────────────
export function emote(kind, x, y, p, t) {
  const s = M.back(p) * 1, a = 1 - clamp((t - 70) / 20); if (a <= 0) return;
  g.save(); g.globalAlpha = a; g.translate(x + 70, y - Math.sin(t * .1) * 6); g.scale(s, s); g.lineJoin = 'round'; g.lineWidth = 9; g.strokeStyle = INK;
  const txt = (ch, col) => { g.font = '800 130px FilmBold'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.strokeText(ch, 0, 0); g.fillStyle = col; g.fillText(ch, 0, 0); };
  if (kind === '!') txt('!', '#ff4b3e'); else if (kind === '?') txt('?', '#ffe259'); else if (kind === 'zzz') txt('Zz', '#ffffff');
  else if (kind === 'heart') { g.beginPath(); g.moveTo(0, 50); g.bezierCurveTo(-90, -10, -50, -70, 0, -25); g.bezierCurveTo(50, -70, 90, -10, 0, 50); g.fillStyle = '#ff4f7b'; g.stroke(); g.fill(); }
  else if (kind === 'idea') { g.beginPath(); g.arc(0, -10, 48, 0, 7); g.fillStyle = '#ffe259'; g.stroke(); g.fill(); g.fillStyle = '#c9ced6'; g.fillRect(-20, 36, 40, 26); g.strokeRect(-20, 36, 40, 26);
    g.strokeStyle = '#ffe259'; g.lineWidth = 7; for (let i = 0; i < 7; i++) { const an = -Math.PI + i * Math.PI / 6 - .1; g.beginPath(); g.moveTo(Math.cos(an) * 66, -10 + Math.sin(an) * 66); g.lineTo(Math.cos(an) * 90, -10 + Math.sin(an) * 90); g.stroke(); } }
  else if (kind === 'sweat') { g.beginPath(); g.moveTo(0, -60); g.bezierCurveTo(50, 0, 40, 50, 0, 50); g.bezierCurveTo(-40, 50, -50, 0, 0, -60); g.fillStyle = '#7fd0ff'; g.stroke(); g.fill(); }
  else if (kind === 'anger') { g.strokeStyle = '#ff3b30'; g.lineWidth = 14; for (const [dx, dy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) { g.beginPath(); g.arc(dx * 34, dy * 34, 28, dx > 0 ? Math.PI * .5 + (dy > 0 ? 0 : -Math.PI * .5) : 0, 0, false); g.stroke(); } g.beginPath(); g.moveTo(-40, -40); g.lineTo(40, 40); g.moveTo(40, -40); g.lineTo(-40, 40); g.stroke(); }
  else if (kind === 'star') { g.beginPath(); for (let i = 0; i < 10; i++) { const r = i % 2 ? 26 : 62, an = -Math.PI / 2 + i * Math.PI / 5; g.lineTo(Math.cos(an) * r, Math.sin(an) * r); } g.closePath(); g.fillStyle = '#ffe259'; g.stroke(); g.fill(); }
  else if (kind === 'music') { g.fillStyle = '#ffffff'; for (const [dx, dy] of [[-30, 10], [30, -20]]) { g.beginPath(); g.ellipse(dx, dy + 40, 22, 16, -.4, 0, 7); g.fill(); g.stroke(); g.fillRect(dx + 14, dy - 50, 8, 90); g.strokeRect(dx + 14, dy - 50, 8, 90); } g.fillRect(-16, -70, 66, 14); g.strokeRect(-16, -70, 66, 14); }
  else if (kind === 'sparkle') { g.fillStyle = '#fff6b0'; for (const [dx, dy, s2] of [[0, 0, 1], [-60, 30, .55], [56, -34, .5]]) { g.beginPath(); for (let i = 0; i < 8; i++) { const rr = i % 2 ? 12 * s2 : 54 * s2, an = i * Math.PI / 4; g.lineTo(dx + Math.cos(an) * rr, dy + Math.sin(an) * rr); } g.closePath(); g.stroke(); g.fill(); } }
  else if (kind === 'sad') { g.fillStyle = '#9aa7bd'; for (const [dx, dy, r] of [[-30, 0, 34], [10, -14, 40], [50, 6, 30]]) { g.beginPath(); g.arc(dx, dy, r, 0, 7); g.fill(); } g.strokeStyle = '#7fd0ff'; g.lineWidth = 7; for (let i = 0; i < 3; i++) { const dy = (t * 4 + i * 20) % 60; g.beginPath(); g.moveTo(-30 + i * 30, 36 + dy); g.lineTo(-34 + i * 30, 52 + dy); g.stroke(); } }
  g.restore();
}
export function rrect(x, y, w, h, r) { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); }
export function wrap(text, font, maxW) {
  g.font = font; const words = text.split(' '), lines = []; let cur = '';
  for (const w of words) { const t = cur ? cur + ' ' + w : w; if (g.measureText(t).width > maxW && cur) { lines.push(cur); cur = w; } else cur = t; } if (cur) lines.push(cur); return lines;
}
export function outlined(text, x, y, fill, lw = 10) { g.lineJoin = 'round'; g.strokeStyle = INK; g.lineWidth = lw; g.strokeText(text, x, y); g.fillStyle = fill; g.fillText(text, x, y); }

export function caption(seg, f) {
  if (seg.kind !== 'scene') return; const beat = beatAt(seg.sc, f); if (!beat || !beat.text) return;
  const who = beat.who === 'narrator' ? { name: 'NARRATOR', color: '#c9d4ea' } : spec.cast[beat.who];
  const t = clamp((f - beat.a) / 6), out = 1 - clamp((f - (beat.b - 4)) / 4); const a = Math.min(t, out); if (a <= 0) return;
  const font = '800 62px FilmBold', lines = wrap(beat.text, font, 900), lh = 82, h = lines.length * lh + 100, y0 = Math.min(1380, 1700 - h) + (1 - M.easeOut(t)) * 30;
  g.save(); g.globalAlpha = a; g.fillStyle = 'rgba(10,12,28,.88)'; rrect(50, y0, 980, h, 40); g.fill(); g.lineWidth = 5; g.strokeStyle = who.color; g.stroke();
  g.font = '800 34px FilmBold'; const nw = g.measureText(who.name.toUpperCase()).width + 44; g.fillStyle = who.color; rrect(90, y0 - 30, nw, 56, 28); g.fill(); g.fillStyle = INK; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(who.name.toUpperCase(), 112, y0 - 1);
  g.font = font; g.textBaseline = 'alphabetic'; g.textAlign = 'left';
  const words = beat.words || []; let wi = 0;
  lines.forEach((line, li) => { let x = 90; for (const word of line.split(' ')) { const w = words[wi++]; const live = w && f >= w.a && f < w.b, done = w && f >= w.b || !w && false;
      g.fillStyle = live ? '#ffe259' : done ? '#ffffff' : 'rgba(255,255,255,.78)'; g.lineWidth = 8; g.lineJoin = 'round'; g.strokeStyle = 'rgba(10,12,28,.9)'; g.strokeText(word, x, y0 + 88 + li * lh + (live ? -3 : 0)); g.fillText(word, x, y0 + 88 + li * lh + (live ? -3 : 0)); x += g.measureText(word + ' ').width; } });
  g.restore();
}
export function actChip(seg, f) {
  if (seg.kind !== 'scene' || !seg.sc.label) return; const l = f - seg.sc.a; if (l > 100) return;
  const p = M.back(clamp(l / 14)) * (1 - clamp((l - 80) / 20)); g.save(); g.globalAlpha = clamp(p); g.font = '800 40px FilmBold';
  const w = g.measureText(seg.sc.label).width + 70, x = 540 - w / 2, y = 190 - (1 - clamp(p)) * 50; g.fillStyle = '#ffe259'; rrect(x, y, w, 76, 38); g.fill(); g.lineWidth = 6; g.strokeStyle = INK; g.stroke();
  g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(seg.sc.label, 540, y + 40); g.restore();
}
export function titleCard(f) {
  const t = spec.title, p = clamp(f / 20); g.fillStyle = `rgba(8,10,28,${.55 * M.smooth(clamp(f / 10))})`; g.fillRect(0, 0, W, H);
  g.save(); g.textAlign = 'center'; g.textBaseline = 'alphabetic';
  g.font = '800 40px FilmBold'; const sw = g.measureText(t.series).width + 70; g.fillStyle = '#ffe259'; rrect(540 - sw / 2, 250, sw, 70, 35); g.fill(); g.fillStyle = INK; g.textBaseline = 'middle'; g.fillText(t.series, 540, 287); g.textBaseline = 'alphabetic';
  g.translate(540, 0); const s = M.back(p); g.scale(s, s); g.translate(-540, 0);
  const font = '150px FilmTitle', lines = wrap(t.text.toUpperCase(), font, 900); g.font = font; lines.forEach((l, i) => outlined(l, 540, 520 + i * 160, '#ffffff', 16));
  g.restore(); g.save(); g.globalAlpha = clamp((f - 22) / 14); g.textAlign = 'center'; g.font = '600 46px FilmSemi'; wrap(t.logline, '600 46px FilmSemi', 860).forEach((l, i) => { g.fillStyle = '#ffffff'; g.fillText(l, 540, 520 + lines.length * 160 + 20 + i * 62); }); g.restore();
}
export function moralCard(f) {
  const m = spec.moral, l = f - m.a, p = clamp(l / 22); g.fillStyle = `rgba(8,10,28,${.62 * M.smooth(clamp(l / 12))})`; g.fillRect(0, 0, W, H);
  g.save(); g.textAlign = 'center'; const s = M.back(p); g.translate(540, 400); g.scale(s, s);
  const drama = spec.grade === 'drama'; g.font = '90px FilmTitle'; const bw = Math.max(600, g.measureText(m.label).width + 90);
  g.fillStyle = drama ? '#e8453c' : '#ffe259'; rrect(-bw / 2, -62, bw, 124, 24); g.fill(); g.lineWidth = 8; g.strokeStyle = INK; g.stroke(); g.textBaseline = 'middle'; g.fillStyle = drama ? '#ffffff' : INK; g.fillText(m.label, 0, 6); g.restore();
  g.save(); g.globalAlpha = clamp((l - 14) / 14); g.textAlign = 'center'; const lines = wrap(m.text, '800 64px FilmBold', 880); g.font = '800 64px FilmBold';
  lines.forEach((ln, i) => outlined(ln, 540, 560 + i * 90, '#ffffff', 12)); g.restore();
  g.save(); g.globalAlpha = clamp((l - (m.b - m.a - 60)) / 20); g.textAlign = 'center'; g.font = '800 44px FilmBold'; const cl = wrap(m.cta, '800 44px FilmBold', 920); cl.forEach((ln, i) => outlined(ln, 540, 1560 - (cl.length - 1 - i) * 60, '#ffe259', 9)); g.restore();
}
export function cover(kind, p, picture) { // p: 0 = outgoing picture, 1 = fully open
  if (p >= 1) return; g.fillStyle = picture;
  if (kind === 'iris') { g.beginPath(); g.rect(0, 0, W, H); g.arc(540, 1000, Math.max(.1, M.easeOut(p) * 1250), 0, Math.PI * 2, true); g.fill('evenodd'); }
  else if (kind === 'wipe') g.fillRect(W * M.smooth(p), 0, W * (1 - M.smooth(p)) + 2, H);
  else if (kind === 'slide') g.fillRect(0, 0, W, H * (1 - M.smooth(p)));
  else if (kind === 'curtain') { const w = W / 2 * (1 - M.smooth(p)); g.fillRect(0, 0, w + 1, H); g.fillRect(W - w - 1, 0, w + 1, H); }
  else if (kind === 'diamond') { const d = M.easeOut(p) * 2200; g.beginPath(); g.rect(0, 0, W, H); g.moveTo(540, 960 - d); g.lineTo(540 - d, 960); g.lineTo(540, 960 + d); g.lineTo(540 + d, 960); g.closePath(); g.fill('evenodd'); }
  else { g.globalAlpha = 1 - p; g.fillRect(0, 0, W, H); g.globalAlpha = 1; }
}
/** Serial drama grade over the picture: season tint, darker frame, vignette, film grain and letterbox bars. */
export const BAR = 110;
export function dramaPass(f) {
  g.save(); g.globalCompositeOperation = 'multiply'; g.globalAlpha = .35; g.fillStyle = spec.tint || '#3a5a9a'; g.fillRect(0, 0, W, H);
  g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1; g.fillStyle = 'rgba(0,0,0,.18)'; g.fillRect(0, 0, W, H);
  const v = g.createRadialGradient(540, 960, 500, 540, 960, 1250); v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,.55)');
  g.fillStyle = v; g.fillRect(0, 0, W, H);
  const r = rnd(f * 7919 + 1); g.globalAlpha = .06;
  for (let i = 0; i < 1400; i++) { g.fillStyle = i % 2 ? '#ffffff' : '#000000'; g.fillRect(r() * W, r() * H, 2, 2); }
  g.globalAlpha = 1; g.fillStyle = '#000000'; g.fillRect(0, 0, W, BAR); g.fillRect(0, H - BAR, W, BAR); g.restore();
}
/** Everything drawn over the picture: title / moral cards, captions, act chip and the progress bar. */
export function overlays(seg, f) {
  if (spec.grade === 'drama') dramaPass(f);
  if (seg.kind === 'title') titleCard(f); if (seg.kind === 'moral') { moralCard(f); if (spec.grade !== 'drama') weather('sparkles', f); }
  caption(seg, f); actChip(seg, f);
  g.fillStyle = '#ffe259'; g.fillRect(0, 0, W * f / spec.frames, 10);
}
