'use strict';
// Tech Pop Cinema: one continuous camera move over one drawn world.
// Every frame is a pure function of time: renderFrame(f) draws frame f of spec.json.
// The page only draws; timing, words and cue times come from src/cinema.py.

const TAU = Math.PI * 2, DEG = Math.PI / 180;
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = t => { t = clamp(t, 0, 1); return t * t * t * (t * (t * 6 - 15) + 10); };
const easeOut = t => 1 - Math.pow(1 - clamp(t, 0, 1), 3);
const easeIn = t => Math.pow(clamp(t, 0, 1), 2);
const backOut = t => { t = clamp(t, 0, 1); const c = 1.7; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };
function rng(seed) { return () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

const C = {
  desk: '#17110d', paper: '#efe5cf', paperEdge: '#d9ccb0', ink: '#24201c', grey: 'rgba(60,52,44,0.22)',
  red: '#cf3a2c', amber: '#ffcf6a', hl: 'rgba(255,210,70,0.62)', blue: '#1c3a5a', line: 'rgba(214,232,250,0.75)',
};

let S, W, H, BASE, cv, ctx, sc, sctx, glowA, glowB, grain = [], vignette, imgs = {}, pre = {};
let CAM = null, ITEMS = [], HEROES = [], ANN = [], SHAKES = [];

// ───────────────────────── loading ─────────────────────────
async function boot() {
  S = await (await fetch('spec.json')).json();
  W = S.W; H = S.H; BASE = Math.min(W, H) / 1080; window.__t0 = S.t0 || 0;
  cv = document.getElementById('c'); cv.width = W; cv.height = H;
  ctx = cv.getContext('2d', { alpha: false });
  sc = mk(W, H); sctx = sc.getContext('2d', { alpha: false });
  const fonts = [['Anton', 'Anton-Regular.ttf'], ['Playfair', 'PlayfairDisplay[wght].ttf'], ['PlayfairI', 'PlayfairDisplay-Italic[wght].ttf'],
    ['Caveat', 'Caveat[wght].ttf'], ['Poppins', 'Poppins-SemiBold.ttf'], ['PoppinsB', 'Poppins-ExtraBold.ttf']];
  for (const [fam, file] of fonts) {
    const f = new FontFace(fam, `url("fonts/${encodeURIComponent(file)}")`, { weight: '100 900' });
    await f.load(); document.fonts.add(f);
  }
  for (const [id, it] of Object.entries(S.items)) {
    if (it.kind === 'photo') {
      const im = new Image(); im.src = 'media/' + it.src; await im.decode(); imgs[id] = im;
    }
  }
  buildItems(); buildPost(); planCamera(); planHeroes(); planAnnotations();
  window.ready = true;
}
function mk(w, h) { const c = document.createElement('canvas'); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h)); return c; }

// ───────────────────────── items ─────────────────────────
function buildItems() {
  ITEMS = [];
  let z = 0;
  for (const [id, it] of Object.entries(S.items)) {
    const o = Object.assign({ id, z: z++, rot: 0 }, it);
    o.r = (o.rot || 0) * DEG;
    if (o.kind === 'photo') {
      const im = imgs[id], bw = o.w * 0.045, cap = o.caption ? o.w * 0.15 : bw;
      const iw = o.w - 2 * bw, ih = iw * im.height / im.width;
      o.h = ih + bw + cap; o.img = { x: -o.w / 2 + bw, y: -o.h / 2 + bw, w: iw, h: ih };
      o.srcPPU = im.width / iw;
    } else {
      o.img = { x: -o.w / 2, y: -o.h / 2, w: o.w, h: o.h };
      o.srcPPU = 0;
    }
    o.land = (o.land === undefined || o.land === null) ? -1e9 : o.land;
    pre[id] = prerender(o);
    o.shadow = shadowFor(o);
    ITEMS.push(o);
  }
  ITEMS.sort((a, b) => a.z - b.z);
}
const byId = id => ITEMS.find(o => o.id === id);

function prerender(o) {
  const ppu = o.kind === 'photo' ? Math.min(o.srcPPU, 3400 / o.w) : Math.min(1.6, 3600 / Math.max(o.w, o.h));
  const c = mk(o.w * ppu, o.h * ppu), g = c.getContext('2d');
  g.scale(ppu, ppu); g.translate(o.w / 2, o.h / 2);
  const R = rng(hash(o.id));
  if (o.kind === 'photo') {
    paperFill(g, -o.w / 2, -o.h / 2, o.w, o.h, '#f3eee3', R, 0.04);
    g.drawImage(imgs[o.id], o.img.x, o.img.y, o.img.w, o.img.h);
    // archival warmth + faint sheen
    g.globalCompositeOperation = 'multiply'; g.fillStyle = 'rgba(255,236,205,0.18)'; g.fillRect(o.img.x, o.img.y, o.img.w, o.img.h);
    g.globalCompositeOperation = 'source-over';
    const sh = g.createLinearGradient(o.img.x, o.img.y, o.img.x + o.img.w, o.img.y + o.img.h);
    sh.addColorStop(0, 'rgba(255,255,255,0.07)'); sh.addColorStop(0.5, 'rgba(255,255,255,0)'); sh.addColorStop(1, 'rgba(0,0,0,0.06)');
    g.fillStyle = sh; g.fillRect(o.img.x, o.img.y, o.img.w, o.img.h);
    if (o.caption) {
      const capTop = o.img.y + o.img.h, capH = o.h / 2 - capTop;
      g.fillStyle = '#2b2622'; g.textAlign = 'center'; g.textBaseline = 'middle';
      fitFont(g, o.caption, 'Anton', o.w * 0.84, capH * 0.62, 1);
      g.fillText(o.caption, 0, capTop + capH * 0.53);
    }
  } else if (o.kind === 'strip') {
    paperFill(g, -o.w / 2, -o.h / 2, o.w, o.h, C.paper, R, 0.06);
  } else if (o.kind === 'blueprint') {
    g.fillStyle = C.blue; g.fillRect(-o.w / 2, -o.h / 2, o.w, o.h);
    const vg = g.createRadialGradient(0, 0, o.w * 0.1, 0, 0, o.w * 0.75); vg.addColorStop(0, 'rgba(255,255,255,0.06)'); vg.addColorStop(1, 'rgba(0,0,0,0.25)');
    g.fillStyle = vg; g.fillRect(-o.w / 2, -o.h / 2, o.w, o.h);
    g.strokeStyle = 'rgba(214,232,250,0.10)'; g.lineWidth = 2;
    for (let x = -o.w / 2; x < o.w / 2; x += 50) { g.beginPath(); g.moveTo(x, -o.h / 2); g.lineTo(x, o.h / 2); g.stroke(); }
    for (let y = -o.h / 2; y < o.h / 2; y += 50) { g.beginPath(); g.moveTo(-o.w / 2, y); g.lineTo(o.w / 2, y); g.stroke(); }
    g.strokeStyle = C.line; g.lineWidth = 7; g.strokeRect(-o.w / 2 + 40, -o.h / 2 + 40, o.w - 80, o.h - 80);
    g.fillStyle = '#e8f2fc'; g.textAlign = 'left'; g.textBaseline = 'middle';
    const tr = o.rects.title, tx = -o.w / 2 + tr[0] * o.w, tw = (tr[2] - tr[0]) * o.w, th = (tr[3] - tr[1]) * o.h;
    fitFont(g, o.title, 'Anton', tw, th * 0.8, 1); g.fillText(o.title, tx, -o.h / 2 + (tr[1] + tr[3]) / 2 * o.h);
    // relay racks, drawn as a plan: six cabinets of relay rows
    g.lineWidth = 5; g.strokeStyle = C.line;
    const rx = -o.w / 2 + 0.06 * o.w, ry = -o.h / 2 + 0.34 * o.h, rw = 0.40 * o.w, rh = 0.56 * o.h;
    for (let k = 0; k < 6; k++) {
      const cx = rx + k * rw / 6, cw = rw / 6 - 14;
      g.strokeRect(cx, ry, cw, rh);
      g.save(); g.globalAlpha = 0.55; g.lineWidth = 3;
      for (let j = 1; j < 14; j++) { g.beginPath(); g.moveTo(cx + 10, ry + j * rh / 14); g.lineTo(cx + cw - 10, ry + j * rh / 14); g.stroke(); }
      g.restore();
    }
    g.save(); g.globalAlpha = 0.5; g.setLineDash([18, 14]); g.beginPath(); g.moveTo(rx, ry + rh + 50); g.lineTo(rx + rw, ry + rh + 50); g.stroke(); g.restore();
  } else if (o.kind === 'relay') {
    paperFill(g, -o.w / 2, -o.h / 2, o.w, o.h, '#ece3cd', R, 0.05);
    g.fillStyle = C.ink; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
    fitFont(g, o.label, 'Anton', o.w * 0.5, o.h * 0.2, 1); g.fillText(o.label, -o.w / 2 + o.w * 0.07, -o.h / 2 + o.h * 0.25);
  } else if (o.kind === 'letter') {
    paperFill(g, -o.w / 2, -o.h / 2, o.w, o.h, '#efe3c6', R, 0.09);
    g.fillStyle = '#3b2f24'; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
    g.font = `800 ${o.h * 0.16}px Playfair`; g.fillText(o.header, -o.w / 2 + o.w * 0.06, -o.h / 2 + o.h * 0.2);
    greyLines(g, -o.w / 2 + o.w * 0.06, -o.h / 2 + o.h * 0.87, o.w * 0.88, 2, o.h * 0.05, R);
  } else if (o.kind === 'card') {
    card(g, o, R);
  } else if (o.kind === 'clock') {
    const r = o.w / 2;
    g.fillStyle = '#2a211b'; g.beginPath(); g.arc(0, 0, r, 0, TAU); g.fill();
    const fg = g.createRadialGradient(-r * 0.2, -r * 0.25, r * 0.1, 0, 0, r * 0.9); fg.addColorStop(0, '#f6efdf'); fg.addColorStop(1, '#ddd1b6');
    g.fillStyle = fg; g.beginPath(); g.arc(0, 0, r * 0.9, 0, TAU); g.fill();
    g.fillStyle = C.ink; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `700 ${r * 0.2}px Playfair`;
    for (let k = 1; k <= 12; k++) { const a = -k / 12 * TAU - Math.PI / 2 + TAU; g.fillText(String(k), Math.cos(a) * r * 0.7, Math.sin(a) * r * 0.7); }
    g.lineWidth = r * 0.012; g.strokeStyle = C.ink;
    for (let k = 0; k < 60; k++) { const a = k / 60 * TAU, l = k % 5 ? 0.04 : 0.08; g.beginPath(); g.moveTo(Math.cos(a) * r * 0.86, Math.sin(a) * r * 0.86); g.lineTo(Math.cos(a) * r * (0.86 - l), Math.sin(a) * r * (0.86 - l)); g.stroke(); }
  } else if (o.kind === 'phone') {
    rr(g, -o.w / 2, -o.h / 2, o.w, o.h, o.w * 0.14); g.fillStyle = '#101114'; g.fill();
    g.lineWidth = o.w * 0.012; g.strokeStyle = '#3a3c42'; g.stroke();
    const m = o.w * 0.05; rr(g, -o.w / 2 + m, -o.h / 2 + m, o.w - 2 * m, o.h - 2 * m, o.w * 0.1);
    const sg = g.createLinearGradient(0, -o.h / 2, 0, o.h / 2); sg.addColorStop(0, '#1d2a44'); sg.addColorStop(1, '#0c1220');
    g.fillStyle = sg; g.fill();
    g.fillStyle = '#e9eef8'; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.font = `600 ${o.w * 0.26}px Poppins`; g.fillText('15:45', 0, -o.h / 2 + o.h * 0.17);
  } else if (o.kind === 'sticky') {
    paperFill(g, -o.w / 2, -o.h / 2, o.w, o.h, o.color || '#ffe27a', R, 0.03);
    g.fillStyle = 'rgba(0,0,0,0.06)'; g.fillRect(-o.w / 2, -o.h / 2, o.w, o.h * 0.1);
    g.fillStyle = '#2a2418'; g.textAlign = 'center'; g.textBaseline = 'middle';
    const lines = fitFont(g, o.text || '', 'Caveat', o.w * 0.78, o.h * 0.7, 4, 700);
    const fs = parseFloat(g.font.match(/(\d+(\.\d+)?)px/)[1]);
    (lines || [o.text || '']).forEach((ln, i, a) => g.fillText(ln, 0, (i - (a.length - 1) / 2) * fs * 1.05 + o.h * 0.04));
  } else if (o.kind === 'ticket') {
    paperFill(g, -o.w / 2, -o.h / 2, o.w, o.h, o.color || '#e7d3a1', R, 0.1);
    g.globalCompositeOperation = 'destination-out';
    for (const sy of [-1, 1]) { g.beginPath(); g.arc(-o.w * 0.2, sy * o.h / 2, o.h * 0.07, 0, TAU); g.fill(); }
    for (let k = 0; k < 9; k++) { g.beginPath(); g.arc(-o.w * 0.2, -o.h * 0.4 + k * o.h * 0.1, o.h * 0.014, 0, TAU); g.fill(); }
    g.globalCompositeOperation = 'source-over';
    g.fillStyle = '#7a1f16'; g.textBaseline = 'middle'; g.textAlign = 'center';
    g.font = `400 ${o.h * 0.34}px Anton`; g.fillText((o.big || 'ADMIT ONE').toUpperCase(), o.w * 0.15, -o.h * 0.05);
    g.fillStyle = C.ink; g.font = `700 ${o.h * 0.12}px PoppinsB`; g.fillText((o.small || '').toUpperCase(), o.w * 0.15, o.h * 0.27);
    g.textAlign = 'left'; g.font = `700 ${o.h * 0.09}px Poppins`; g.save(); g.translate(-o.w * 0.34, o.h * 0.36); g.rotate(-Math.PI / 2); g.fillText(o.serial || 'No. 0001', 0, 0); g.restore();
  }
  return c;
}

function card(g, o, R) {
  const x = -o.w / 2, y = -o.h / 2;
  g.textAlign = 'center'; g.textBaseline = 'middle';
  if (o.style === 'olive') {
    g.fillStyle = '#545335'; g.fillRect(x, y, o.w, o.h);
    noiseFill(g, x, y, o.w, o.h, R, 0.08, 600);
    g.strokeStyle = 'rgba(232,226,200,0.6)'; g.lineWidth = 8; g.strokeRect(x + 30, y + 30, o.w - 60, o.h - 60);
    g.fillStyle = '#ebe4c8'; fitFont(g, o.big, 'Anton', o.w * 0.8, o.h * 0.62, 1); g.fillText(o.big, 0, o.h * 0.03);
    g.globalCompositeOperation = 'destination-out'; noiseFill(g, x, y, o.w, o.h, R, 0.25, 900, true); g.globalCompositeOperation = 'source-over';
  } else if (o.style === 'pulp') {
    paperFill(g, x, y, o.w, o.h, '#eadcb6', R, 0.12);
    g.fillStyle = '#8f2b1f';
    const lines = fitFont(g, o.big, 'PlayfairI', o.w * 0.86, o.h * 0.56, 2, 900);
    const fs = parseFloat(g.font.match(/(\d+(\.\d+)?)px/)[1]);
    lines.forEach((ln, i) => g.fillText(ln, 0, y + o.h * 0.1 + fs * (0.62 + i * 1.02)));
    g.fillStyle = '#3a3027'; fitFont(g, o.small, 'Poppins', o.w * 0.8, o.h * 0.1, 1); g.fillText(o.small, 0, y + o.h * 0.84);
  } else if (o.style === 'museum') {
    g.fillStyle = '#1e1e21'; g.fillRect(x, y, o.w, o.h);
    g.fillStyle = 'rgba(255,255,255,0.05)'; g.fillRect(x, y, o.w, o.h * 0.04);
    g.fillStyle = '#f2efe8';
    const lines = fitFont(g, o.big, 'PoppinsB', o.w * 0.86, o.h * 0.5, 2);
    const fs = parseFloat(g.font.match(/(\d+(\.\d+)?)px/)[1]);
    lines.forEach((ln, i) => g.fillText(ln, 0, y + o.h * 0.14 + fs * (0.6 + i * 1.08)));
    g.fillStyle = C.amber; fitFont(g, o.small, 'Poppins', o.w * 0.8, o.h * 0.13, 1); g.fillText(o.small, 0, y + o.h * 0.82);
  } else if (o.style === 'quote') {
    paperFill(g, x, y, o.w, o.h, '#f1e8d4', R, 0.06);
    g.fillStyle = C.ink;
    const lines = fitFont(g, o.big, 'PlayfairI', o.w * 0.84, o.h * 0.56, 2, 700);
    const fs = parseFloat(g.font.match(/(\d+(\.\d+)?)px/)[1]);
    lines.forEach((ln, i) => g.fillText(ln, 0, y + o.h * 0.12 + fs * (0.62 + i * 1.08)));
    g.fillStyle = '#7a2a20'; fitFont(g, o.small, 'Poppins', o.w * 0.6, o.h * 0.1, 1); g.fillText(o.small, 0, y + o.h * 0.84);
  }
}

// Find the biggest font that fits text into maxLines lines within w x h. Returns the lines.
function fitFont(g, text, fam, w, h, maxLines, weight) {
  const wt = weight || (fam.startsWith('Playfair') ? 700 : 400);
  for (let size = h; size > 8; size *= 0.96) {
    g.font = `${wt} ${size}px ${fam}`;
    const words = text.split(' '), lines = []; let cur = '';
    for (const wd of words) {
      const test = cur ? cur + ' ' + wd : wd;
      if (g.measureText(test).width <= w || !cur) cur = test; else { lines.push(cur); cur = wd; }
    }
    lines.push(cur);
    if (lines.length <= maxLines && lines.every(l => g.measureText(l).width <= w) && lines.length * size * 1.08 <= h * 1.02 + size * 0.1) return lines;
  }
  return [text];
}
function hash(s) { let h = 2166136261; for (const ch of s) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
function rr(g, x, y, w, h, r) { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); }
function paperFill(g, x, y, w, h, color, R, age) {
  g.fillStyle = color; g.fillRect(x, y, w, h);
  const gr = g.createRadialGradient(x + w * 0.5, y + h * 0.45, Math.min(w, h) * 0.2, x + w * 0.5, y + h * 0.5, Math.max(w, h) * 0.75);
  gr.addColorStop(0, 'rgba(255,255,255,0.05)'); gr.addColorStop(1, `rgba(120,90,50,${age * 2.2})`);
  g.fillStyle = gr; g.fillRect(x, y, w, h);
  noiseFill(g, x, y, w, h, R, age * 0.5, Math.round(w * h / 4000));
}
function noiseFill(g, x, y, w, h, R, alpha, n, erase) {
  g.save();
  for (let i = 0; i < n; i++) {
    const s = 2 + R() * 6;
    g.fillStyle = erase ? `rgba(0,0,0,${alpha * R()})` : (R() < 0.5 ? `rgba(0,0,0,${alpha * R()})` : `rgba(255,255,255,${alpha * R()})`);
    g.fillRect(x + R() * w, y + R() * h, s, s);
  }
  g.restore();
}
function greyLines(g, x, y, w, n, gap, R) {
  g.save(); g.strokeStyle = C.grey; g.lineCap = 'round'; g.lineWidth = gap * 0.32;
  for (let i = 0; i < n; i++) { const l = w * (i === n - 1 ? 0.45 + R() * 0.2 : 0.82 + R() * 0.18); g.beginPath(); g.moveTo(x, y + i * gap); g.lineTo(x + l, y + i * gap); g.stroke(); }
  g.restore();
}
function shadowFor(o) {
  const k = 0.12, pad = Math.max(o.w, o.h) * 0.12;
  const c = mk((o.w + 2 * pad) * k, (o.h + 2 * pad) * k), g = c.getContext('2d');
  g.filter = `blur(${pad * k * 0.35}px)`; g.fillStyle = 'rgba(0,0,0,0.9)';
  if (o.kind === 'clock') { g.beginPath(); g.arc(c.width / 2, c.height / 2, o.w / 2 * k, 0, TAU); g.fill(); }
  else g.fillRect(pad * k, pad * k, o.w * k, o.h * k);
  return { c, pad };
}

// ───────────────────────── geometry ─────────────────────────
function localRect(o, rect) {
  if (!rect) return [-o.w / 2, -o.h / 2, o.w / 2, o.h / 2];
  const r = typeof rect === 'string' ? o.rects[rect] : rect, b = o.img;
  return [b.x + r[0] * b.w, b.y + r[1] * b.h, b.x + r[2] * b.w, b.y + r[3] * b.h];
}
function toWorld(o, x, y) { const c = Math.cos(o.r), s = Math.sin(o.r); return [o.x + x * c - y * s, o.y + x * s + y * c]; }
function worldCorners(o, rect) { const [a, b, c, d] = localRect(o, rect); return [[a, b], [c, b], [c, d], [a, d]].map(p => toWorld(o, p[0], p[1])); }

// ───────────────────────── camera ─────────────────────────
function viewUnits(z) { return [W / (BASE * z), H / (BASE * z)]; }
function frameFocus(f, jitterSeed) {
  const list = f.items ? f.items.map(id => [byId(id), null]) : [[byId(f.item), f.rect || null]];
  const meanRot = list.reduce((s, [o]) => s + o.r, 0) / list.length;
  const J = rng(jitterSeed);
  const roll = -meanRot * 0.75 + (J() - 0.5) * 0.9 * DEG;
  let pts = [];
  for (const [o, rect] of list) pts = pts.concat(worldCorners(o, rect));
  const cx0 = pts.reduce((s, p) => s + p[0], 0) / pts.length, cy0 = pts.reduce((s, p) => s + p[1], 0) / pts.length;
  const cr = Math.cos(roll), sr = Math.sin(roll);
  const rp = pts.map(([x, y]) => [(x - cx0) * cr - (y - cy0) * sr, (x - cx0) * sr + (y - cy0) * cr]);
  const xs = rp.map(p => p[0]), ys = rp.map(p => p[1]);
  const minx = Math.min(...xs), maxx = Math.max(...xs), miny = Math.min(...ys), maxy = Math.max(...ys);
  const pad = f.pad === undefined ? 0.15 : f.pad;
  const bw = (maxx - minx) * (1 + 2 * pad), bh = (maxy - miny) * (1 + 2 * pad);
  // composition: vertical frames keep the hero a little above centre
  const mx = (minx + maxx) / 2, my = (miny + maxy) / 2 + (H > W ? (maxy - miny) * 0.06 : 0);
  const cx = cx0 + mx * cr + my * sr, cy = cy0 - mx * sr + my * cr;
  let z = Math.min(W / BASE / bw, H / BASE / bh);
  let zmax = 3.2;
  for (const [o] of list) if (o.srcPPU) zmax = Math.min(zmax, 1.4 * o.srcPPU / BASE);
  // Vertical frames: a wide photo region is not shrunk to fit; the camera reads across it
  // during the line (left to right, or from the first listed item to the last).
  const wide = H > W && bw / bh > (W / H) * 1.5 && (list.length > 1 || list[0][0].kind === 'photo');
  if (wide) {
    const zs = Math.min(H / BASE / bh, (W / BASE / bw) * 2.0, zmax);
    const vwu = W / BASE / zs, span = (maxx - minx) * (1 + pad);
    const travel = Math.max(0, span - vwu * 0.92);
    let dir = 1;
    if (list.length > 1) {
      const c = o => { const [x, y] = [o.x - cx0, o.y - cy0]; return x * cr - y * sr; };
      dir = Math.sign(c(list[list.length - 1][0]) - c(list[0][0])) || 1;
    }
    const at = m => ({ x: cx0 + m * cr + my * sr, y: cy0 - m * sr + my * cr });
    const s = at(mx - dir * travel / 2), e = at(mx + dir * travel / 2);
    return { x: s.x, y: s.y, lz: Math.log(zs), r: roll, sweep: { x: e.x - s.x, y: e.y - s.y } };
  }
  z = Math.min(z, zmax);
  return { x: cx, y: cy, lz: Math.log(z), r: roll };
}
function overview() {
  let pts = [];
  for (const o of ITEMS) if (o.land < S.duration) pts = pts.concat(worldCorners(o, null));
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  const bw = (Math.max(...xs) - Math.min(...xs)) * 1.06, bh = (Math.max(...ys) - Math.min(...ys)) * 1.08;
  return { x: (Math.max(...xs) + Math.min(...xs)) / 2, y: (Math.max(...ys) + Math.min(...ys)) / 2, lz: Math.log(Math.min(W / BASE / bw, H / BASE / bh)), r: 0 };
}
const KEYS = ['x', 'y', 'lz', 'r'];
function sub(a, b) { const o = {}; for (const k of KEYS) o[k] = a[k] - b[k]; return o; }
function add(a, b, s = 1) { const o = {}; for (const k of KEYS) o[k] = a[k] + b[k] * s; return o; }
function screenDist(a, b) {
  const z = Math.exp(Math.min(a.lz, b.lz));
  return Math.hypot(a.x - b.x, a.y - b.y) * z * BASE / Math.min(W, H) + Math.abs(a.lz - b.lz) * 0.9;
}
function planCamera() {
  const B = S.beats, T = B.map((b, i) => frameFocus(b.focus, 7 + i * 13));
  const segs = [];
  // moves
  const moves = [];
  for (let i = 1; i < B.length; i++) {
    const d = screenDist(T[i - 1], T[i]);
    let L = clamp(0.8 + 0.6 * Math.log2(1 + d), 0.8, 2.6);
    let s = B[i].a + 0.05 - 0.58 * L;
    const prevEnd = i > 1 ? moves[i - 2].e : -1e9;
    // never leave before the previous line has finished and its last visual moment has been seen
    const lastCue = Math.max(-1e9, ...(B[i - 1].cues || []).filter(c => c.do !== 'type').map(c => c.t));
    const earliest = Math.max(prevEnd + 0.3, B[i - 1].b - 0.25, lastCue + 0.75);
    if (s < earliest) { s = earliest; L = Math.max(d > 0.55 ? 1.15 : 0.7, Math.min(L, B[i].a + 0.8 - s)); }
    moves.push({ i, s, e: s + L, L, d });
  }
  const tEnd = S.duration;
  const final = S.ending === 'overview' ? overview() : null;
  const finalS = final ? Math.max(B[B.length - 1].b + 0.35, tEnd - 3.4) : tEnd + 1;
  // holds with drift toward the next target (the camera never stops dead)
  const holds = [];
  for (let i = 0; i < B.length; i++) {
    const hs = i === 0 ? Math.min(0, S.t0 || 0) - 0.5 : moves[i - 1].e;
    const he = i < B.length - 1 ? moves[i].s : finalS;
    const next = i < B.length - 1 ? T[i + 1] : (final || T[i]);
    const dv = sub(next, T[i]);
    const dist = Math.hypot(dv.x, dv.y), vw = viewUnits(Math.exp(T[i].lz))[0];
    const amt = dist > 1 ? Math.min(dist * 0.05, vw * 0.035) / dist : 0;
    const push = B[i].push === undefined ? 0.035 : B[i].push;
    const drift = T[i].sweep ? { x: T[i].sweep.x + dv.x * amt * 0.5, y: T[i].sweep.y + dv.y * amt * 0.5, lz: push * 0.5, r: dv.r * 0.04 }
      : { x: dv.x * amt, y: dv.y * amt, lz: push, r: dv.r * 0.04 };
    const len = Math.max(0.2, he - hs);
    holds.push({ s: hs, e: he, p0: T[i], v: { x: drift.x / len, y: drift.y / len, lz: drift.lz / len, r: drift.r / len } });
  }
  CAM = { T, moves, holds, final, finalS, tEnd };
}
function holdAt(h, t) { return add(h.p0, h.v, t - h.s); }
function quintic(p0, v0, p1, v1, L, s) {
  const s2 = s * s, s3 = s2 * s, s4 = s3 * s, s5 = s4 * s;
  const h0 = 1 - 10 * s3 + 15 * s4 - 6 * s5, h1 = s - 6 * s3 + 8 * s4 - 3 * s5, h4 = -4 * s3 + 7 * s4 - 3 * s5, h5 = 10 * s3 - 15 * s4 + 6 * s5;
  const o = {};
  for (const k of KEYS) o[k] = h0 * p0[k] + h1 * v0[k] * L + h4 * v1[k] * L + h5 * p1[k];
  return o;
}
function camAt(t) {
  const { holds, moves, final, finalS } = CAM;
  let c = null;
  if (final && t >= finalS) {
    const h = holds[holds.length - 1], p0 = holdAt(h, finalS), L = Math.max(1.8, CAM.tEnd - finalS - 0.3);
    const s = clamp((t - finalS) / L, 0, 1);
    c = quintic(p0, h.v, final, { x: 0, y: 0, lz: -0.01, r: 0 }, L, s);
    if (s >= 1) c = add(final, { x: 0, y: 0, lz: -0.01, r: 0 }, t - finalS - L);
  } else {
    for (const m of moves) {
      if (t >= m.s && t < m.e) {
        const a = holds[m.i - 1], b = holds[m.i];
        const p0 = holdAt(a, m.s), s = (t - m.s) / m.L;
        c = quintic(p0, a.v, b.p0, b.v, m.L, s);
        const dip = m.d > 0.55 ? clamp(0.5 * Math.log(1 + m.d * 0.9), 0, 1.05) : 0;
        c.lz -= dip * Math.pow(Math.sin(Math.PI * s), 2);
        break;
      }
    }
    if (!c) {
      let h = holds[0];
      for (const x of holds) if (t >= x.s) h = x;
      c = holdAt(h, t);
    }
  }
  return c;
}
// handheld: layered slow sines, in screen pixels at 1080p
function handheld(t) {
  const k = BASE;
  return {
    x: k * 3.4 * (Math.sin(t * 1.31 + 1.7) * 0.6 + Math.sin(t * 3.17 + 0.4) * 0.28 + Math.sin(t * 7.9) * 0.12),
    y: k * 2.8 * (Math.sin(t * 1.07 + 4.1) * 0.6 + Math.sin(t * 2.71 + 2.2) * 0.3 + Math.sin(t * 8.3 + 1) * 0.1),
    r: 0.11 * DEG * (Math.sin(t * 0.83 + 2) * 0.7 + Math.sin(t * 2.3) * 0.3),
  };
}
function shakeAt(t) {
  let x = 0, y = 0;
  for (const s of SHAKES) {
    const d = t - s.t; if (d < 0 || d > 0.6) continue;
    const a = s.a * BASE * Math.exp(-d * 9);
    x += a * Math.sin(d * 47 + s.t); y += a * Math.cos(d * 59 + s.t * 2);
  }
  return { x, y };
}

// ───────────────────────── heroes / annotations ─────────────────────────
function planHeroes() {
  const B = S.beats;
  HEROES = B.map((b, i) => ({ set: new Set(b.focus.items || [b.focus.item]), s: i === 0 ? -1e9 : b.a - 0.3, e: i < B.length - 1 ? B[i + 1].a - 0.3 : 1e9 }));
}
function heroness(id, t) {
  let h = 0;
  for (const x of HEROES) {
    if (!x.set.has(id)) continue;
    const up = x.s < -1e8 ? 1 : smooth((t - x.s + 0.25) / 0.5), down = x.e > 1e8 ? 1 : 1 - smooth((t - x.e + 0.25) / 0.5);
    h += Math.min(up, down);
  }
  return clamp(h, 0, 1);
}
function dimStrength(t) {
  if (CAM.final && t > CAM.finalS) return 0.62 * (1 - smooth((t - CAM.finalS) / 1.6));
  return 0.62;
}
function planAnnotations() {
  ANN = []; SHAKES = [];
  if (S.cues) for (const c of S.cues) ANN.push(Object.assign({}, c));  // whole-film cues: state persists across parts
  else S.beats.forEach((b, i) => {
    const end = i < S.beats.length - 1 ? S.beats[i + 1].a - 0.3 : 1e9;
    for (const c of (b.cues || [])) ANN.push(Object.assign({ end }, c));
  });
  for (const o of ITEMS) if (o.land > -1e8) SHAKES.push({ t: o.land, a: o.kind === 'photo' ? 3.5 : 2.5 });
  for (const a of ANN) if (a.do === 'stamp') SHAKES.push({ t: a.t + 0.09, a: 6 });
}
function annAlpha(a, t) { return a.end > 1e8 ? 1 : 1 - smooth((t - a.end) / 0.45); }

// ───────────────────────── drawing ─────────────────────────
let deskPattern = null;
function drawDesk(g, cam, t) {
  if (!deskPattern) {
    const tile = mk(1024, 1024), tg = tile.getContext('2d'), R = rng(42);
    const SURF = { walnut: '#17110d', slate: '#14181f', felt: '#10241a', navy: '#0e1626' }, base = SURF[S.desk] || C.desk;
    tg.fillStyle = base; tg.fillRect(0, 0, 1024, 1024);
    for (let i = 0; i < 260; i++) {
      const y = R() * 1024, a = 0.02 + R() * 0.05, w = 1 + R() * 5;
      tg.strokeStyle = R() < 0.5 ? `rgba(90,60,36,${a})` : `rgba(0,0,0,${a * 1.5})`; tg.lineWidth = w;
      tg.beginPath();
      for (let x = -10; x <= 1034; x += 32) { const yy = y + Math.sin(x / 1024 * TAU * 2 + i) * 6 + Math.sin(x / 1024 * TAU * 5 + i * 3) * 2; x < 0 ? tg.moveTo(x, yy) : tg.lineTo(x, yy); }
      tg.stroke();
    }
    noiseFill(tg, 0, 0, 1024, 1024, R, 0.05, 9000);
    deskPattern = g.createPattern(tile, 'repeat');
    deskPattern.setTransform(new DOMMatrix().scale(4.2, 4.2));
  }
  const wd = S.world, [vw, vh] = viewUnits(Math.exp(cam.lz)), m = Math.max(vw, vh) * 0.8;
  g.fillStyle = deskPattern; g.fillRect(cam.x - m, cam.y - m, 2 * m, 2 * m);
  // warm lamp pool following the story
  const lamp = g.createRadialGradient(cam.x, cam.y, 0, cam.x, cam.y, Math.max(vw, vh) * 0.75);
  lamp.addColorStop(0, 'rgba(255,196,130,0.13)'); lamp.addColorStop(0.6, 'rgba(255,170,100,0.04)'); lamp.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = lamp; g.fillRect(cam.x - m, cam.y - m, 2 * m, 2 * m);
}
function dropState(o, t) {
  if (o.land < -1e8 || t >= o.land + 0.35) return { vis: 1, s: 1, r: 0, lift: 0 };
  const p = (t - (o.land - 0.55)) / 0.55;
  if (p < 0) return { vis: 0 };
  if (p < 1) { const q = 1 - easeIn(p); return { vis: smooth(p * 2.5), s: 1 + 0.32 * q, r: q * 5 * DEG * (hash(o.id) % 2 ? 1 : -1), lift: q }; }
  const d = t - o.land; return { vis: 1, s: 1 - 0.012 * Math.sin(d / 0.35 * Math.PI), r: 0, lift: 0 };
}
function drawItem(g, o, t, dim) {
  const ds = dropState(o, t);
  if (!ds.vis) return;
  g.save(); g.translate(o.x, o.y); g.rotate(o.r + ds.r); g.scale(ds.s, ds.s);
  g.globalAlpha = ds.vis;
  // shadow: lifted objects cast a larger, softer, offset shadow
  const sh = o.shadow, off = 16 + 120 * ds.lift, grow = 1 + 0.08 * ds.lift;
  g.save(); g.globalAlpha = ds.vis * (0.55 - 0.25 * ds.lift);
  g.drawImage(sh.c, -o.w / 2 * grow - sh.pad + off * 0.6, -o.h / 2 * grow - sh.pad + off, o.w * grow + 2 * sh.pad, o.h * grow + 2 * sh.pad);
  g.restore();
  g.drawImage(pre[o.id], -o.w / 2, -o.h / 2, o.w, o.h);
  dynamic(g, o, t);
  for (const a of ANN) if (a.item === o.id && a.do !== 'thread') annotation(g, o, a, t);
  if (dim > 0.002) {
    g.globalAlpha = dim; g.fillStyle = '#05040a';
    if (o.kind === 'clock') { g.beginPath(); g.arc(0, 0, o.w / 2 + 1, 0, TAU); g.fill(); } else g.fillRect(-o.w / 2 - 1, -o.h / 2 - 1, o.w + 2, o.h + 2);
  }
  g.restore();
}

function cueT(o, kind) { return ANN.filter(a => a.item === o.id && a.do === kind); }
function dynamic(g, o, t) {
  if (o.kind === 'strip') {
    const ty = cueT(o, 'type')[0]; if (!ty) return;
    const p = clamp((t - ty.t - 0.1) / Math.max(0.3, ty.t2 - ty.t), 0, 1), n = Math.round(o.text.length * p);
    g.fillStyle = C.ink; g.textAlign = 'center'; g.textBaseline = 'middle';
    fitFont(g, o.text, 'Anton', o.w * 0.9, o.h * 0.66, 1);
    const full = g.measureText(o.text).width, part = o.text.slice(0, n);
    g.textAlign = 'left'; g.fillText(part, -full / 2, o.h * 0.04);
    if (p > 0 && p < 1 && Math.floor(t * 4) % 2 === 0) { g.fillRect(-full / 2 + g.measureText(part).width + 8, -o.h * 0.26, 10, o.h * 0.56); }
  } else if (o.kind === 'blueprint') {
    const wr = cueT(o, 'write')[0]; if (!wr) return;
    const p = smooth((t - wr.t + 0.05) / 0.7); if (p <= 0) return;
    const fr = o.rects.figure, x = -o.w / 2 + fr[0] * o.w, y = -o.h / 2 + fr[1] * o.h, w = (fr[2] - fr[0]) * o.w, h = (fr[3] - fr[1]) * o.h;
    g.save(); g.beginPath(); g.rect(x - 20, y - 20, (w + 40) * p, h + 40); g.clip();
    g.fillStyle = C.amber; g.textAlign = 'center'; g.textBaseline = 'middle';
    fitFont(g, o.figure, 'Anton', w, h * 0.85, 1); g.fillText(o.figure, x + w / 2, y + h / 2);
    g.restore();
  } else if (o.kind === 'relay') {
    const clicks = cueT(o, 'click').map(a => a.t).sort((a, b) => a - b);
    let closed = 0, since = 9;
    clicks.forEach((ct, i) => { if (t >= ct) { closed = (i % 2 === 0) ? 1 : 0; since = t - ct; } });
    // animate the snap with a little overshoot
    const target = closed ? 0 : 1, prev = closed ? 1 : 0;
    const k = since < 0.12 ? backOut(since / 0.12) : 1, open = lerp(prev, target, clicks.length && t >= clicks[0] ? k : 1);
    drawRelay(g, o, clicks.length && t >= clicks[0] ? open : 1);
  } else if (o.kind === 'letter') {
    const hl = cueT(o, 'highlight')[0];
    const qr = o.rects.quote, x0 = -o.w / 2 + qr[0] * o.w, w = (qr[2] - qr[0]) * o.w, y0 = -o.h / 2 + qr[1] * o.h, hh = (qr[3] - qr[1]) * o.h;
    const n = o.quote.length, lh = hh / n;
    g.font = `500 ${lh * 0.66}px PlayfairI`; g.textBaseline = 'middle'; g.textAlign = 'left';
    const total = o.quote.reduce((s, l) => s + l.length, 0);
    const p = hl ? clamp((t - hl.t + 0.05) / Math.max(0.4, hl.t2 - hl.t), 0, 1) : 0;
    const a = hl ? annAlpha(hl, t) : 0;
    let acc = 0;
    o.quote.forEach((ln, i) => {
      const lw = g.measureText(ln).width, f = clamp((p * total - acc) / ln.length, 0, 1); acc += ln.length;
      if (f > 0 && a > 0) { g.save(); g.globalAlpha *= a; g.globalCompositeOperation = 'multiply'; g.fillStyle = C.hl; g.fillRect(x0 - 12, y0 + i * lh + lh * 0.16, (lw + 24) * f, lh * 0.7); g.restore(); }
      g.fillStyle = '#2a211a'; g.fillText(ln, x0, y0 + i * lh + lh * 0.52);
    });
  } else if (o.kind === 'clock') {
    const r = o.w / 2, spin = cueT(o, 'spin')[0];
    let extra = 0; if (spin) extra = -smooth((t - spin.t) / 1.6) * TAU;
    const base = -(t * 0.9);  // runs counterclockwise
    hand(g, base / 12 + extra / 12 - 0.6, r * 0.45, r * 0.05, C.ink);
    hand(g, base + extra + 1.1, r * 0.68, r * 0.032, C.ink);
    hand(g, -Math.floor(t) / 60 * TAU, r * 0.76, r * 0.012, C.red);
    g.fillStyle = C.ink; g.beginPath(); g.arc(0, 0, r * 0.04, 0, TAU); g.fill();
    // glass
    const gl = g.createLinearGradient(-r, -r, r, r); gl.addColorStop(0, 'rgba(255,255,255,0.16)'); gl.addColorStop(0.45, 'rgba(255,255,255,0)');
    g.fillStyle = gl; g.beginPath(); g.arc(0, 0, r * 0.9, 0, TAU); g.fill();
  } else if (o.kind === 'phone') {
    const nt = cueT(o, 'notify')[0]; if (!nt) return;
    const p = backOut((t - nt.t + 0.15) / 0.45); if (t < nt.t - 0.15) return;
    const m = o.w * 0.09, cw = o.w - 2 * m, ch = o.h * 0.2, y = -o.h / 2 + o.h * 0.3 - (1 - p) * o.h * 0.25;
    g.save(); g.globalAlpha *= clamp(p * 1.5, 0, 1);
    rr(g, -cw / 2, y, cw, ch, o.w * 0.05); g.fillStyle = 'rgba(244,246,250,0.97)'; g.fill();
    const ic = ch * 0.36; rr(g, -cw / 2 + m * 0.6, y + ch * 0.14, ic, ic, ic * 0.24); g.fillStyle = C.red; g.fill();
    g.fillStyle = '#5b606b'; g.textAlign = 'left'; g.textBaseline = 'middle'; g.font = `600 ${ch * 0.16}px Poppins`;
    g.fillText('UPDATE', -cw / 2 + m * 0.6 + ic + m * 0.4, y + ch * 0.14 + ic / 2);
    g.fillStyle = '#121418'; g.font = `600 ${ch * 0.2}px PoppinsB`;
    const lines = fitFont(g, o.note, 'PoppinsB', cw - m * 1.2, ch * 0.46, 2, 800); const fs = parseFloat(g.font.match(/(\d+(\.\d+)?)px/)[1]);
    lines.forEach((ln, i) => g.fillText(ln, -cw / 2 + m * 0.6, y + ch * 0.62 + i * fs * 1.08));
    g.restore();
  }
}
function hand(g, a, len, w, col) { g.save(); g.rotate(a); g.strokeStyle = col; g.lineCap = 'round'; g.lineWidth = w; g.beginPath(); g.moveTo(0, len * 0.14); g.lineTo(0, -len); g.stroke(); g.restore(); }
function drawRelay(g, o, open) {
  const u = o.w / 100, ox = -o.w / 2, oy = -o.h / 2;
  const P = (x, y) => [ox + x * u, oy + y * u];
  g.save(); g.lineJoin = 'round'; g.lineCap = 'round';
  // base
  g.fillStyle = '#4b3a2c'; g.fillRect(...P(10, 56), 80 * u, 6 * u);
  // coil
  const [cx, cy] = P(22, 30);
  g.fillStyle = '#b8743a'; g.fillRect(cx, cy, 20 * u, 26 * u);
  g.strokeStyle = 'rgba(80,40,10,0.55)'; g.lineWidth = u * 0.5;
  for (let k = 1; k < 13; k++) { g.beginPath(); g.moveTo(cx, cy + k * 2 * u); g.lineTo(cx + 20 * u, cy + k * 2 * u); g.stroke(); }
  // yoke
  g.fillStyle = '#6b7078'; g.fillRect(...P(18, 26), 28 * u, 4 * u); g.fillRect(...P(44, 26), 4 * u, 30 * u);
  // armature pivots near the yoke top-right; open lifts the far end
  const [px, py] = P(46, 24);
  g.save(); g.translate(px, py); g.rotate(-open * 9 * DEG);
  g.fillStyle = '#8b9099'; g.fillRect(-26 * u, -2.2 * u, 56 * u, 3.4 * u);
  g.fillStyle = '#e0b04a'; g.beginPath(); g.arc(29 * u, 2 * u, 1.8 * u, 0, TAU); g.fill();
  g.restore();
  // fixed contact and lamp
  g.fillStyle = '#6b7078'; g.fillRect(...P(73, 30), 3 * u, 26 * u);
  g.fillStyle = '#e0b04a'; g.beginPath(); g.arc(...P(74.5, 29.5), 1.8 * u, 0, TAU); g.fill();
  const on = 1 - open;
  const [lx, ly] = P(86, 22);
  if (on > 0.05) { const gl = g.createRadialGradient(lx, ly, 0, lx, ly, 12 * u); gl.addColorStop(0, `rgba(255,200,90,${0.7 * on})`); gl.addColorStop(1, 'rgba(255,200,90,0)'); g.fillStyle = gl; g.beginPath(); g.arc(lx, ly, 12 * u, 0, TAU); g.fill(); }
  g.fillStyle = on > 0.5 ? '#ffd27a' : '#5a4a36'; g.beginPath(); g.arc(lx, ly, 4 * u, 0, TAU); g.fill();
  g.strokeStyle = 'rgba(40,30,20,0.7)'; g.lineWidth = u * 0.8; g.beginPath(); g.moveTo(...P(76, 40)); g.lineTo(...P(86, 40)); g.lineTo(lx, ly + 4 * u); g.stroke();
  g.restore();
}

function annotation(g, o, a, t) {
  const al = annAlpha(a, t); if (al <= 0 || t < a.t - 0.2) return;
  g.save(); g.globalAlpha *= al;
  if (a.do === 'circle') {
    const [x0, y0, x1, y1] = localRect(o, a.rect), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const rx = (x1 - x0) / 2 * 1.28 + 14, ry = (y1 - y0) / 2 * 1.38 + 14;
    const p = smooth((t - a.t + 0.12) / 0.55), R = rng(hash(a.rect + a.t.toFixed(2)));
    const j = [R(), R(), R()];
    g.strokeStyle = C.red; g.lineCap = 'round'; g.lineWidth = clamp(Math.min(rx, ry) * 0.075, 7, 20);
    g.shadowColor = 'rgba(207,58,44,0.35)'; g.shadowBlur = 8;
    g.beginPath();
    const turns = 1.12, steps = 90, a0 = -1.9 + j[0] * 0.4;
    for (let k = 0; k <= steps * p; k++) {
      const u = k / steps, ang = a0 + u * turns * TAU, wob = 1 + 0.05 * Math.sin(u * 9 + j[1] * 6) + 0.06 * u;
      const x = cx + Math.cos(ang) * rx * wob, y = cy + Math.sin(ang) * ry * wob * (1 + 0.04 * j[2]);
      k ? g.lineTo(x, y) : g.moveTo(x, y);
    }
    g.stroke();
  } else if (a.do === 'underline') {
    const [x0, , x1, y1] = localRect(o, a.rect), p = clamp((t - a.t + 0.05) / Math.max(0.4, a.t2 - a.t), 0, 1);
    g.strokeStyle = C.red; g.lineCap = 'round'; g.lineWidth = 12; g.beginPath();
    for (let k = 0; k <= 40 * p; k++) { const x = lerp(x0, x1, k / 40), y = y1 + 8 + Math.sin(k * 0.7) * 3 + k * 0.15; k ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.stroke();
  } else if (a.do === 'highlight') {
    const [x0, y0, x1, y1] = localRect(o, a.rect), p = clamp((t - a.t + 0.05) / Math.max(0.4, a.t2 - a.t), 0, 1);
    g.globalCompositeOperation = 'multiply'; g.fillStyle = C.hl;
    g.fillRect(x0, y0 + (y1 - y0) * 0.12, (x1 - x0) * p, (y1 - y0) * 0.8);
  } else if (a.do === 'stamp') {
    const p = (t - a.t) / 0.13; if (p < 0) { g.restore(); return; }
    const s = p < 1 ? lerp(1.7, 1, easeIn(p)) : 1 + 0.03 * Math.exp(-(t - a.t - 0.13) * 12) * Math.sin((t - a.t) * 40);
    const x = o.img.x + a.u * o.img.w, y = o.img.y + a.v * o.img.h, fs = a.size * o.img.w;
    g.translate(x, y); g.rotate(a.rot * DEG); g.scale(s, s); g.globalAlpha *= clamp(p * 2, 0, 1) * 0.9;
    g.font = `400 ${fs}px Anton`; g.textAlign = 'center'; g.textBaseline = 'middle';
    const tw = g.measureText(a.text).width;
    g.strokeStyle = C.red; g.lineWidth = fs * 0.08; rr(g, -tw / 2 - fs * 0.3, -fs * 0.7, tw + fs * 0.6, fs * 1.4, fs * 0.12); g.stroke();
    g.fillStyle = C.red; g.fillText(a.text, 0, fs * 0.04);
  } else if (a.do === 'mark') {
    const p = backOut((t - a.t + 0.05) / 0.3); if (t < a.t - 0.05) { g.restore(); return; }
    const x = o.img.x + a.u * o.img.w, y = o.img.y + a.v * o.img.h, fs = a.size * o.img.w;
    g.translate(x, y); g.rotate(8 * DEG); g.scale(p, p);
    g.fillStyle = C.red; g.font = `700 ${fs * 1.6}px Caveat`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(a.text, 0, 0);
  }
  g.restore();
}
function drawThreads(g, t) {
  for (const a of ANN) {
    if (a.do !== 'thread' || t < a.t - 0.1) continue;
    const al = annAlpha(a, t); if (al <= 0) continue;
    const A = byId(a.item), B = byId(a.to);
    const pa = toWorld(A, -A.w * 0.38, -A.h * 0.42);
    const [x0, y0, x1, y1] = localRect(B, a.rect), pb = toWorld(B, (x0 + x1) / 2, y0 - 30);
    const p = smooth((t - a.t + 0.1) / 0.8);
    const mx = (pa[0] + pb[0]) / 2, my = (pa[1] + pb[1]) / 2 + 160;
    g.save(); g.globalAlpha = al; g.strokeStyle = C.red; g.lineWidth = 16; g.lineCap = 'round';
    g.shadowColor = 'rgba(0,0,0,0.5)'; g.shadowBlur = 14; g.shadowOffsetY = 10;
    g.beginPath();
    for (let k = 0; k <= 60 * p; k++) { const u = k / 60, x = (1 - u) * (1 - u) * pa[0] + 2 * u * (1 - u) * mx + u * u * pb[0], y = (1 - u) * (1 - u) * pa[1] + 2 * u * (1 - u) * my + u * u * pb[1]; k ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.stroke(); g.shadowColor = 'transparent';
    for (const [pt, show] of [[pa, true], [pb, p >= 1]]) if (show) { g.fillStyle = '#e04434'; g.beginPath(); g.arc(pt[0], pt[1], 22, 0, TAU); g.fill(); g.fillStyle = 'rgba(255,255,255,0.5)'; g.beginPath(); g.arc(pt[0] - 6, pt[1] - 6, 7, 0, TAU); g.fill(); }
    g.restore();
  }
}

function drawScene(g, t) {
  const cam = camAt(t), hh = handheld(t), sk = shakeAt(t), z = Math.exp(cam.lz);
  g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = C.desk; g.fillRect(0, 0, W, H);
  g.translate(W / 2 + hh.x + sk.x, H / 2 + hh.y + sk.y); g.rotate(cam.r + hh.r); g.scale(z * BASE, z * BASE); g.translate(-cam.x, -cam.y);
  drawDesk(g, cam, t);
  const D = dimStrength(t);
  for (const o of ITEMS) drawItem(g, o, t, D * (1 - heroness(o.id, t)));
  drawThreads(g, t);
  g.setTransform(1, 0, 0, 1, 0, 0);
}

// ───────────────────────── post ─────────────────────────
function buildPost() {
  glowA = mk(W / 6, H / 6); glowB = mk(W / 6, H / 6);
  const R = rng(99);
  for (let k = 0; k < 4; k++) {
    const c = mk(W / 2, H / 2), g = c.getContext('2d'), id = g.createImageData(c.width, c.height);
    for (let i = 0; i < id.data.length; i += 4) { const v = 128 + (R() + R() + R() - 1.5) * 120; id.data[i] = id.data[i + 1] = id.data[i + 2] = v; id.data[i + 3] = 255; }
    g.putImageData(id, 0, 0); grain.push(c);
  }
  vignette = mk(W, H); const g = vignette.getContext('2d');
  const r = Math.hypot(W, H) / 2, vg = g.createRadialGradient(W / 2, H / 2, r * 0.42, W / 2, H / 2, r * 1.02);
  vg.addColorStop(0, 'rgba(0,0,0,0)'); vg.addColorStop(0.7, 'rgba(0,0,0,0.32)'); vg.addColorStop(1, 'rgba(0,0,0,0.78)');
  g.fillStyle = vg; g.fillRect(0, 0, W, H);
}
function post(t, f) {
  // bloom
  const a = glowA.getContext('2d'), b = glowB.getContext('2d');
  a.drawImage(cv, 0, 0, glowA.width, glowA.height);
  b.filter = 'blur(5px) brightness(1.05)'; b.clearRect(0, 0, glowB.width, glowB.height); b.drawImage(glowA, 0, 0); b.filter = 'none';
  ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.globalAlpha = 0.2; ctx.drawImage(glowB, 0, 0, W, H); ctx.restore();
  // grade: warm highlights, cool deep shadows
  ctx.save(); ctx.globalCompositeOperation = 'soft-light'; ctx.fillStyle = 'rgba(255,176,104,0.16)'; ctx.fillRect(0, 0, W, H); ctx.restore();
  ctx.drawImage(vignette, 0, 0);
  overlays(t);
  // grain
  const gc = grain[f % grain.length], R = rng(f * 7919 + 13), ox = -R() * 40, oy = -R() * 40;
  ctx.save(); ctx.globalCompositeOperation = 'overlay'; ctx.globalAlpha = 0.085; ctx.drawImage(gc, ox, oy, W + 40, H + 40); ctx.restore();
}
function overlays(t) {
  const O = S.overlay || {};
  if (O.label) {
    const p = 1 - smooth((t - O.labelUntil) / 0.4);  // on screen from the first frame: it is part of the hook
    if (p > 0) {
      ctx.save(); ctx.globalAlpha = p; const fs = 60 * BASE;
      ctx.font = `400 ${fs}px Anton`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      const tw = ctx.measureText(O.label).width, y = H * 0.085 - (1 - p) * 20 * BASE;
      rr(ctx, W / 2 - tw / 2 - fs * 0.6, y - fs * 0.72, tw + fs * 1.2, fs * 1.44, fs * 0.72); ctx.fillStyle = 'rgba(207,58,44,0.95)'; ctx.fill();
      ctx.fillStyle = '#fff'; ctx.fillText(O.label, W / 2, y + fs * 0.04); ctx.restore();
    }
  }
  if (O.end) {
    const p = smooth((t - O.endFrom) / 0.5);
    if (p > 0) {
      ctx.save(); ctx.globalAlpha = p;
      const gr = ctx.createLinearGradient(0, H * 0.55, 0, H); gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(1, 'rgba(0,0,0,0.85)');
      ctx.fillStyle = gr; ctx.fillRect(0, H * 0.55, W, H * 0.45);
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = '#f4ede0';
      const big = (H > W ? 86 : 96) * BASE;
      const lines = fitFont(ctx, O.end, 'Anton', W * 0.86, big * 2.3, 2);
      const fs = parseFloat(ctx.font.match(/(\d+(\.\d+)?)px/)[1]);
      const y0 = H * (H > W ? 0.78 : 0.8) - (lines.length - 1) * fs * 0.55 + (1 - p) * 30 * BASE;
      lines.forEach((ln, i) => ctx.fillText(ln, W / 2, y0 + i * fs * 1.08));
      if (O.endSmall) { ctx.fillStyle = C.amber; ctx.font = `600 ${34 * BASE}px Poppins`; ctx.fillText(O.endSmall, W / 2, y0 + lines.length * fs * 1.08 - fs * 0.25); }
      ctx.restore();
    }
  }
}

// ───────────────────────── frame ─────────────────────────
window.renderFrame = function (f) {
  const t = (S.t0 || 0) + f / S.fps;
  // motion blur: average sub-frames across a 180-degree shutter when the camera moves fast
  const dt = 1 / S.fps, c0 = camAt(t - dt / 2), c1 = camAt(t + dt / 2);
  const z = Math.exp((c0.lz + c1.lz) / 2) * BASE;
  const disp = Math.hypot(c1.x - c0.x, c1.y - c0.y) * z + Math.abs(c1.lz - c0.lz) * Math.hypot(W, H) * 0.5 + Math.abs(c1.r - c0.r) * W * 0.5;
  const n = clamp(Math.ceil(disp / 7), 1, 7);
  if (n === 1) drawScene(ctx, t);
  else {
    for (let k = 0; k < n; k++) {
      const tk = t + ((k + 0.5) / n - 0.5) * dt * 0.5;
      drawScene(sctx, tk);
      ctx.globalAlpha = 1 / (k + 1); ctx.drawImage(sc, 0, 0); ctx.globalAlpha = 1;
    }
  }
  post(t, f);
  return n;
};
window.cameraAt = t => camAt(t);
boot().catch(e => { window.err = String(e && e.stack || e); });
