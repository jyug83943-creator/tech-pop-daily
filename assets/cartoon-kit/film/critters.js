// Non-human cast for Tech Pop Tales: animals and a robot drawn in the same ink-outline style as the
// kit's Pen characters. Card space matches romanFront: 600x1000 canvas, centre x=300, feet on y=975.
const INK = '#241726';
export const SPECIES = {
  cat: { fur: '#f0a24a', belly: '#fde3c0', head: 1, w: 1, ears: 'cat', tail: 'cat', muzzle: true, whiskers: true },
  fox: { fur: '#e8732f', belly: '#fff3e6', head: 1, w: .95, ears: 'fox', tail: 'fox', muzzle: true, whiskers: true },
  bear: { fur: '#8a5a3b', belly: '#d9b48a', head: 1.08, w: 1.22, ears: 'bear', tail: 'puff', muzzle: true },
  rabbit: { fur: '#ece6dc', belly: '#ffffff', head: .96, w: .92, ears: 'rabbit', tail: 'puff', muzzle: true, whiskers: true },
  dog: { fur: '#c9925a', belly: '#f4dfc2', head: 1.02, w: 1.02, ears: 'dog', tail: 'dog', muzzle: true },
  mouse: { fur: '#a9a3b5', belly: '#efe9f2', head: .95, w: .9, ears: 'mouse', tail: 'mouse', muzzle: true, whiskers: true },
  owl: { fur: '#8b6b4a', belly: '#f1dcb8', head: 1.1, w: 1.15, ears: 'owl', tail: 'none', owl: true },
  pig: { fur: '#f7a8b8', belly: '#ffd3dc', head: 1.05, w: 1.15, ears: 'pig', tail: 'puff', muzzle: false, snout: true },
  panda: { fur: '#f4f1ea', belly: '#ffffff', head: 1.08, w: 1.2, ears: 'panda', tail: 'puff', muzzle: true, patches: true },
  frog: { fur: '#5cb85c', belly: '#d9f2b8', head: 1.06, w: 1.0, ears: 'none', tail: 'none', muzzle: false, frog: true },
  robot: { fur: '#9fb4c8', belly: '#2a3550', head: 1, w: 1.05, ears: 'none', tail: 'none', robot: true },
};
const FACE = { neutral: ['lid', 'dash', [0, -1]], stern: ['lid', 'frown', [4, -3]], grin: ['happy', 'grin', [-3, -3]], laugh: ['squeeze', 'laugh', [-4, -4]],
  whistle: ['dash', 'o', [-2, -4]], nervous: ['small', 'wave', [-3, 3]], shock: ['shock', 'O', [-7, -6]], relief: ['happy', 'smileWide', [-2, 1]],
  relief_open: ['happy', 'grin', [-2, 1]], dazed: ['spiral', 'wave', [-3, 2]], pained: ['squeeze', 'teeth', [-3, 3]], smile: ['dot', 'smirk', [0, -1]],
  smile_closed: ['happy', 'smile', [0, -1]], lick: ['dot', 'smile', [0, -1]] };
const ARMS = { // [elbow, hand] offsets from the shoulder for the right arm (x mirrors for the left)
  hang: [[18, 78], [24, 150]], hip: [[72, 58], [36, 128]], wave: [[78, -26], [96, -138]], up: [[48, -76], [58, -176]],
  point: [[84, -8], [176, -34]], thumb: [[72, 44], [130, -8]], belly: [[42, 84], [-34, 118]], cross: [[34, 72], [-64, 58]],
  shield: [[30, 82], [-18, 108]], lift: [[60, -62], [18, -182]], reach: [[90, -30], [180, -90]] };

const ell = (g, x, y, rx, ry, fill, lw = 8, rot = 0) => { g.beginPath(); g.ellipse(x, y, Math.max(1, rx), Math.max(1, ry), rot, 0, Math.PI * 2); if (fill) { g.fillStyle = fill; g.fill(); } if (lw) { g.lineWidth = lw; g.strokeStyle = INK; g.stroke(); } };
const poly = (g, pts, fill, lw = 8) => { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } if (lw) { g.lineWidth = lw; g.strokeStyle = INK; g.stroke(); } };
const line = (g, pts, w, col = INK, cap = 'round') => { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.lineWidth = w; g.strokeStyle = col; g.lineCap = cap; g.lineJoin = 'round'; g.stroke(); };
const limb = (g, pts, w, col) => { line(g, pts, w + 10, INK); line(g, pts, w, col); };
const curve = (g, a, c, b, w, col) => { const pts = []; for (let i = 0; i <= 12; i++) { const t = i / 12; pts.push([(1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1]]); } limb(g, pts, w, col); return pts; };
const shade = (hex, k) => { const h = hex.replace('#', ''); return '#' + [0, 2, 4].map(i => Math.max(0, Math.min(255, Math.round(parseInt(h.slice(i, i + 2), 16) * k))).toString(16).padStart(2, '0')).join(''); };

function eye(g, kind, x, y, u, side, look, col = INK, robot = false) {
  const lx = x + look * 5 * u;
  g.fillStyle = col; g.strokeStyle = col;
  switch (kind) {
    case 'dot': ell(g, lx, y, 7 * u, 10 * u, col, 0); if (!robot) ell(g, lx - 2 * u, y - 4 * u, 2.4 * u, 2.4 * u, '#ffffff', 0); break;
    case 'small': ell(g, lx, y, 5 * u, 7 * u, col, 0); break;
    case 'lid': g.beginPath(); g.ellipse(lx, y + u, 7.5 * u, 8 * u, 0, 0, Math.PI); g.fill(); line(g, [[x - 11 * u, y + u], [x + 11 * u, y + u]], 3.4 * u, col); break;
    case 'happy': line(g, [[x - 10 * u, y + 4 * u], [x, y - 6 * u], [x + 10 * u, y + 4 * u]], 4 * u, col); break;
    case 'squeeze': line(g, [[x - 9 * u * side, y - 7 * u], [x + 8 * u * side, y], [x - 9 * u * side, y + 7 * u]], 4 * u, col); break;
    case 'shock': ell(g, x, y, 13 * u, 15 * u, robot ? 'rgba(0,0,0,0)' : '#ffffff', robot ? 3 * u : 3 * u); if (robot) { g.strokeStyle = col; g.stroke(); } ell(g, lx, y, 4.5 * u, 4.5 * u, col, 0); break;
    case 'spiral': { const pts = []; for (let i = 0; i < 30; i++) { const a = i * .55, r = i * .45 * u; pts.push([x + Math.cos(a) * r, y + Math.sin(a) * r]); } line(g, pts, 2.6 * u, col); break; }
    default: line(g, [[x - 10 * u, y], [x + 10 * u, y]], 3.6 * u, col);
  }
}
function mouth(g, kind, x, y, u, col = INK, robot = false) {
  const dark = robot ? 'rgba(0,0,0,0)' : '#6a1e2c', w = robot ? 3.4 * u : 3.2 * u;
  const filled = (pts) => { poly(g, pts, dark, 0); line(g, [...pts, pts[0]], w, col); };
  switch (kind) {
    case 'smile': line(g, [[x - 14 * u, y - 3 * u], [x, y + 6 * u], [x + 14 * u, y - 3 * u]], w, col); break;
    case 'smirk': line(g, [[x - 12 * u, y], [x + 2 * u, y + 5 * u], [x + 14 * u, y - 4 * u]], w, col); break;
    case 'smileWide': line(g, [[x - 20 * u, y - 5 * u], [x, y + 8 * u], [x + 20 * u, y - 5 * u]], w, col); break;
    case 'grin': filled([[x - 18 * u, y - 4 * u], [x + 18 * u, y - 4 * u], [x + 10 * u, y + 12 * u], [x - 10 * u, y + 12 * u]]); if (!robot) ell(g, x, y + 8 * u, 7 * u, 4 * u, '#ff7d93', 0); break;
    case 'laugh': filled([[x - 22 * u, y - 6 * u], [x + 22 * u, y - 6 * u], [x + 12 * u, y + 18 * u], [x - 12 * u, y + 18 * u]]); if (!robot) ell(g, x, y + 12 * u, 9 * u, 5 * u, '#ff7d93', 0); break;
    case 'o': ell(g, x, y + 2 * u, 5 * u, 6 * u, dark, w); if (robot) { g.strokeStyle = col; g.stroke(); } break;
    case 'O': ell(g, x, y + 4 * u, 9 * u, 12 * u, dark, w); if (robot) { g.strokeStyle = col; g.stroke(); } break;
    case 'frown': line(g, [[x - 13 * u, y + 5 * u], [x, y - 3 * u], [x + 13 * u, y + 5 * u]], w, col); break;
    case 'wave': line(g, [[x - 15 * u, y + 2 * u], [x - 7 * u, y - 3 * u], [x, y + 2 * u], [x + 7 * u, y - 3 * u], [x + 15 * u, y + 2 * u]], w, col); break;
    case 'teeth': poly(g, [[x - 15 * u, y - 5 * u], [x + 15 * u, y - 5 * u], [x + 15 * u, y + 7 * u], [x - 15 * u, y + 7 * u]], robot ? null : '#ffffff', w); line(g, [[x - 15 * u, y + u], [x + 15 * u, y + u]], 1.6 * u, col); break;
    default: line(g, [[x - 12 * u, y], [x + 12 * u, y]], w, col);
  }
}
function face(g, expr, blink, cx, cy, u, look, opts = {}) {
  const F = FACE[expr] || FACE.neutral; let [ek, mk, brow] = F;
  if (blink >= 1 && !['happy', 'squeeze', 'spiral'].includes(ek)) ek = 'dash'; else if (blink > 0 && ['dot', 'small', 'shock'].includes(ek)) ek = 'lid';
  const col = opts.col || INK, gap = (opts.gap || 38) * u, ey = cy + (opts.eyeY || -14) * u, s = opts.eyeScale || 1;
  for (const side of [-1, 1]) {
    eye(g, ek, cx + side * gap, ey, u * s, side, look, col, opts.robot);
    if (!opts.noBrows) { const x0 = cx + side * (gap - 12 * u * s), x1 = cx + side * (gap + 12 * u * s), by = ey - 22 * u * s; line(g, [[x0, by + brow[0] * u], [x1, by + brow[1] * u]], 3.4 * u, col); }
  }
  if (!opts.noMouth) mouth(g, mk, cx, cy + (opts.mouthY || 40) * u, u, col, opts.robot);
  return mk;
}

function ears(g, P, fur, inner, cx, cy, r, tilt) {
  const k = r / 112;
  const tri = (side, h, w, tip) => { const bx = cx + side * 62 * k, by = cy - 70 * k; const pts = [[bx - w * k, by + 10 * k], [bx + side * 18 * k, by - h * k], [bx + w * k, by + 22 * k]]; poly(g, pts, fur);
    poly(g, [[bx - w * .5 * k, by + 8 * k], [bx + side * 14 * k, by - h * .62 * k], [bx + w * .5 * k, by + 16 * k]], tip || inner, 0); };
  switch (P.ears) {
    case 'cat': tri(-1, 92, 38); tri(1, 92, 38); break;
    case 'fox': tri(-1, 128, 42, '#3a2a2a'); tri(1, 128, 42, '#3a2a2a'); break;
    case 'bear': for (const s of [-1, 1]) { ell(g, cx + s * 82 * k, cy - 78 * k, 34 * k, 34 * k, fur); ell(g, cx + s * 82 * k, cy - 78 * k, 17 * k, 17 * k, inner, 0); } break;
    case 'mouse': for (const s of [-1, 1]) { ell(g, cx + s * 92 * k, cy - 78 * k, 54 * k, 54 * k, fur); ell(g, cx + s * 92 * k, cy - 78 * k, 32 * k, 32 * k, '#ffb3c6', 0); } break;
    case 'rabbit': for (const s of [-1, 1]) { const a = s * (.12 + tilt * .01); ell(g, cx + s * 44 * k, cy - 178 * k, 28 * k, 92 * k, fur, 8, a); ell(g, cx + s * 44 * k, cy - 172 * k, 13 * k, 66 * k, '#ffb3c6', 0, a); } break;
    case 'pig': for (const s of [-1, 1]) poly(g, [[cx + s * 50 * k, cy - 80 * k], [cx + s * 104 * k, cy - 112 * k], [cx + s * 96 * k, cy - 40 * k]], shade(fur, .92));  break;
    case 'panda': for (const s of [-1, 1]) ell(g, cx + s * 82 * k, cy - 78 * k, 34 * k, 34 * k, '#2a2430'); break;
    case 'owl': for (const s of [-1, 1]) poly(g, [[cx + s * 50 * k, cy - 92 * k], [cx + s * 96 * k, cy - 150 * k], [cx + s * 92 * k, cy - 70 * k]], shade(fur, .8)); break;
  }
}
function dogEars(g, fur, cx, cy, r, f) { const k = r / 112; for (const s of [-1, 1]) ell(g, cx + s * 104 * k, cy + 6 * k + Math.sin(f * .2 + s) * 2, 30 * k, 66 * k, shade(fur, .72), 8, s * -.25); }
function tail(g, P, fur, belly, f, sole) {
  const sway = Math.sin(f * .09) * 18, x = 300, y = sole - 190;
  switch (P.tail) {
    case 'cat': curve(g, [x + 70, y + 40], [x + 210, y + 10 + sway], [x + 170, y - 150 + sway], 26, fur); break;
    case 'mouse': curve(g, [x + 70, y + 60], [x + 230, y + 120], [x + 210, y - 40 + sway], 10, '#ffb3c6'); break;
    case 'dog': curve(g, [x + 80, y + 20], [x + 160, y - 10], [x + 150 + Math.sin(f * .45) * 40, y - 110], 24, fur); break;
    case 'fox': { const a = -.6 + Math.sin(f * .07) * .12; ell(g, x + 150, y - 40, 62, 130, fur, 8, a); ell(g, x + 150 + Math.sin(a) * 92, y - 40 - Math.cos(a) * 92, 36, 44, '#fff7ee', 0, a); break; }
    case 'puff': ell(g, x + 92, y + 60, 34, 32, belly); break;
  }
}

export function critterHeadY(species) { return species === 'robot' ? 470 : species === 'owl' ? 560 : 500; }

/** Draw one non-human character on a cleared 600x1000 card. o: expr, blink, L, R, bob, tilt, headTilt, step, look, f */
export function drawCritter(g, c, o) {
  const P = SPECIES[c.species] || SPECIES.cat, O = c.outfit || {}, f = o.f || 0;
  const fur = O.fur || P.fur, belly = O.belly || P.belly, vest = O.tunic, inner = '#ffb3c6';
  const sole = 975, lift = (o.bob || 0) * 900, cx = 300, w = P.w;
  const hip = 852 - lift, bodyY = 728 - lift, headY = critterHeadY(c.species) - lift, r = 112 * P.head, shoulderY = 662 - lift;
  g.lineJoin = 'round'; g.lineCap = 'round';
  tail(g, P, fur, belly, f, sole);
  // legs, with a step cycle while walking
  for (const side of [-1, 1]) {
    const up = o.step ? Math.max(0, Math.sin(Math.PI * 2 * (o.step + (side > 0 ? .5 : 0)))) * 34 : 0;
    const hx = cx + side * 42 * w, fx = cx + side * 50 * w, fy = sole - 6 - up;
    if (P.robot) { limb(g, [[hx, hip], [fx, fy - 30]], 24, shade(fur, .8)); poly(g, [[fx - 40, fy - 30], [fx + 40, fy - 30], [fx + 46, fy + 6], [fx - 46, fy + 6]], shade(fur, .65)); }
    else if (P.owl) { limb(g, [[hx, hip], [fx, fy]], 12, '#f2a33a'); for (const d of [-22, 0, 22]) line(g, [[fx, fy], [fx + d, fy + 10]], 9, '#f2a33a'); }
    else { limb(g, [[hx, hip], [fx, fy - 18]], 34, fur); ell(g, fx + side * 8, fy - 6, 40, 20, shade(fur, .9)); }
  }
  // body
  g.save(); g.translate(cx, hip); g.rotate((o.tilt || 0) * Math.PI / 180); g.translate(-cx, -hip);
  if (P.robot) {
    poly(g, [[cx - 108 * w, bodyY - 92], [cx + 108 * w, bodyY - 92], [cx + 96 * w, bodyY + 120], [cx - 96 * w, bodyY + 120]], vest || fur);
    poly(g, [[cx - 62, bodyY - 50], [cx + 62, bodyY - 50], [cx + 62, bodyY + 40], [cx - 62, bodyY + 40]], belly, 6);
    for (let i = 0; i < 3; i++) ell(g, cx - 34 + i * 34, bodyY - 5, 11, 11, ['#ff5d5d', '#ffe259', '#5dffb0'][(i + Math.floor(f / 12)) % 3], 4);
  } else {
    ell(g, cx, bodyY, 102 * w, 128, fur);
    ell(g, cx, bodyY + 18, 64 * w, 90, belly, 0);
    if (vest && !P.owl) { g.save(); g.beginPath(); g.ellipse(cx, bodyY, 102 * w, 128, 0, 0, Math.PI * 2); g.clip();
      poly(g, [[cx - 120 * w, bodyY - 140], [cx - 22, bodyY - 140], [cx - 30, bodyY + 140], [cx - 120 * w, bodyY + 140]], vest, 6);
      poly(g, [[cx + 120 * w, bodyY - 140], [cx + 22, bodyY - 140], [cx + 30, bodyY + 140], [cx + 120 * w, bodyY + 140]], vest, 6); g.restore();
      ell(g, cx, bodyY, 102 * w, 128, null); }
    if (P.owl) for (let i = 0; i < 9; i++) line(g, [[cx - 36 + (i % 3) * 36 - 10, bodyY - 20 + Math.floor(i / 3) * 34], [cx - 36 + (i % 3) * 36, bodyY - 12 + Math.floor(i / 3) * 34], [cx - 36 + (i % 3) * 36 + 10, bodyY - 20 + Math.floor(i / 3) * 34]], 4, shade(belly, .7));
    if (O.scarf) { line(g, [[cx - 80, shoulderY - 10], [cx + 80, shoulderY - 10]], 34, INK); line(g, [[cx - 80, shoulderY - 10], [cx + 80, shoulderY - 10]], 26, O.scarf); limb(g, [[cx + 40, shoulderY - 6], [cx + 58, shoulderY + 70]], 22, O.scarf); }
  }
  // head
  const hx = cx, hy = headY, ht = (o.headTilt || 0) * Math.PI / 180;
  g.save(); g.translate(hx, hy + r * .8); g.rotate(ht); g.translate(-hx, -(hy + r * .8));
  if (P.robot) {
    line(g, [[hx, hy - 96], [hx, hy - 150]], 8); ell(g, hx, hy - 160, 16, 16, Math.floor(f / 20) % 2 ? '#ff5d5d' : '#ffe259', 6);
    const rr = (x0, y0, x1, y1, rad, fill, lw = 9) => { g.beginPath(); g.roundRect(x0, y0, x1 - x0, y1 - y0, rad); g.fillStyle = fill; g.fill(); if (lw) { g.lineWidth = lw; g.strokeStyle = INK; g.stroke(); } };
    for (const s of [-1, 1]) ell(g, hx + s * 128, hy, 18, 34, shade(fur, .75));
    rr(hx - 125, hy - 100, hx + 125, hy + 100, 46, vest || fur); rr(hx - 98, hy - 72, hx + 98, hy + 76, 30, '#13213a', 6);
    face(g, o.expr, o.blink, hx, hy - 4, 1, o.look || 0, { col: '#5ff3ff', robot: true, gap: 44, noBrows: false, mouthY: 40 });
  } else {
    ears(g, P, fur, inner, hx, hy, r, o.headTilt || 0);
    if (P.ears === 'dog') dogEars(g, fur, hx, hy, r, f);
    if (P.owl) { ell(g, hx, hy, r * 1.08, r * .96, fur); for (const s of [-1, 1]) ell(g, hx + s * 42, hy - 6, 50, 52, belly, 6); }
    else { ell(g, hx, hy, r * 1.04, r * .94, fur); if (P.ears === 'dog' || P.ears === 'fox') ell(g, hx + 30, hy - 40, 26, 20, shade(fur, 1.1), 0); }
    if (P.muzzle) { ell(g, hx, hy + 40 * P.head, 54 * P.head, 38 * P.head, belly, 6); ell(g, hx, hy + 18 * P.head, 15, 11, '#3a2228', 0); }
    if (P.snout) { ell(g, hx, hy + 40, 44, 32, shade(fur, 1.04)); ell(g, hx - 14, hy + 40, 6, 9, '#8a3a4a', 0); ell(g, hx + 14, hy + 40, 6, 9, '#8a3a4a', 0); }
    if (P.patches) for (const s of [-1, 1]) ell(g, hx + s * 42, hy - 12, 26, 34, '#2a2430', 0, s * .35);
    if (P.frog) { for (const s of [-1, 1]) { ell(g, hx + s * 62, hy - 84, 38, 38, fur); ell(g, hx + s * 62, hy - 84, 24, 24, '#ffffff', 5); } ell(g, hx, hy + 44, 70, 22, belly, 0); }
    if (P.ears === 'fox') { ell(g, hx - 62, hy + 30, 30, 22, '#fff3e6', 0); ell(g, hx + 62, hy + 30, 30, 22, '#fff3e6', 0); }
    let mk;
    if (P.owl) { mk = face(g, o.expr, o.blink, hx, hy, 1, o.look || 0, { gap: 42, eyeY: -6, eyeScale: 1.35, noMouth: true });
      const F = FACE[o.expr] || FACE.neutral, open = ['grin', 'laugh', 'O', 'o'].includes(F[1]);
      poly(g, [[hx - 16, hy + 30], [hx + 16, hy + 30], [hx, hy + (open ? 50 : 62)]], '#f2a33a', 6); if (open) poly(g, [[hx - 13, hy + 58], [hx + 13, hy + 58], [hx, hy + 76]], '#e0892a', 6); }
    else mk = face(g, o.expr, o.blink, hx, hy, 1, o.look || 0, { gap: 40, eyeY: -18, mouthY: 52 * P.head });
    if (P.whiskers) for (const s of [-1, 1]) for (const d of [-8, 8]) line(g, [[hx + s * 40, hy + 40 + d * .4], [hx + s * 96, hy + 34 + d * 1.6]], 3, INK);
    if (!P.owl && ['relief', 'relief_open', 'grin', 'smile_closed', 'laugh'].includes(o.expr)) for (const s of [-1, 1]) ell(g, hx + s * 70, hy + 22, 16, 10, 'rgba(255,120,140,.45)', 0);
    if (O.hat) { poly(g, [[hx - 90, hy - r * .78], [hx + 90, hy - r * .78], [hx + 60, hy - r * 1.35], [hx - 60, hy - r * 1.35]], O.hat); line(g, [[hx - 120, hy - r * .78], [hx + 120, hy - r * .78]], 16, INK); line(g, [[hx - 118, hy - r * .78], [hx + 118, hy - r * .78]], 8, O.hat); }
    if (O.glasses) for (const s of [-1, 1]) { g.beginPath(); g.arc(hx + s * 40, hy - 18, 26, 0, Math.PI * 2); g.lineWidth = 6; g.strokeStyle = INK; g.stroke(); }
  }
  g.restore();
  // arms last so gestures read over the body
  const armCol = P.robot ? shade(fur, .82) : P.owl ? shade(fur, .82) : fur;
  for (const [side, pose] of [[-1, o.L || 'hang'], [1, o.R || 'hang']]) {
    const s = [cx + side * 92 * w, shoulderY];
    let [e, h] = ARMS[pose] || ARMS.hang;
    if (pose === 'temple' || pose === 'cheek') { e = [74, -10]; h = [r * 1.02 - 92 * w + 30, (pose === 'temple' ? hy - 40 : hy + 30) - shoulderY]; }
    let hand = [s[0] + side * h[0], s[1] + h[1]];
    if (pose === 'wave') hand[0] += side * Math.sin(f * .35) * 18;
    const pts = curve(g, s, [s[0] + side * e[0], s[1] + e[1]], hand, P.owl ? 34 : 26, armCol);
    if (P.robot) ell(g, s[0], s[1], 20, 20, shade(fur, .7), 6);
    if (P.owl) { const [ax, ay] = pts[pts.length - 2]; poly(g, [[hand[0], hand[1]], [ax + side * 18, ay - 14], [hand[0] + side * 40, hand[1] + 26]], shade(fur, .7), 6); }
    else ell(g, hand[0], hand[1], P.robot ? 24 : 22, P.robot ? 22 : 20, P.robot ? shade(fur, .65) : shade(fur, 1.06), 7);
    if (pose === 'thumb' && !P.owl) limb(g, [[hand[0], hand[1] - 8], [hand[0], hand[1] - 38]], 10, P.robot ? shade(fur, .65) : fur);
    if (pose === 'point' && !P.owl) limb(g, [[hand[0], hand[1]], [hand[0] + side * 34, hand[1] - 8]], 9, P.robot ? shade(fur, .65) : fur);
  }
  g.restore();
}
