// Tech Pop Tales: a frame-pure 2D cartoon film renderer built on the cartoon kit's Pen/roman characters.
// Every frame is computed from spec.json + the frame number only, so renders are reproducible and seekable.
import * as T from './toon.js';
import { M, idle, blinkAt } from './motion.js';
import { drawCritter, critterHeadY } from './critters.js';
import { drawProp } from './props.js';

const spec = await (await fetch('./spec.json')).json();
await Promise.all(['800 40px FilmBold', '600 40px FilmSemi', '40px FilmTitle'].map(f => document.fonts.load(f)));
const W = 1080, H = 1920, GY = 1290, SCALE = 0.95;
const cv = document.getElementById('c'), g = cv.getContext('2d');
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const rnd = (seed) => { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); };
const hex = (h) => { h = h.replace('#', ''); return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16)); };
const mix = (a, b, t) => { const A = hex(a), B = hex(b); return '#' + A.map((v, i) => Math.round(lerp(v, B[i], t)).toString(16).padStart(2, '0')).join(''); };
const SLOT = { farleft: 150, left: 275, center: 540, right: 805, farright: 930 };
const INK = '#241726';

// ───────────── time of day ─────────────
const SKY = { day: ['#4fb0ff', '#d4f0ff'], dawn: ['#ff9bb0', '#ffe6b8'], sunset: ['#4d2f7c', '#ff7f5b', '#ffd28a'],
  night: ['#060a22', '#222a66'], storm: ['#2c3345', '#6c768a'] };
const TINT = { day: null, dawn: ['#ffb3a0', .1], sunset: ['#ff7a3a', .2], night: ['#0a1040', .55], storm: ['#556070', .35] };
const tint = (c, time) => { const t = TINT[time]; return t ? mix(c, t[0], t[1]) : c; };

function sky(time, f) {
  const c = SKY[time] || SKY.day, gr = g.createLinearGradient(0, 0, 0, GY);
  c.forEach((col, i) => gr.addColorStop(i / (c.length - 1), col));
  g.fillStyle = gr; g.fillRect(-300, -100, W + 600, H + 200);
}
function sunMoon(time, f, px) {
  if (time === 'storm') return;
  const night = time === 'night', low = time === 'sunset' || time === 'dawn';
  const x = (night ? 800 : low ? 700 : 790) - px * .05, y = night ? 380 : low ? 960 : 360, r = night ? 90 : 120;
  const glow = g.createRadialGradient(x, y, r * .4, x, y, r * 3);
  glow.addColorStop(0, night ? 'rgba(220,230,255,.35)' : 'rgba(255,240,170,.55)'); glow.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = glow; g.fillRect(x - r * 3, y - r * 3, r * 6, r * 6);
  g.fillStyle = night ? '#f4f1d8' : '#fff3a8'; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
  if (night) { g.fillStyle = '#d8d6bd'; for (const [dx, dy, rr] of [[-25, -10, 18], [20, 25, 14], [10, -35, 10]]) { g.beginPath(); g.arc(x + dx, y + dy, rr, 0, 7); g.fill(); }
    const r2 = rnd(5); for (let i = 0; i < 70; i++) { const sx = r2() * W, sy = r2() * 900, tw = .4 + .6 * Math.abs(Math.sin(f * .05 + i)); g.fillStyle = `rgba(255,255,255,${tw})`; g.fillRect(sx, sy, 3 + (i % 3), 3 + (i % 3)); } }
}
function clouds(time, f, px, count = 5) {
  if (time === 'night') return; const r = rnd(11), dark = time === 'storm';
  for (let i = 0; i < count; i++) {
    const bx = r() * 1500, y = 160 + r() * 520, s = .7 + r() * .9, x = ((bx + f * (.25 + s * .12) - px * .08) % (W + 500)) - 250;
    g.fillStyle = dark ? '#4b5468' : time === 'sunset' ? '#ffc7a8' : '#ffffff';
    for (const [dx, dy, rr] of [[0, 0, 60], [55, -22, 52], [110, 0, 58], [55, 15, 62]]) { g.beginPath(); g.arc(x + dx * s, y + dy * s, rr * s, 0, 7); g.fill(); }
  }
}
function ridge(px, base, amp, col, seed, freq = 1) {
  g.beginPath(); g.moveTo(-300, H + 50);
  for (let x = -300; x <= W + 300; x += 20) { const wx = x + px; g.lineTo(x, base - amp * (Math.sin(wx * .004 * freq + seed) * .6 + Math.sin(wx * .011 * freq + seed * 2.1) * .3 + Math.sin(wx * .023 * freq + seed * .7) * .1)); }
  g.lineTo(W + 300, H + 50); g.closePath(); g.fillStyle = col; g.fill();
}
function ground(y0, c1, c2, time, stripe) {
  const gr = g.createLinearGradient(0, y0, 0, H); gr.addColorStop(0, tint(c1, time)); gr.addColorStop(1, tint(c2, time));
  g.fillStyle = gr; g.fillRect(-300, y0, W + 600, H - y0 + 100);
  g.fillStyle = tint(stripe, time); g.globalAlpha = .35;
  for (let i = 0; i < 9; i++) g.fillRect(-300, y0 + 40 + i * (i + 3) * 8, W + 600, 6 + i);
  g.globalAlpha = 1;
}
function tree(x, y, s, time, col = '#2f8a46', trunk = '#6b4426') {
  g.fillStyle = tint(trunk, time); g.fillRect(x - 14 * s, y - 130 * s, 28 * s, 130 * s);
  g.fillStyle = tint(col, time);
  for (const [dx, dy, r] of [[0, -190, 90], [-60, -150, 70], [60, -150, 70], [0, -120, 80]]) { g.beginPath(); g.arc(x + dx * s, y + dy * s, r * s, 0, 7); g.fill(); }
}
function pine(x, y, s, col, time) {
  g.fillStyle = tint('#4b3320', time); g.fillRect(x - 10 * s, y - 40 * s, 20 * s, 40 * s);
  g.fillStyle = tint(col, time);
  for (let i = 0; i < 4; i++) { const w = (110 - i * 20) * s, top = y - (60 + i * 70) * s; g.beginPath(); g.moveTo(x - w, top + 80 * s); g.lineTo(x, top - 30 * s); g.lineTo(x + w, top + 80 * s); g.closePath(); g.fill(); }
}
function gear(x, y, r, teeth, rot, col) {
  g.save(); g.translate(x, y); g.rotate(rot); g.fillStyle = col; g.beginPath();
  for (let i = 0; i < teeth * 2; i++) { const a = i / (teeth * 2) * Math.PI * 2, rr = i % 2 ? r : r * 1.22; g.lineTo(Math.cos(a) * rr, Math.sin(a) * rr); }
  g.closePath(); g.fill(); g.globalCompositeOperation = 'destination-out'; g.beginPath(); g.arc(0, 0, r * .35, 0, 7); g.fill(); g.restore();
}
function windowGlow(x, y, w, h, on) { g.fillStyle = on ? '#ffe28a' : '#3b4a66'; g.fillRect(x, y, w, h); if (on) { g.fillStyle = 'rgba(255,226,138,.18)'; g.fillRect(x - 6, y - 6, w + 12, h + 12); } }

// ───────────── backgrounds ─────────────
const BG = {
  meadow(time, f, px) {
    sky(time, f); sunMoon(time, f, px); clouds(time, f, px);
    ridge(px * .15, 1010, 150, tint('#a8d98f', time), 1); ridge(px * .3, 1110, 130, tint('#79c06b', time), 2.4); ridge(px * .5, 1200, 80, tint('#55a557', time), 4);
    const r = rnd(3); for (let i = 0; i < 4; i++) tree(((r() * 1500 - px * .5) % 1400) + 40, 1210, .8 + r() * .4, time);
    ground(GY - 50, '#47a04e', '#2f7a3f', time, '#2a6b38');
    const r2 = rnd(9); for (let i = 0; i < 40; i++) { const x = r2() * W * 1.4 - 150, y = GY - 30 + r2() * 560, sw = Math.sin(f * .08 + i) * 3; g.strokeStyle = tint('#2a6b38', time); g.lineWidth = 5; g.beginPath(); g.moveTo(x, y); g.lineTo(x + sw, y - 26); g.stroke();
      if (i % 3 === 0) { g.fillStyle = ['#ff7aa8', '#ffe259', '#ffffff'][i % 3 + (i % 2)]; g.beginPath(); g.arc(x + sw, y - 30, 8, 0, 7); g.fill(); } }
  },
  forest(time, f, px) {
    sky(time === 'day' ? 'dawn' : time, f); clouds(time, f, px, 2);
    ridge(px * .15, 1000, 120, tint('#5fa06a', time), 7);
    const r = rnd(4); for (let i = 0; i < 10; i++) pine(((r() * 1700 - px * .25) % 1500) - 100, 1120, .9 + r() * .3, '#2f7a4a', time);
    for (let i = 0; i < 9; i++) pine(((r() * 1700 - px * .5) % 1500) - 100, 1250, 1.2 + r() * .4, '#1f5c3a', time);
    ground(GY - 30, '#2f6b3a', '#1b4529', time, '#173a22');
    if (time === 'day' || time === 'dawn') { g.fillStyle = 'rgba(255,245,180,.10)'; for (let i = 0; i < 4; i++) { g.beginPath(); g.moveTo(150 + i * 230, 0); g.lineTo(260 + i * 230, 0); g.lineTo(60 + i * 230 - 120, GY); g.lineTo(-60 + i * 230 - 120, GY); g.fill(); } }
    const r2 = rnd(8); for (let i = 0; i < 6; i++) { const x = r2() * W, y = GY + 80 + r2() * 420; g.fillStyle = '#f4efe2'; g.fillRect(x - 6, y, 12, 26); g.fillStyle = ['#e5493f', '#e89a3f'][i % 2]; g.beginPath(); g.ellipse(x, y, 26, 18, 0, Math.PI, 0); g.fill(); }
  },
  town(time, f, px) {
    sky(time, f); sunMoon(time, f, px); clouds(time, f, px, 3);
    const night = time === 'night', r = rnd(6);
    for (const [depth, base, hmin, hmax, col] of [[.2, 1160, 260, 520, '#8fa1c8'], [.45, 1260, 320, 640, '#a07f9e']]) {
      let x = -250 - (px * depth % 140);
      while (x < W + 250) { const w = 120 + r() * 120, h = hmin + r() * (hmax - hmin); g.fillStyle = tint(col, time); g.fillRect(x, base - h, w, h + 40);
        g.fillStyle = tint(mix(col, '#243049', .35), time); g.beginPath(); g.moveTo(x - 8, base - h); g.lineTo(x + w / 2, base - h - 70); g.lineTo(x + w + 8, base - h); g.fill();
        for (let wy = base - h + 40; wy < base - 40; wy += 70) for (let wx = x + 20; wx < x + w - 30; wx += 52) windowGlow(wx, wy, 28, 38, night ? r() > .35 : r() > .85);
        x += w + 10; }
    }
    ground(GY - 30, '#8d8a98', '#5f5c6e', time, '#4b4959');
    g.strokeStyle = tint('#4b4959', time); g.lineWidth = 4; for (let y = GY + 40; y < H; y += 70) { g.beginPath(); g.moveTo(-300, y); g.lineTo(W + 300, y); g.stroke(); }
    for (const x of [140, 960]) { g.fillStyle = '#2d2a38'; g.fillRect(x - 7, 760, 14, 540); g.fillStyle = night ? '#ffe28a' : '#7d7a8a'; g.beginPath(); g.arc(x, 740, 26, 0, 7); g.fill();
      if (night) { const gl = g.createRadialGradient(x, 740, 10, x, 740, 230); gl.addColorStop(0, 'rgba(255,226,138,.5)'); gl.addColorStop(1, 'rgba(255,226,138,0)'); g.fillStyle = gl; g.fillRect(x - 230, 510, 460, 460); } }
  },
  workshop(time, f, px) {
    const wall = g.createLinearGradient(0, 0, 0, GY); wall.addColorStop(0, tint('#c99a64', 'night' === time ? 'night' : 'day')); wall.addColorStop(1, '#a87848');
    g.fillStyle = wall; g.fillRect(-300, -100, W + 600, H + 200);
    g.strokeStyle = 'rgba(70,40,20,.25)'; g.lineWidth = 5; for (let x = -300; x < W + 300; x += 90) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, GY); g.stroke(); }
    g.fillStyle = '#5a3a1f'; g.fillRect(100 - px * .1, 250, 360, 340); const wg = g.createLinearGradient(0, 270, 0, 570); const sk = SKY[time === 'storm' ? 'storm' : time === 'night' ? 'night' : 'day']; sk.forEach((c, i) => wg.addColorStop(i / (sk.length - 1), c));
    g.fillStyle = wg; g.fillRect(118 - px * .1, 268, 324, 304); g.fillStyle = '#5a3a1f'; g.fillRect(272 - px * .1, 268, 16, 304); g.fillRect(118 - px * .1, 410, 324, 16);
    for (let i = 0; i < 3; i++) { g.fillStyle = '#4a2f18'; g.fillRect(560 - px * .15, 330 + i * 190, 520, 16);
      for (let j = 0; j < 4; j++) gear(610 + j * 120 - px * .15, 300 + i * 190, 24 + (j % 2) * 8, 8, f * .02 * (j % 2 ? -1 : 1), ['#c9ced6', '#e0b45a', '#9fb0c4'][(i + j) % 3]); }
    gear(870 - px * .2, 860, 110, 14, f * .01, '#7d8794'); gear(1010 - px * .2, 960, 62, 10, -f * .0185, '#e0b45a');
    g.strokeStyle = '#3a2a1c'; g.lineWidth = 6; g.beginPath(); g.moveTo(540, 0); g.lineTo(540, 170); g.stroke(); g.fillStyle = '#ffe28a'; g.beginPath(); g.arc(540, 200, 36, 0, 7); g.fill();
    const lg = g.createRadialGradient(540, 200, 10, 540, 200, 420); lg.addColorStop(0, 'rgba(255,226,138,.35)'); lg.addColorStop(1, 'rgba(255,226,138,0)'); g.fillStyle = lg; g.fillRect(100, 0, 880, 640);
    ground(GY - 30, '#7a5230', '#4d321c', 'day', '#3a2615');
  },
  desert(time, f, px) {
    sky(time, f); sunMoon(time === 'day' ? 'sunset' : time, f, px); clouds(time, f, px, 2);
    ridge(px * .15, 1040, 130, tint('#f0c27a', time), 1.2); ridge(px * .3, 1140, 120, tint('#e0a85b', time), 3.1); ridge(px * .5, 1220, 70, tint('#cf9244', time), 5);
    ground(GY - 40, '#e8b96b', '#c98f45', time, '#b77d36');
    const r = rnd(12); for (let i = 0; i < 3; i++) { const x = r() * W * 1.2 - 100 - px * .5, y = 1230 + r() * 40, s = .8 + r() * .5; g.fillStyle = tint('#3c8f4c', time);
      g.fillRect(x - 16 * s, y - 180 * s, 32 * s, 180 * s); g.fillRect(x - 62 * s, y - 130 * s, 18 * s, 70 * s); g.fillRect(x - 62 * s, y - 70 * s, 50 * s, 16 * s); g.fillRect(x + 44 * s, y - 150 * s, 18 * s, 80 * s); g.fillRect(x + 12 * s, y - 90 * s, 50 * s, 16 * s); }
  },
  shore(time, f, px) {
    sky(time, f); sunMoon(time, f, px); clouds(time, f, px, 3);
    const sea = g.createLinearGradient(0, 960, 0, 1250); sea.addColorStop(0, tint('#3fb4e8', time)); sea.addColorStop(1, tint('#1f7fc0', time)); g.fillStyle = sea; g.fillRect(-300, 960, W + 600, 330);
    g.fillStyle = tint('#ffffff', time); g.globalAlpha = .55; for (let i = 0; i < 10; i++) { const y = 990 + i * 28, off = Math.sin(f * .04 + i) * 40; g.fillRect(((i * 211 + off + f * .6) % (W + 300)) - 150, y, 140 + i * 10, 5); } g.globalAlpha = 1;
    g.fillStyle = tint('#f4efe2', time); g.fillRect(900 - px * .1, 760, 44, 220); g.fillStyle = tint('#d2463f', time); g.fillRect(900 - px * .1, 800, 44, 36); g.fillRect(900 - px * .1, 880, 44, 36); g.fillStyle = tint('#555a66', time); g.fillRect(890 - px * .1, 745, 64, 18);
    ground(GY - 60, '#f3dca6', '#d9b97a', time, '#c9a566');
    g.fillStyle = tint('#7a4a2a', time); g.beginPath(); g.moveTo(120 - px * .4, 1200); g.lineTo(380 - px * .4, 1200); g.lineTo(340 - px * .4, 1250); g.lineTo(160 - px * .4, 1250); g.fill(); g.fillRect(246 - px * .4, 1020, 8, 180); g.fillStyle = tint('#fff', time); g.beginPath(); g.moveTo(254 - px * .4, 1030); g.lineTo(350 - px * .4, 1170); g.lineTo(254 - px * .4, 1170); g.fill();
  },
  mountain(time, f, px) {
    sky(time, f); sunMoon(time, f, px); clouds(time, f, px, 3);
    const peak = (x, h, w, col) => { g.fillStyle = tint(col, time); g.beginPath(); g.moveTo(x - w, 1250); g.lineTo(x, 1250 - h); g.lineTo(x + w, 1250); g.fill(); g.fillStyle = tint('#ffffff', time); g.beginPath(); g.moveTo(x - w * .28, 1250 - h * .72); g.lineTo(x, 1250 - h); g.lineTo(x + w * .28, 1250 - h * .72); g.lineTo(x + w * .1, 1250 - h * .64); g.lineTo(x - w * .06, 1250 - h * .74); g.fill(); };
    peak(250 - px * .1, 640, 360, '#8e9bbd'); peak(760 - px * .1, 760, 420, '#7a88ae'); peak(1100 - px * .1, 520, 300, '#8e9bbd');
    ridge(px * .35, 1180, 90, tint('#5f7a63', time), 2); for (let i = 0; i < 6; i++) pine(60 + i * 200 - px * .35, 1230, .8, '#2f6a45', time);
    ground(GY - 40, '#8a8782', '#5c5a56', time, '#4a4845');
  },
};
function backdrop(name, time, f, px) { (BG[name] || BG.meadow)(time, f, px); }

// ───────────── weather & lighting ─────────────
function weather(kind, f) {
  const r = rnd(21);
  if (kind === 'rain') { g.strokeStyle = 'rgba(210,225,255,.55)'; g.lineWidth = 3; for (let i = 0; i < 110; i++) { const x = r() * (W + 200) - 100, y = ((r() * H + f * (28 + (i % 7) * 3)) % (H + 100)) - 50; g.beginPath(); g.moveTo(x, y); g.lineTo(x - 14, y + 44); g.stroke(); } }
  else if (kind === 'snow') { g.fillStyle = 'rgba(255,255,255,.9)'; for (let i = 0; i < 90; i++) { const x = r() * W + Math.sin(f * .03 + i) * 30, y = ((r() * H + f * (3 + (i % 5))) % (H + 40)) - 20; g.beginPath(); g.arc(x, y, 4 + (i % 4), 0, 7); g.fill(); } }
  else if (kind === 'fireflies') { for (let i = 0; i < 28; i++) { const x = r() * W + Math.sin(f * .02 + i) * 50, y = 600 + r() * 800 + Math.cos(f * .025 + i * 2) * 40, a = .35 + .65 * Math.abs(Math.sin(f * .06 + i)); const gl = g.createRadialGradient(x, y, 0, x, y, 28); gl.addColorStop(0, `rgba(255,240,140,${a})`); gl.addColorStop(1, 'rgba(255,240,140,0)'); g.fillStyle = gl; g.fillRect(x - 28, y - 28, 56, 56); } }
  else if (kind === 'leaves') { for (let i = 0; i < 18; i++) { const x = (r() * W + f * (1.5 + i % 3) + Math.sin(f * .05 + i) * 40) % (W + 100) - 50, y = ((r() * H + f * (4 + i % 4)) % (H + 60)) - 30; g.fillStyle = ['#e8913f', '#c9482f', '#e8c13f'][i % 3]; g.save(); g.translate(x, y); g.rotate(f * .04 + i); g.beginPath(); g.ellipse(0, 0, 14, 7, 0, 0, 7); g.fill(); g.restore(); } }
  else if (kind === 'sparkles') { for (let i = 0; i < 26; i++) { const x = r() * W, y = 300 + r() * 1200, a = Math.max(0, Math.sin(f * .07 + i * 1.7)); g.fillStyle = `rgba(255,240,170,${a})`; const s = 8 + (i % 4) * 4; g.beginPath(); g.moveTo(x, y - s); g.lineTo(x + s * .3, y - s * .3); g.lineTo(x + s, y); g.lineTo(x + s * .3, y + s * .3); g.lineTo(x, y + s); g.lineTo(x - s * .3, y + s * .3); g.lineTo(x - s, y); g.lineTo(x - s * .3, y - s * .3); g.fill(); } }
  else if (kind === 'lightning') { const ph = f % 150; if (ph < 6) { g.fillStyle = `rgba(255,255,255,${.55 * (1 - ph / 6)})`; g.fillRect(0, 0, W, H); } }
}
function grade(time) {
  const m = { night: '#8e98d6', sunset: '#ffd0b0', storm: '#aab4c6', dawn: '#fff0e4' }[time];
  if (m) { g.globalCompositeOperation = 'multiply'; g.fillStyle = m; g.fillRect(0, 0, W, H); g.globalCompositeOperation = 'source-over'; }
  const v = g.createRadialGradient(540, 900, 500, 540, 960, 1250); v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,.38)'); g.fillStyle = v; g.fillRect(0, 0, W, H);
}

// ───────────── characters ─────────────
const EXPR = { neutral: ['smile', 'grin'], happy: ['smile_closed', 'relief_open'], proud: ['smile', 'grin'], sad: ['nervous', 'pained'], worried: ['nervous', 'shock'],
  angry: ['stern', 'pained'], surprised: ['shock', 'shock'], laugh: ['laugh', 'laugh'], thinking: ['neutral', 'whistle'], excited: ['grin', 'laugh'], scared: ['shock', 'nervous'], relieved: ['relief', 'relief_open'] };
const POSES = { neutral: ['hang', 'hip'], happy: ['wave', 'up'], proud: ['hip', 'thumb'], sad: ['cheek', 'hang'], worried: ['cheek', 'hang'], angry: ['hip', 'point'],
  surprised: ['up', 'up'], laugh: ['belly', 'hip'], thinking: ['temple', 'point'], excited: ['up', 'wave'], scared: ['cross', 'shield'], relieved: ['hip', 'thumb'] };
const cast = Object.fromEntries(Object.entries(spec.cast).map(([id, c], i) => {
  const card = document.createElement('canvas'); card.width = 600; card.height = 1000;
  return [id, { ...c, card, ctx: card.getContext('2d'), key: '', seed: c.seed ?? (3 + i * 5), animal: !!c.species && c.species !== 'human' }];
}));
function render(id, o) {
  const c = cast[id]; const key = JSON.stringify(o);
  if (key !== c.key) {
    c.ctx.clearRect(0, 0, 600, 1000);
    if (c.animal) drawCritter(c.ctx, c, o); else T.romanFront(new T.Pen(c.ctx), c.outfit, { seed: c.seed, ...o });
    c.key = key;
  }
  return c.card;
}
const headY = (id) => cast[id].animal ? critterHeadY(cast[id].species) : T.headCenter(cast[id].seed);
const q = (x, n = 2) => Math.round(x * 10 ** n) / 10 ** n;
const MOVE = 36;

function segmentAt(f) {
  if (spec.title && f < spec.title.b) return { kind: 'title', sc: spec.scenes[0], a: 0, b: spec.title.b };
  if (spec.moral && f >= spec.moral.a) return { kind: 'moral', sc: spec.scenes[spec.scenes.length - 1], a: spec.moral.a, b: spec.frames };
  const found = spec.scenes.findIndex(s => f >= s.a && f < s.b);
  const i = found >= 0 ? found : (f < spec.scenes[0].a ? 0 : spec.scenes.length - 1);
  return { kind: 'scene', sc: spec.scenes[i], i, a: spec.scenes[i].a, b: spec.scenes[i].b };
}
function beatAt(sc, f) { return sc.beats.find(b => f >= b.a && f < b.b) || (f < sc.a ? sc.beats[0] : sc.beats[sc.beats.length - 1]); }
// Where a character stands at frame f: beats carry positions at their start ("at") and after their move ("to").
function placeOf(seg, sc, id, f) {
  if (seg.kind === 'title') { const s0 = sc.beats[0].to[id]; return { x: s0 === 'off' ? null : SLOT[s0], step: 0, dir: 0 }; }
  if (seg.kind === 'moral') { const s1 = sc.beats[sc.beats.length - 1].to[id]; return { x: s1 === 'off' ? null : SLOT[s1], step: 0, dir: 0 }; }
  const beat = beatAt(sc, f), from = beat.at[id], to = beat.to[id];
  let x, step = 0, dir = 0;
  if (from === to) x = from === 'off' ? null : SLOT[from];
  else {
    const fx = from === 'off' ? (SLOT[to] > 540 ? W + 280 : -280) : SLOT[from];
    const tx = to === 'off' ? (SLOT[from] > 540 ? W + 300 : -300) : SLOT[to];
    const p = clamp((f - beat.a) / MOVE); x = lerp(fx, tx, M.smooth(p));
    if (p < 1) { step = (((f - beat.a) * .045) % 1) + .001; dir = Math.sign(tx - fx); }
    if (p >= 1 && to === 'off') x = null;
  }
  const st = sc.stage.find(s => s.id === id);
  if (x !== null && st && st.exit === 'walk') { const p = clamp((f - (sc.b - 30)) / 30); if (p > 0) { const tx = x > 540 ? W + 300 : -300; dir = Math.sign(tx - x); x = lerp(x, tx, M.easeIn(p)); if (p < 1) step = ((f * .045) % 1) + .001; } }
  return { x, step, dir };
}
function speakerX(sc, beat) { if (!beat || beat.who === 'narrator') return null; const s = beat.to[beat.who]; return s && s !== 'off' ? SLOT[s] : null; }

function camera(seg, f) {
  const sc = seg.sc, base = { x: 540, z: 1 };
  if (seg.kind !== 'scene') return { x: 540, z: 1.0 + (f - seg.a) * .00012, sx: 0, sy: 0 };
  const tgt = (b) => { const x = speakerX(sc, b); return (x === null || b.shot === 'wide') ? { x: 540, z: 1.02 } : { x: 540 + (x - 540) * .5, z: b.shot === 'close' ? 1.22 : 1.1 }; };
  const b = beatAt(sc, f), idx = sc.beats.indexOf(b);
  const prev = idx > 0 ? tgt(sc.beats[idx - 1]) : base, cur = tgt(b), t = M.smooth(clamp((f - b.a) / 18));
  // camera shake: a startled "!" beat and every lightning strike
  let k = 0; const l = f - b.a;
  if (b.emote === '!' && l < 12) k = 14 * (1 - l / 12);
  if (sc.weather === 'lightning' && f % 150 < 10) k = Math.max(k, 18 * (1 - (f % 150) / 10));
  return { x: lerp(prev.x, cur.x, t), z: lerp(prev.z, cur.z, t) + (f - sc.a) * .00015, sx: Math.sin(f * 2.3) * k, sy: Math.cos(f * 1.9) * k };
}

function propsLayer(sc, f, layer) {
  for (const p of sc.props || []) {
    if ((p.layer || 'back') !== layer) continue;
    const x = typeof p.x === 'number' ? p.x : SLOT[p.x] ?? 540;
    drawProp(g, p.kind, x, layer === 'front' ? GY + 80 : GY + 4, (p.scale || 1) * (layer === 'front' ? 1.0 : .9), f, p.label || '');
  }
}

function drawCharacters(seg, f) {
  const sc = seg.sc, beat = beatAt(sc, f);
  const sx = seg.kind === 'scene' ? speakerX(sc, beat) : null;
  const people = sc.stage.map(s => ({ s, p: placeOf(seg, sc, s.id, f) })).filter(o => o.p.x !== null).sort((a, b) => a.p.x - b.p.x);
  for (const { s, p } of people) {
    const c = cast[s.id], x = p.x;
    const speaking = seg.kind === 'scene' && beat && beat.who === s.id;
    const mood = (speaking ? beat.emotion : (beat && beat.react && beat.react[s.id])) || (seg.kind === 'moral' ? 'happy' : 'neutral');
    const [closed, open] = EXPR[mood] || EXPR.neutral;
    let mouthOpen = false;
    if (speaking && beat.words) { const w = beat.words.find(w => f >= w.a && f < w.b); mouthOpen = !!w && Math.floor((f - w.a) / 3) % 2 === 0; }
    const life = idle(f, c.seed), blink = blinkAt(f, c.seed);
    // face the direction of travel, otherwise the speaker, otherwise the middle of the stage
    let dir = p.dir || (sx !== null && !speaking && Math.abs(sx - x) > 20 ? Math.sign(sx - x) : (x > 540 ? -1 : 1));
    if (!p.dir && speaking && people.length > 1) { const others = people.filter(o => o.s.id !== s.id); const near = others.reduce((m, o) => Math.abs(o.p.x - x) < Math.abs(m.p.x - x) ? o : m); dir = Math.sign(near.p.x - x) || dir; }
    const look = speaking ? .2 : (sx !== null ? .9 : 0);
    const poses = POSES[mood] || POSES.neutral;
    const long = speaking && (beat.b - beat.a) > 100 && f - beat.a > (beat.b - beat.a) / 2;
    const R = p.step ? 'hang' : speaking ? (beat.pose || poses[long ? 1 : 0]) : (mood === 'scared' ? 'cross' : mood === 'surprised' ? 'up' : 'hang');
    const L = speaking && (mood === 'proud' || mood === 'angry') ? 'hip' : speaking && mood === 'excited' && long ? 'up' : 'hang';
    const hop = speaking && ['excited', 'surprised', 'laugh', 'angry'].includes(mood) ? -22 * Math.abs(Math.sin(clamp((f - beat.a) / 14) * Math.PI)) : 0;
    const walkBob = p.step ? -Math.abs(Math.sin(p.step * Math.PI * 2)) * 10 : 0;
    const shake = mood === 'scared' && (speaking || (beat.react && beat.react[s.id])) ? Math.sin(f * 1.7) * 3 : 0;
    const card = render(s.id, { expr: speaking && mouthOpen ? open : closed, blink, L, R, bob: q(life.bob, 3), headTilt: q(life.headTilt, 1) + (mood === 'sad' ? 6 : 0) + (mood === 'thinking' ? -5 : 0),
      tilt: q(life.tilt, 1), step: q(p.step, 2), facing: .3, look, wv: q(f * .3, 1), f: c.animal ? f : 0 });
    const sc2 = SCALE * (speaking ? 1.03 : .97) * (s.scale || 1);
    g.fillStyle = 'rgba(0,0,0,.22)'; g.beginPath(); g.ellipse(x, GY + 10, 170 * sc2, 26, 0, 0, 7); g.fill();
    g.save(); g.translate(x + shake, GY + hop + walkBob); g.scale(dir * sc2, sc2); g.drawImage(card, -300, -975); g.restore();
    if (seg.kind === 'scene' && beat && beat.emote && (beat.emote_who || beat.who) === s.id) emote(beat.emote, x, GY + (headY(s.id) - 975) * sc2 - 190, clamp((f - beat.a) / 14), f - beat.a);
  }
}
function emote(kind, x, y, p, t) {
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
  else if (kind === 'sad') { g.fillStyle = '#9aa7bd'; for (const [dx, dy, r] of [[-30, 0, 34], [10, -14, 40], [50, 6, 30]]) { g.beginPath(); g.arc(dx, dy, r, 0, 7); g.fill(); } g.strokeStyle = '#7fd0ff'; g.lineWidth = 7; for (let i = 0; i < 3; i++) { const dy = (t * 4 + i * 20) % 60; g.beginPath(); g.moveTo(-30 + i * 30, 36 + dy); g.lineTo(-34 + i * 30, 52 + dy); g.stroke(); } }
  g.restore();
}

// ───────────── overlays ─────────────
function rrect(x, y, w, h, r) { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); }
function wrap(text, font, maxW) {
  g.font = font; const words = text.split(' '), lines = []; let cur = '';
  for (const w of words) { const t = cur ? cur + ' ' + w : w; if (g.measureText(t).width > maxW && cur) { lines.push(cur); cur = w; } else cur = t; } if (cur) lines.push(cur); return lines;
}
function outlined(text, x, y, fill, lw = 10) { g.lineJoin = 'round'; g.strokeStyle = INK; g.lineWidth = lw; g.strokeText(text, x, y); g.fillStyle = fill; g.fillText(text, x, y); }

function caption(seg, f) {
  if (seg.kind !== 'scene') return; const beat = beatAt(seg.sc, f); if (!beat || !beat.text) return;
  const who = beat.who === 'narrator' ? { name: 'NARRATOR', color: '#c9d4ea' } : spec.cast[beat.who];
  const t = clamp((f - beat.a) / 6), out = 1 - clamp((f - (beat.b - 4)) / 4); const a = Math.min(t, out); if (a <= 0) return;
  const font = '800 56px FilmBold', lines = wrap(beat.text, font, 880), lh = 74, h = lines.length * lh + 92, y0 = 1380 + (1 - M.easeOut(t)) * 30;
  g.save(); g.globalAlpha = a; g.fillStyle = 'rgba(14,16,34,.72)'; rrect(60, y0, 960, h, 38); g.fill();
  g.font = '800 34px FilmBold'; const nw = g.measureText(who.name.toUpperCase()).width + 44; g.fillStyle = who.color; rrect(90, y0 - 30, nw, 56, 28); g.fill(); g.fillStyle = INK; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(who.name.toUpperCase(), 112, y0 - 1);
  g.font = font; g.textBaseline = 'alphabetic'; g.textAlign = 'left';
  const words = beat.words || []; let wi = 0;
  lines.forEach((line, li) => { let x = 90; for (const word of line.split(' ')) { const w = words[wi++]; const live = w && f >= w.a && f < w.b, done = w && f >= w.b || !w && false;
      g.fillStyle = live ? '#ffe259' : done ? '#ffffff' : 'rgba(255,255,255,.62)'; g.fillText(word, x, y0 + 82 + li * lh + (live ? -3 : 0)); x += g.measureText(word + ' ').width; } });
  g.restore();
}
function actChip(seg, f) {
  if (seg.kind !== 'scene' || !seg.sc.label) return; const l = f - seg.sc.a; if (l > 100) return;
  const p = M.back(clamp(l / 14)) * (1 - clamp((l - 80) / 20)); g.save(); g.globalAlpha = clamp(p); g.font = '800 40px FilmBold';
  const w = g.measureText(seg.sc.label).width + 70, x = 540 - w / 2, y = 190 - (1 - clamp(p)) * 50; g.fillStyle = '#ffe259'; rrect(x, y, w, 76, 38); g.fill(); g.lineWidth = 6; g.strokeStyle = INK; g.stroke();
  g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(seg.sc.label, 540, y + 40); g.restore();
}
function titleCard(f) {
  const t = spec.title, p = clamp(f / 20); g.fillStyle = `rgba(8,10,28,${.55 * M.smooth(clamp(f / 10))})`; g.fillRect(0, 0, W, H);
  g.save(); g.textAlign = 'center'; g.textBaseline = 'alphabetic';
  g.font = '800 40px FilmBold'; const sw = g.measureText(t.series).width + 70; g.fillStyle = '#ffe259'; rrect(540 - sw / 2, 250, sw, 70, 35); g.fill(); g.fillStyle = INK; g.textBaseline = 'middle'; g.fillText(t.series, 540, 287); g.textBaseline = 'alphabetic';
  g.translate(540, 0); const s = M.back(p); g.scale(s, s); g.translate(-540, 0);
  const font = '150px FilmTitle', lines = wrap(t.text.toUpperCase(), font, 900); g.font = font; lines.forEach((l, i) => outlined(l, 540, 520 + i * 160, '#ffffff', 16));
  g.restore(); g.save(); g.globalAlpha = clamp((f - 22) / 14); g.textAlign = 'center'; g.font = '600 46px FilmSemi'; wrap(t.logline, '600 46px FilmSemi', 860).forEach((l, i) => { g.fillStyle = '#ffffff'; g.fillText(l, 540, 520 + lines.length * 160 + 20 + i * 62); }); g.restore();
}
function moralCard(f) {
  const m = spec.moral, l = f - m.a, p = clamp(l / 22); g.fillStyle = `rgba(8,10,28,${.62 * M.smooth(clamp(l / 12))})`; g.fillRect(0, 0, W, H);
  g.save(); g.textAlign = 'center'; const s = M.back(p); g.translate(540, 400); g.scale(s, s);
  g.fillStyle = '#ffe259'; rrect(-300, -62, 600, 124, 24); g.fill(); g.lineWidth = 8; g.strokeStyle = INK; g.stroke(); g.font = '90px FilmTitle'; g.textBaseline = 'middle'; g.fillStyle = INK; g.fillText(m.label, 0, 6); g.restore();
  g.save(); g.globalAlpha = clamp((l - 14) / 14); g.textAlign = 'center'; const lines = wrap(m.text, '800 64px FilmBold', 880); g.font = '800 64px FilmBold';
  lines.forEach((ln, i) => outlined(ln, 540, 560 + i * 90, '#ffffff', 12)); g.restore();
  g.save(); g.globalAlpha = clamp((l - (m.b - m.a - 60)) / 20); g.textAlign = 'center'; g.font = '800 44px FilmBold'; outlined(m.cta, 540, 1560, '#ffe259', 9); g.restore();
}
function cover(kind, p, picture) { // p: 0 = outgoing picture, 1 = fully open
  if (p >= 1) return; g.fillStyle = picture;
  if (kind === 'iris') { g.beginPath(); g.rect(0, 0, W, H); g.arc(540, 1000, Math.max(.1, M.easeOut(p) * 1250), 0, Math.PI * 2, true); g.fill('evenodd'); }
  else if (kind === 'wipe') g.fillRect(W * M.smooth(p), 0, W * (1 - M.smooth(p)) + 2, H);
  else if (kind === 'slide') g.fillRect(0, 0, W, H * (1 - M.smooth(p)));
  else { g.globalAlpha = 1 - p; g.fillRect(0, 0, W, H); g.globalAlpha = 1; }
}
// Only the incoming picture transitions. Keep the outgoing shot visible right
// through its final frame, then reveal the next scene without a black pause.
const outgoing = document.createElement('canvas'); outgoing.width = W; outgoing.height = H;
let outgoingBoundary = -1;
function drawWorld(seg, f) {
  const sc = seg.sc, cam = camera(seg, f), px = (cam.x - 540) * 1;
  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W, H); g.save();
  g.translate(540 + cam.sx, 1000 + cam.sy); g.scale(cam.z, cam.z); g.translate(-cam.x, -1000);
  backdrop(sc.bg, sc.time || 'day', f, px);
  propsLayer(sc, f, 'back');
  drawCharacters(seg, f);
  propsLayer(sc, f, 'front');
  g.restore();
  weather(sc.weather, f); grade(sc.time || 'day');
}

window.renderFrame = (f) => {
  const seg = segmentAt(f);
  const transitionFrames = seg.kind === 'scene' ? Math.min(10, seg.b - seg.a) : 0;
  const incoming = seg.kind === 'scene' && seg.i > 0 && f - seg.a < transitionFrames;
  if (incoming && outgoingBoundary !== seg.a) {
    drawWorld(segmentAt(seg.a - 1), seg.a - 1);
    outgoing.getContext('2d').drawImage(cv, 0, 0);
    outgoingBoundary = seg.a;
  }
  drawWorld(seg, f);
  if (incoming) cover(seg.sc.transition || 'fade', clamp((f - seg.a) / transitionFrames), g.createPattern(outgoing, 'no-repeat'));
  if (seg.kind === 'title') titleCard(f); if (seg.kind === 'moral') { moralCard(f); weather('sparkles', f); }
  caption(seg, f); actChip(seg, f);
  g.fillStyle = '#ffe259'; g.fillRect(0, 0, W * f / spec.frames, 10);
  return true;
};
window.renderFrame(0); window.ready = true;
