// Tech Pop Tales: a frame-pure 2D cartoon film renderer built on the cartoon kit's Pen/roman characters.
// Every frame is computed from spec.json + the frame number only, so renders are reproducible and seekable.
// Acting, captions and cards live in stage.js (shared with the 3D world engine in film3d/).
import * as T from './toon.js';
import { M } from './motion.js';
import { drawProp } from './props.js';
import * as S from './stage.js';
import * as X from './explainer.js';
import { W, H, GY, INK, clamp, lerp, rnd, mix, SLOT, segmentAt, beatAt, speakerX, actorStates, cardFor, headY, emote, weather, cover, overlays } from './stage.js';

const spec = await (await fetch('./spec.json')).json();
const EXPLAINER = spec.look === 'explainer'; // muted grade + information cards instead of the storybook overlays
await Promise.all(['800 40px FilmBold', '600 40px FilmSemi', '40px FilmTitle'].map(f => document.fonts.load(f)));
const cv = document.getElementById('c'), g = cv.getContext('2d');
S.init(spec, g, T);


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
  space(time, f, px) {
    const gr = g.createLinearGradient(0, 0, 0, GY); gr.addColorStop(0, '#04061a'); gr.addColorStop(1, '#2b1f5c'); g.fillStyle = gr; g.fillRect(-300, -100, W + 600, H + 200);
    const r = rnd(31); for (let i = 0; i < 120; i++) { const x = ((r() * 1500 - px * (.05 + (i % 3) * .04)) % 1200) - 60, y = r() * 1250, a = .35 + .65 * Math.abs(Math.sin(f * .04 + i)); g.fillStyle = `rgba(255,255,255,${a})`; g.fillRect(x, y, 2 + i % 4, 2 + i % 4); }
    const pl = (x, y, rr, c1, c2) => { const gl = g.createRadialGradient(x - rr * .3, y - rr * .3, rr * .1, x, y, rr); gl.addColorStop(0, c1); gl.addColorStop(1, c2); g.fillStyle = gl; g.beginPath(); g.arc(x, y, rr, 0, 7); g.fill(); };
    pl(780 - px * .08, 330, 150, '#ffb27a', '#a8452f'); g.strokeStyle = 'rgba(255,230,190,.7)'; g.lineWidth = 12; g.beginPath(); g.ellipse(780 - px * .08, 330, 240, 52, -.35, 0, 7); g.stroke();
    pl(200 - px * .04, 640, 70, '#9fe0ff', '#2a5c9a');
    ridge(px * .5, 1230, 70, '#3b3358', 8, 1.6); ground(GY - 30, '#4a4266', '#26213c', 'night', '#1c182e');
    for (let i = 0; i < 12; i++) { const x = ((i * 137 - px * .5) % 1300) - 60, y = GY + 40 + (i * 53) % 420; g.fillStyle = '#332d52'; g.beginPath(); g.ellipse(x, y, 46, 14, 0, 0, 7); g.fill(); }
  },
  castle(time, f, px) {
    sky(time, f); sunMoon(time, f, px); clouds(time, f, px, 3);
    ridge(px * .15, 1060, 120, tint('#8aa0b8', time), 3);
    const tw = (x, h, w) => { g.fillStyle = tint('#9a94ad', time); g.fillRect(x, 1230 - h, w, h); g.fillStyle = tint('#7b7592', time); for (let i = 0; i < 4; i++) g.fillRect(x - 8 + i * (w + 16) / 4, 1230 - h - 36, (w + 16) / 4 - 10, 40);
      g.fillStyle = tint('#c9482f', time); g.beginPath(); g.moveTo(x - 14, 1230 - h - 36); g.lineTo(x + w / 2, 1230 - h - 160); g.lineTo(x + w + 14, 1230 - h - 36); g.fill(); g.fillStyle = '#1b1830'; g.fillRect(x + w / 2 - 12, 1230 - h + 60, 24, 48); };
    tw(110 - px * .15, 520, 150); tw(430 - px * .15, 700, 190); tw(800 - px * .15, 460, 140);
    g.fillStyle = tint('#a8a2bb', time); g.fillRect(250 - px * .15, 900, 200, 330); g.fillStyle = '#1b1830'; g.beginPath(); g.moveTo(560 - px * .15, 1230); g.lineTo(560 - px * .15, 1100); g.arc(620 - px * .15, 1100, 60, Math.PI, 0); g.lineTo(680 - px * .15, 1230); g.fill();
    for (let i = 0; i < 3; i++) { const w = Math.sin(f * .08 + i) * 10; g.fillStyle = ['#e5493f', '#ffe259', '#3f7ac0'][i]; g.beginPath(); g.moveTo(180 + i * 360 - px * .15, 700); g.lineTo(240 + i * 360 - px * .15, 720 + w); g.lineTo(180 + i * 360 - px * .15, 750); g.fill(); }
    ground(GY - 30, '#6fae5a', '#3f7a3f', time, '#2f6a35');
    g.fillStyle = tint('#c9a56a', time); g.beginPath(); g.moveTo(440, H); g.lineTo(640, H); g.lineTo(590, GY + 10); g.lineTo(490, GY + 10); g.fill();
  },
  library(time, f, px) {
    g.fillStyle = '#6b4a30'; g.fillRect(-300, -100, W + 600, H + 200); g.fillStyle = '#5a3a24'; g.fillRect(-300, 0, W + 600, GY);
    const r = rnd(41); for (let row = 0; row < 4; row++) { const y = 120 + row * 280; g.fillStyle = '#3f2815'; g.fillRect(-300, y + 232, W + 600, 20);
      let x = -280 - (px * .1 % 60); while (x < W + 300) { const w = 24 + r() * 26, h = 150 + r() * 70; g.fillStyle = ['#c9482f', '#3f7ac0', '#e0b45a', '#4f9a5a', '#8a5aa8', '#e8e0cc'][Math.floor(r() * 6)]; g.fillRect(x, y + 232 - h, w, h); g.fillStyle = 'rgba(0,0,0,.2)'; g.fillRect(x + w - 5, y + 232 - h, 5, h); x += w + 2; } }
    const lg = g.createRadialGradient(540, 700, 40, 540, 700, 800); lg.addColorStop(0, 'rgba(255,214,130,.35)'); lg.addColorStop(1, 'rgba(255,214,130,0)'); g.fillStyle = lg; g.fillRect(-300, 0, W + 600, H);
    ground(GY - 30, '#8a5a34', '#4d2f1a', 'day', '#3a2412');
    g.fillStyle = '#a8322f'; g.fillRect(240, GY + 30, 600, 420); g.strokeStyle = '#e0b45a'; g.lineWidth = 8; g.strokeRect(264, GY + 54, 552, 372);
  },
  farm(time, f, px) {
    sky(time, f); sunMoon(time, f, px); clouds(time, f, px, 4);
    ridge(px * .15, 1040, 90, tint('#9ad17a', time), 5); ridge(px * .3, 1130, 70, tint('#7ab85a', time), 2);
    g.fillStyle = tint('#c9482f', time); g.fillRect(660 - px * .3, 880, 300, 260); g.beginPath(); g.moveTo(640 - px * .3, 890); g.lineTo(810 - px * .3, 760); g.lineTo(980 - px * .3, 890); g.fill();
    g.fillStyle = tint('#f4efe2', time); g.fillRect(760 - px * .3, 980, 100, 160); g.fillRect(660 - px * .3, 880, 300, 12); g.fillStyle = '#4b2a1f'; g.fillRect(768 - px * .3, 990, 84, 150);
    g.save(); g.translate(180 - px * .3, 980); g.rotate(f * .015); g.fillStyle = tint('#f4efe2', time); for (let i = 0; i < 4; i++) { g.rotate(Math.PI / 2); g.fillRect(-10, 0, 20, 140); } g.restore(); g.fillStyle = tint('#8a6a4a', time); g.fillRect(170 - px * .3, 980, 20, 260);
    ground(GY - 50, '#7ab85a', '#4f9142', time, '#3f7a35');
    g.strokeStyle = tint('#d9b86a', time); g.lineWidth = 8; for (let i = 0; i < 9; i++) { const y = GY + 60 + i * 56; g.beginPath(); g.moveTo(-300, y); for (let x = -300; x <= W + 300; x += 40) g.lineTo(x, y + Math.sin(x * .02 + i) * 6); g.stroke(); }
  },
  underwater(time, f, px) {
    const gr = g.createLinearGradient(0, 0, 0, H); gr.addColorStop(0, '#2fb4d8'); gr.addColorStop(.6, '#1a6fa8'); gr.addColorStop(1, '#0b3a6a'); g.fillStyle = gr; g.fillRect(-300, -100, W + 600, H + 200);
    g.fillStyle = 'rgba(255,255,255,.07)'; for (let i = 0; i < 5; i++) { g.beginPath(); g.moveTo(100 + i * 240 + Math.sin(f * .02 + i) * 30, 0); g.lineTo(180 + i * 240, 0); g.lineTo(60 + i * 240, GY); g.lineTo(-40 + i * 240, GY); g.fill(); }
    ridge(px * .2, 1120, 100, '#1b5f94', 6); ridge(px * .4, 1220, 80, '#16507f', 2);
    ground(GY - 20, '#e8cf94', '#b99a60', 'day', '#a88850');
    const r = rnd(51); for (let i = 0; i < 9; i++) { const x = r() * W * 1.3 - 120 - px * .4, h = 120 + r() * 160, sw = Math.sin(f * .05 + i) * 18; g.strokeStyle = ['#3fa860', '#4fc080'][i % 2]; g.lineWidth = 14; g.lineCap = 'round'; g.beginPath(); g.moveTo(x, 1260); g.quadraticCurveTo(x + sw, 1260 - h / 2, x + sw * 1.4, 1260 - h); g.stroke(); }
    for (let i = 0; i < 5; i++) { const x = 120 + i * 220 - px * .3, y = 1230 + (i % 2) * 40; g.fillStyle = ['#ff7aa8', '#ff9a4f', '#b58aff'][i % 3]; g.beginPath(); g.arc(x, y, 40, Math.PI, 0); g.fill(); }
  },
};
function backdrop(name, time, f, px) { (BG[name] || BG.meadow)(time, f, px); }

function grade(time) {
  const m = { night: '#8e98d6', sunset: '#ffd0b0', storm: '#aab4c6', dawn: '#fff0e4' }[time];
  if (m) { g.globalCompositeOperation = 'multiply'; g.fillStyle = m; g.fillRect(0, 0, W, H); g.globalCompositeOperation = 'source-over'; }
  const v = g.createRadialGradient(540, 900, 500, 540, 960, 1250); v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,.38)'); g.fillStyle = v; g.fillRect(0, 0, W, H);
}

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
  for (const a of actorStates(seg, f)) {
    const card = cardFor(a.id, a.opts), x = a.x, sc2 = a.scale;
    g.fillStyle = 'rgba(0,0,0,.22)'; g.beginPath(); g.ellipse(x, GY + 10, 170 * sc2, 26, 0, 0, 7); g.fill();
    g.save(); g.translate(x + a.shake, GY + a.hop + a.walkBob); g.scale(a.dir * sc2, sc2); g.drawImage(card, -300, -975); g.restore();
    if (a.emote) emote(a.emote.kind, x, GY + (headY(a.id) - 975) * sc2 - 190, a.emote.p, a.emote.t);
  }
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
  if (EXPLAINER) X.grade(g);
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
  if (EXPLAINER) X.overlays(g, spec, seg, f); else overlays(seg, f);
  return true;
};
window.renderFrame(0); window.ready = true;
