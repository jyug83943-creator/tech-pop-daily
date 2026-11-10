// Scene props for Tech Pop Tales. Each draws standing on (x, y) at scale s; f animates flames, hands and glows.
const INK = '#241726';
export const PROPS = ['clock', 'lantern', 'chest', 'bread', 'books', 'campfire', 'signpost', 'table', 'gift', 'computer',
  'phone', 'bench', 'rock', 'flowerpot', 'coins', 'lamp', 'tree', 'crate', 'robotarm', 'cake'];
const R = (g, x, y, w, h, fill, lw = 7, r = 0) => { g.beginPath(); g.roundRect(x, y, w, h, r); if (fill) { g.fillStyle = fill; g.fill(); } if (lw) { g.lineWidth = lw; g.strokeStyle = INK; g.stroke(); } };
const E = (g, x, y, rx, ry, fill, lw = 7) => { g.beginPath(); g.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2); if (fill) { g.fillStyle = fill; g.fill(); } if (lw) { g.lineWidth = lw; g.strokeStyle = INK; g.stroke(); } };
const L = (g, pts, w, col = INK) => { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.lineWidth = w; g.strokeStyle = col; g.lineCap = 'round'; g.lineJoin = 'round'; g.stroke(); };
const glow = (g, x, y, r, col, a) => { const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, `rgba(${col},${a})`); gr.addColorStop(1, `rgba(${col},0)`); g.fillStyle = gr; g.fillRect(x - r, y - r, r * 2, r * 2); };

export function drawProp(g, kind, x, y, s, f, label = '') {
  g.save(); g.translate(x, y); g.scale(s, s); g.lineJoin = 'round';
  switch (kind) {
    case 'clock': R(g, -18, -520, 36, 520, '#5a3a24'); E(g, 0, -600, 120, 120, '#f4ecd6', 10); E(g, 0, -600, 96, 96, null, 4);
      for (let i = 0; i < 12; i++) { const a = i / 12 * Math.PI * 2; L(g, [[Math.sin(a) * 82, -600 - Math.cos(a) * 82], [Math.sin(a) * 94, -600 - Math.cos(a) * 94]], 6); }
      { const m = f * .02, h = f * .02 / 12; L(g, [[0, -600], [Math.sin(h) * 50, -600 - Math.cos(h) * 50]], 12); L(g, [[0, -600], [Math.sin(m) * 80, -600 - Math.cos(m) * 80]], 7, '#c9482f'); E(g, 0, -600, 10, 10, INK, 0); } break;
    case 'lantern': { const fl = .75 + .25 * Math.sin(f * .3) * Math.sin(f * .17); glow(g, 0, -90, 220, '255,210,120', .55 * fl); R(g, -40, -150, 80, 110, 'rgba(255,214,120,.85)', 7, 10); R(g, -50, -165, 100, 20, '#3a2a1c'); R(g, -50, -42, 100, 20, '#3a2a1c'); L(g, [[-26, -165], [0, -205], [26, -165]], 6); E(g, 0, -95, 12, 22 * fl, '#fff1a8', 0); break; }
    case 'chest': R(g, -110, -120, 220, 120, '#8a5a34', 8, 8); g.beginPath(); g.moveTo(-110, -120); g.quadraticCurveTo(0, -210, 110, -120); g.closePath(); g.fillStyle = '#9c6a3e'; g.fill(); g.lineWidth = 8; g.strokeStyle = INK; g.stroke();
      R(g, -14, -140, 28, 40, '#e0b45a', 6); for (const gx of [-90, 90]) R(g, gx - 8, -160, 16, 160, '#e0b45a', 5);
      for (let i = 0; i < 5; i++) { const a = Math.max(0, Math.sin(f * .1 + i * 1.3)); g.fillStyle = `rgba(255,240,150,${a})`; g.beginPath(); g.arc(-70 + i * 35, -180 - (i % 2) * 30, 6 + 6 * a, 0, 7); g.fill(); } break;
    case 'bread': R(g, -130, -150, 260, 20, '#7a4a2a'); R(g, -110, -130, 16, 130, '#5a3a24', 6); R(g, 94, -130, 16, 130, '#5a3a24', 6);
      for (let i = 0; i < 4; i++) { E(g, -80 + i * 54, -175, 34, 24, '#d99a4a', 6); L(g, [[-92 + i * 54, -182], [-72 + i * 54, -170]], 4, '#a8682a'); } break;
    case 'books': ['#c9482f', '#3f7ac0', '#e0b45a', '#4f9a5a'].forEach((c, i) => R(g, -80 + (i % 2) * 10, -40 - i * 36, 160 - i * 10, 34, c, 6, 4)); break;
    case 'campfire': { const t = f * .25; glow(g, 0, -70, 260, '255,150,60', .5 + .1 * Math.sin(t));
      for (const [dx, a] of [[-50, .4], [50, -.4]]) { g.save(); g.rotate(a); R(g, dx - 80, -20, 160, 26, '#6b4426', 6, 10); g.restore(); }
      for (const [col, h, w] of [['#ff6a2a', 150, 60], ['#ffb52a', 105, 40], ['#fff1a8', 55, 20]]) { g.beginPath(); g.moveTo(-w, -10); g.quadraticCurveTo(-w * .8 + Math.sin(t) * 10, -h * .6, Math.sin(t * 1.3) * 12, -h - Math.sin(t * 2) * 12); g.quadraticCurveTo(w * .8 + Math.cos(t) * 10, -h * .6, w, -10); g.closePath(); g.fillStyle = col; g.fill(); } break; }
    case 'signpost': R(g, -12, -320, 24, 320, '#6b4426'); g.beginPath(); g.moveTo(-150, -310); g.lineTo(130, -310); g.lineTo(170, -265); g.lineTo(130, -220); g.lineTo(-150, -220); g.closePath(); g.fillStyle = '#c99a5a'; g.fill(); g.lineWidth = 7; g.strokeStyle = INK; g.stroke();
      if (label) { g.fillStyle = INK; g.font = '800 44px FilmBold'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(label.slice(0, 10).toUpperCase(), 0, -264); } break;
    case 'table': R(g, -170, -190, 340, 26, '#9c6a3e'); R(g, -150, -164, 20, 164, '#7a4a2a', 6); R(g, 130, -164, 20, 164, '#7a4a2a', 6); break;
    case 'gift': R(g, -80, -150, 160, 150, '#e5493f', 7, 6); R(g, -14, -150, 28, 150, '#ffe259', 5); R(g, -90, -170, 180, 34, '#ff6d63', 7, 6);
      E(g, -30, -190, 30, 18, '#ffe259', 6); E(g, 30, -190, 30, 18, '#ffe259', 6); break;
    case 'computer': R(g, -150, -330, 300, 210, '#2a3346', 8, 18); R(g, -126, -308, 252, 166, '#0f2236', 0, 8);
      for (let i = 0; i < 6; i++) { const w = 40 + ((i * 53 + Math.floor(f / 8) * 17) % 150); g.fillStyle = ['#5ff3ff', '#ffe259', '#7dff9a'][i % 3]; g.fillRect(-110, -292 + i * 24, w, 10); }
      if (Math.floor(f / 15) % 2) { g.fillStyle = '#ffffff'; g.fillRect(-110 + 160, -292 + 5 * 24, 12, 14); } R(g, -24, -120, 48, 80, '#3a4256', 6); R(g, -100, -44, 200, 22, '#3a4256', 6, 8);
      glow(g, 0, -225, 260, '95,243,255', .14); break;
    case 'phone': R(g, -90, -360, 180, 340, '#1d2333', 9, 30); R(g, -74, -330, 148, 270, '#2a5c8a', 0, 12);
      for (let i = 0; i < 3; i++) { const a = (f * .02 + i * .33) % 1; R(g, -60, -310 + i * 80 + (1 - a) * 6, 120, 60, `rgba(255,255,255,${.25 + .5 * a})`, 0, 12); }
      E(g, 0, -40, 12, 12, '#3a4256', 4); break;
    case 'bench': R(g, -190, -120, 380, 24, '#9c6a3e'); R(g, -190, -200, 380, 20, '#9c6a3e'); for (const bx of [-160, 140]) R(g, bx, -200, 20, 200, '#5a3a24', 6); break;
    case 'rock': g.beginPath(); g.moveTo(-140, 0); g.quadraticCurveTo(-150, -110, -40, -130); g.quadraticCurveTo(80, -150, 130, -60); g.quadraticCurveTo(160, -10, 140, 0); g.closePath(); g.fillStyle = '#8d8a92'; g.fill(); g.lineWidth = 8; g.strokeStyle = INK; g.stroke(); L(g, [[-60, -90], [-20, -100]], 6, '#b5b2ba'); break;
    case 'flowerpot': R(g, -60, -110, 120, 110, '#c96a3e', 7, 8); for (let i = 0; i < 3; i++) { const sw = Math.sin(f * .05 + i) * 6, px = -40 + i * 40; L(g, [[px, -110], [px + sw, -230 - i * 20]], 7, '#3c8f4c'); E(g, px + sw, -240 - i * 20, 26, 26, ['#ff6d9a', '#ffe259', '#b58aff'][i], 6); E(g, px + sw, -240 - i * 20, 9, 9, '#fff3c4', 0); } break;
    case 'coins': for (let i = 0; i < 9; i++) { const cx = -90 + (i % 5) * 45 + (i > 4 ? 22 : 0), cy = -22 - (i > 4 ? 30 : 0); E(g, cx, cy, 26, 14, '#f2c94c', 6); } { const a = Math.max(0, Math.sin(f * .12)); g.fillStyle = `rgba(255,255,255,${a})`; g.beginPath(); g.arc(30, -70, 8 * a + 2, 0, 7); g.fill(); } break;
    case 'lamp': R(g, -10, -420, 20, 420, '#2d2a38'); E(g, 0, -440, 34, 34, '#ffe28a', 7); glow(g, 0, -440, 260, '255,226,138', .4); break;
    case 'tree': R(g, -24, -260, 48, 260, '#6b4426'); for (const [dx, dy, r] of [[0, -380, 130], [-100, -310, 100], [100, -310, 100], [0, -270, 110]]) E(g, dx, dy, r, r, '#3f9a52', 0); E(g, 0, -340, 190, 170, null, 0); break;
    case 'crate': R(g, -100, -200, 200, 200, '#b58650', 8); L(g, [[-100, -200], [100, 0]], 7); L(g, [[100, -200], [-100, 0]], 7); R(g, -100, -200, 200, 200, null, 8); break;
    case 'robotarm': { const a = Math.sin(f * .05) * .5; R(g, -90, -60, 180, 60, '#5f6f86'); g.translate(0, -60); g.rotate(a); R(g, -22, -240, 44, 240, '#ffb52a', 7, 12); g.translate(0, -240); g.rotate(-a * 1.6); E(g, 0, 0, 30, 30, '#5f6f86'); R(g, -18, -180, 36, 180, '#ffb52a', 7, 12); L(g, [[-26, -190], [-40, -230]], 12); L(g, [[26, -190], [40, -230]], 12); break; }
    case 'cake': R(g, -120, -120, 240, 120, '#ffd1e0', 8, 14); R(g, -90, -200, 180, 80, '#fff1f6', 8, 12); for (let i = 0; i < 3; i++) { R(g, -50 + i * 40, -250, 14, 50, ['#5ff3ff', '#ffe259', '#ff6d9a'][i], 5); E(g, -43 + i * 40, -262 - Math.sin(f * .3 + i) * 3, 8, 13, '#ffb52a', 0); } break;
  }
  g.restore();
}
