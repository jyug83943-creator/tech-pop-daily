// Tech Pop Tales, "world" look: the cartoon kit's inked 3D world (three.js toon materials, painted textures,
// ink + lens + grade passes from engine/main.js) with the same cast cards, staging, captions and cards as the
// flat engine (stage.js). Every frame is a pure function of spec.json + the frame number.
import * as THREE from './lib/three.module.js';
import * as T from './toon.js';
import * as P from './paint.js';
import { M } from './motion.js';
import { drawProp } from './props.js';
import * as S from './stage.js';
import { W, H, clamp, lerp, SLOT, segmentAt, beatAt, speakerX, actorStates, cardFor, headY, emote, weather, cover, overlays } from './stage.js';

const spec = await (await fetch('./spec.json')).json();
await Promise.all(['800 40px FilmBold', '600 40px FilmSemi', '40px FilmTitle'].map(f => document.fonts.load(f)));
const out = document.getElementById('c'), g = out.getContext('2d');
const glc = document.getElementById('gl');
S.init(spec, g, T, { cardScale: 2 });
const rx = (a) => a * Math.PI / 180;

// ---------- renderer ----------
const renderer = new THREE.WebGLRenderer({ canvas: glc, antialias: false, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H, false);
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.NoToneMapping;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(36, W / H, 0.08, 1500);

// ---------- materials ----------
const grad = (() => { const d = new Uint8Array([90, 90, 90, 255, 255, 255, 255, 255]); const t = new THREE.DataTexture(d, 2, 1); t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t; })();
const toon = (o) => new THREE.MeshToonMaterial({ gradientMap: grad, ...o });
const texM = (c, a = 1, b = 1, color = '#ffffff') => toon({ map: P.tex(c, a, b), color });
const glow = (color) => new THREE.MeshBasicMaterial({ color });
const cvs = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return [c, c.getContext('2d')]; };
const hsl = (h, s, l, a = 1) => `hsla(${h},${s}%,${l}%,${a})`;
// extra painters in the kit's flat-with-dark-seams style
function sand(seed = 61, base = '#e8c88a', hue = 38) {
  const [c, x] = cvs(512, 512), r = P.rng(seed); x.fillStyle = base; x.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 26; i++) { x.strokeStyle = hsl(hue, 45, 62 + r() * 8, .55); x.lineWidth = 3 + r() * 3; x.beginPath(); const y = r() * 512; x.moveTo(0, y); x.bezierCurveTo(170, y - 14, 340, y + 14, 512, y); x.stroke(); }
  for (let i = 0; i < 500; i++) { x.fillStyle = hsl(hue + r() * 10 - 5, 35, 55 + r() * 25, .6); x.fillRect(r() * 512, r() * 512, 2, 2); }
  return c;
}
function shelfFront(seed = 63) {
  const [c, x] = cvs(512, 640), r = P.rng(seed); x.fillStyle = '#4a2f1a'; x.fillRect(0, 0, 512, 640);
  const cols = ['#c9482f', '#3f7ac0', '#e0b45a', '#4f9a5a', '#8a5aa8', '#e8e0cc', '#d9703a', '#2f5f6f'];
  for (let row = 0; row < 4; row++) {
    const y0 = 18 + row * 156, base = y0 + 132; x.fillStyle = '#2a190c'; x.fillRect(0, y0, 512, 136);
    let px = 10; while (px < 500) { const w = 16 + r() * 22, h = 84 + r() * 44, col = cols[(r() * cols.length) | 0]; const lean = r() < .08 ? 8 : 0;
      x.save(); x.translate(px, base); x.rotate(lean ? .12 : 0); x.fillStyle = col; x.fillRect(0, -h, w, h); x.fillStyle = 'rgba(0,0,0,.25)'; x.fillRect(w - 4, -h, 4, h);
      x.fillStyle = 'rgba(255,230,160,.8)'; x.fillRect(3, -h + 14, w - 6, 4); x.fillRect(3, -24, w - 6, 4); x.strokeStyle = '#1a0f08'; x.lineWidth = 2; x.strokeRect(0, -h, w, h); x.restore(); px += w + 2 + lean; }
    x.fillStyle = '#6b4426'; x.fillRect(0, base, 512, 18); x.fillStyle = '#2a190c'; x.fillRect(0, base + 16, 512, 3);
  }
  x.fillStyle = '#6b4426'; x.fillRect(0, 0, 14, 640); x.fillRect(498, 0, 14, 640); return c;
}
function rugTex() {
  const [c, x] = cvs(512, 512); x.fillStyle = '#a8322f'; x.fillRect(0, 0, 512, 512);
  x.strokeStyle = '#e0b45a'; x.lineWidth = 16; x.strokeRect(30, 30, 452, 452); x.lineWidth = 5; x.strokeRect(62, 62, 388, 388);
  x.fillStyle = '#e0b45a'; x.beginPath(); x.moveTo(256, 140); x.lineTo(372, 256); x.lineTo(256, 372); x.lineTo(140, 256); x.closePath(); x.fill();
  x.fillStyle = '#7d1d22'; x.beginPath(); x.moveTo(256, 180); x.lineTo(332, 256); x.lineTo(256, 332); x.lineTo(180, 256); x.closePath(); x.fill(); return c;
}
function crops(seed = 64) {
  const [c, x] = cvs(512, 512), r = P.rng(seed); x.fillStyle = '#6b4a2e'; x.fillRect(0, 0, 512, 512);
  for (let row = 0; row < 8; row++) { const y = row * 64 + 32; x.fillStyle = '#4f7a2e'; x.fillRect(0, y - 16, 512, 32);
    for (let i = 0; i < 40; i++) { x.fillStyle = hsl(85 + r() * 20, 50, 34 + r() * 16); x.beginPath(); x.ellipse(r() * 512, y + r() * 20 - 10, 7, 12, r() * 3, 0, 7); x.fill(); } }
  return c;
}
function lunar(seed = 65) {
  const [c, x] = cvs(512, 512), r = P.rng(seed); x.fillStyle = '#5e5678'; x.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 60; i++) { const px = r() * 512, py = r() * 512, rr = 6 + r() * 30; x.fillStyle = 'rgba(30,24,50,.35)'; x.beginPath(); x.arc(px, py, rr, 0, 7); x.fill(); x.strokeStyle = 'rgba(190,180,230,.35)'; x.lineWidth = 3; x.beginPath(); x.arc(px - 2, py - 2, rr, 3.6, 5.6); x.stroke(); }
  return c;
}
const MT = {
  stone: texM(P.stone(4), 1, 1), stoneMoss: texM(P.mossy(P.stone(4), 5, 1.2), 1, 1), plaster: texM(P.plaster(8), 1, 1), plaster2: texM(P.plaster(18, 28), 1, 1),
  roof: texM(P.roof(9), 2, 2), beam: texM(P.beam(2), 1, 2), beamDark: texM(P.beam(3, [28, 36, 30]), 1, 2), boards: texM(P.planks(5), 1, 1), marble: texM(P.marble(10), 1, 1),
  shelf: texM(shelfFront(), 1, 1), trunk: toon({ color: '#6a4a32' }), leaf: toon({ color: '#5f9a3e' }), leaf2: toon({ color: '#4c8a3a' }), pine: toon({ color: '#3f7a46' }),
  cypress: toon({ color: '#3f6b36' }), bush: toon({ color: '#6c9a42' }), hill: toon({ color: '#7aa64c' }), hillFar: toon({ color: '#86ad60' }), mount: toon({ color: '#8fa7b8' }),
  snow: toon({ color: '#f4f6fa' }), iron: toon({ color: '#4a4846' }), wood: toon({ color: '#7a5434' }), door: toon({ color: '#5a3a24' }), red: toon({ color: '#b8282b' }),
  gold: toon({ color: '#e0b45a' }), white: toon({ color: '#f4efe2' }), rock: toon({ color: '#9a948a' }), cactus: toon({ color: '#3c8f4c' }), mesa: toon({ color: '#c9764a' }),
  dune: toon({ color: '#e0b06a' }), barn: toon({ color: '#b8352b' }), hay: toon({ color: '#e6c25a' }), cap: toon({ color: '#d8413a' }), stem: toon({ color: '#f4efe2' }),
  coral1: toon({ color: '#ff7aa8' }), coral2: toon({ color: '#ff9a4f' }), coral3: toon({ color: '#b58aff' }), weed: toon({ color: '#3fa860' }), spaceRock: toon({ color: '#6b5f8a' }),
  windowDay: toon({ color: '#4a5878' }), lampOff: toon({ color: '#d8d2bc' }),
};
const winNight = glow('#ffd27a'), lampOn = glow('#fff1b0');
const groundMat = (c, rep, color = '#ffffff') => { const m = texM(c, rep, rep, color); return m; };

// ---------- ink / normal-depth contract (engine/main.js) ----------
const ndMat = new THREE.ShaderMaterial({
  vertexShader: `varying vec3 vN; varying float vD; void main(){ vN = normalize(normalMatrix*normal); vec4 mv = modelViewMatrix*vec4(position,1.); vD = -mv.z; gl_Position = projectionMatrix*mv; }`,
  fragmentShader: `varying vec3 vN; varying float vD; void main(){ vec3 n = normalize(vN); if(!gl_FrontFacing) n = -n; gl_FragColor = vec4(n*.5+.5, vD); }`,
  side: THREE.DoubleSide,
});
const cardNd = (map) => new THREE.ShaderMaterial({
  uniforms: { map: { value: map } },
  vertexShader: `varying vec2 vUv; varying float vD; void main(){ vUv=uv; vec4 mv = modelViewMatrix*vec4(position,1.); vD=-mv.z; gl_Position=projectionMatrix*mv; }`,
  fragmentShader: `uniform sampler2D map; varying vec2 vUv; varying float vD; void main(){ if(texture2D(map,vUv).a<.5) discard; gl_FragColor=vec4(0.,0.,0.,vD); }`,
  side: THREE.DoubleSide,
});
const waterNd = new THREE.ShaderMaterial({
  vertexShader: `varying float vD; void main(){ vec4 mv = modelViewMatrix*vec4(position,1.); vD=-mv.z; gl_Position=projectionMatrix*mv; }`,
  fragmentShader: `varying float vD; void main(){ gl_FragColor=vec4(.5,1.,.5,vD); }`,
});

// ---------- helpers ----------
const add = (geo, mat, x = 0, y = 0, z = 0, parent = scene, opts = {}) => {
  const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = opts.cast ?? true; m.receiveShadow = true; parent.add(m); return m;
};
const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);
/** box with world-scaled UVs per face (one texture tile per `t` metres) */
const tbox = (w, h, d, t = 2) => {
  const geo = box(w, h, d), uv = geo.attributes.uv;
  const dims = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
  for (let f = 0; f < 6; f++) for (let k = 0; k < 4; k++) { const i = f * 4 + k; uv.setXY(i, uv.getX(i) * dims[f][0] / t, uv.getY(i) * dims[f][1] / t); }
  return geo;
};
const group = (parent, x = 0, y = 0, z = 0, ry = 0) => { const gr = new THREE.Group(); gr.position.set(x, y, z); gr.rotation.y = ry; parent.add(gr); return gr; };

// ---------- sky ----------
const skyU = { top: { value: new THREE.Color() }, hor: { value: new THREE.Color() }, sunDir: { value: new THREE.Vector3() }, sunCol: { value: new THREE.Color() }, sunSize: { value: 0 }, stars: { value: 0 } };
const sky = new THREE.Mesh(new THREE.SphereGeometry(1200, 32, 16), new THREE.ShaderMaterial({
  uniforms: skyU, side: THREE.BackSide, depthWrite: false, fog: false,
  vertexShader: `varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
  fragmentShader: `uniform vec3 top, hor, sunDir, sunCol; uniform float sunSize, stars; varying vec3 vP;
    float h3(vec3 p){ return fract(sin(dot(p, vec3(12.9898,78.233,45.164)))*43758.5453); }
    void main(){ vec3 d = normalize(vP); float h = clamp(d.y,0.,1.); vec3 c = mix(hor, top, pow(h, .55)); if(d.y<0.) c = hor;
      float s = dot(d, normalize(sunDir)); c += sunCol * (smoothstep(1.-sunSize, 1.-sunSize*.6, s) + .35*pow(max(s,0.), 24.)*step(.001,sunSize));
      vec3 cell = floor(d*260.); float st = step(.9972, h3(cell)) * smoothstep(.02, .3, d.y) * (.55 + .45*h3(cell+3.));
      c += stars * st;
      gl_FragColor = vec4(c,1.); }`,
}));
sky.userData.sky = true; scene.add(sky);

// ---------- lights ----------
const hemi = new THREE.HemisphereLight('#ffffff', '#ffffff', 1); scene.add(hemi);
const sun = new THREE.DirectionalLight('#ffffff', 2); sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03; sun.shadow.radius = 2;
scene.add(sun); scene.add(sun.target);
scene.fog = new THREE.Fog('#ffffff', 40, 600);

const LIGHTS = {
  day: { az: 140, el: 46, sky: '#c4d6f2', ground: '#8a8262', hemi: 1.15, sun: '#fff1dc', sunI: 2.5, fog: '#cadcf0', fogNear: 70, fogFar: 900,
    skyTop: '#3f80d4', skyHor: '#c3daf2', sat: 1.1, waterDeep: '#2c6c8c', waterShal: '#5aaec4', glint: '#effaff', vig: 0.2, tint: '#ffffff' },
  dawn: { az: 205, el: 14, sky: '#f2c8cc', ground: '#7a6a5a', hemi: 1.05, sun: '#ffd2b0', sunI: 2.4, fog: '#f6d6c8', fogNear: 60, fogFar: 760,
    skyTop: '#8a92d8', skyHor: '#ffd9bc', sunDisc: '#fff4d8', sunSize: 0.003, sat: 1.08, gain: '#fff4ec', waterDeep: '#3a6a96', waterShal: '#e0a8a0', glint: '#ffe6d0', vig: 0.22, tint: '#fff0e8' },
  sunset: { az: -62, el: 9, sky: '#9a90c8', ground: '#6a4c40', hemi: 1.0, sun: '#ffb46c', sunI: 2.9, fog: '#f0b88c', fogNear: 60, fogFar: 760,
    skyTop: '#6f6eb0', skyHor: '#ffc27e', sunDisc: '#fff0c8', sunSize: 0.0035, sat: 1.12, gain: '#fff2e2', waterDeep: '#3d5a86', waterShal: '#d99a6e', glint: '#ffe2a8', vig: 0.26, tint: '#ffe2c8' },
  night: { az: 60, el: 38, sky: '#5a6aaa', ground: '#1c2038', hemi: 0.95, sun: '#a8b8ff', sunI: 1.15, fog: '#1c2650', fogNear: 40, fogFar: 520,
    skyTop: '#050a24', skyHor: '#26346e', sunDisc: '#f4f1d8', sunSize: 0.0016, stars: 1, sat: 1.0, gain: '#c8d2ff', lift: '#020410', waterDeep: '#0e2040', waterShal: '#24406e', glint: '#c8d8ff', vig: 0.32, tint: '#aab4e6' },
  storm: { az: 120, el: 50, sky: '#8a94a8', ground: '#4a4a48', hemi: 1.1, sun: '#c8d0dc', sunI: 0.9, fog: '#7a8496', fogNear: 30, fogFar: 380,
    skyTop: '#3a4256', skyHor: '#8a94a8', sat: 0.9, gain: '#e4e8f0', waterDeep: '#2a3a4a', waterShal: '#4a6070', glint: '#c0ccd8', vig: 0.3, tint: '#d4dae4' },
};
function lightFor(time, env) {
  const L = { ...(LIGHTS[time] || LIGHTS.day) };
  if (env === 'interior') Object.assign(L, { fog: time === 'night' ? '#3a2c3a' : '#c9a27a', fogNear: 18, fogFar: 160, sky: '#fff0dc', ground: '#6a4a30',
    hemi: time === 'night' ? 0.9 : 1.25, sunI: time === 'night' ? 1.3 : 1.9, sun: time === 'night' ? '#ffd08a' : '#fff0d8', az: 120, el: 58, sunSize: 0, stars: 0,
    gain: time === 'night' ? '#e6d4f0' : '#fff4e6', lift: '#000000', tint: time === 'night' ? '#f0dcc8' : '#fff4e8' });
  if (env === 'space') Object.assign(L, { skyTop: '#03051a', skyHor: '#2b1f5c', fog: '#1d1840', fogNear: 80, fogFar: 800, sky: '#a8a0ff', ground: '#30284a', hemi: 1.0,
    sun: '#fff0dc', sunI: 2.6, az: 150, el: 30, stars: 1, sunSize: 0, gain: '#ffffff', lift: '#000000', sat: 1.1, tint: '#eae6ff' });
  if (env === 'underwater') Object.assign(L, { skyTop: '#0b3a6a', skyHor: '#3fc0e0', fog: '#2a8ab8', fogNear: 6, fogFar: 70, sky: '#bfefff', ground: '#2a5a7a', hemi: 1.25,
    sun: '#d8fbff', sunI: 1.6, az: 120, el: 70, stars: 0, sunSize: 0, gain: '#e8fbff', lift: '#000000', sat: 1.05, tint: '#e0f6ff' });
  return L;
}

// ---------- water (shore) ----------
const waterU = { t: { value: 0 }, deep: { value: new THREE.Color('#2f6f8f') }, shal: { value: new THREE.Color('#5fa8bf') }, glint: { value: new THREE.Color('#e9f6ff') } };
const waterMat = new THREE.ShaderMaterial({
  uniforms: { ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog), ...waterU }, fog: true,
  vertexShader: `#include <fog_pars_vertex>
    varying vec3 vW; void main(){ vec4 w = modelMatrix*vec4(position,1.); vW = w.xyz; vec4 mvPosition = viewMatrix*w; gl_Position = projectionMatrix*mvPosition;
    #include <fog_vertex>
    }`,
  fragmentShader: `#include <fog_pars_fragment>
    uniform float t; uniform vec3 deep, shal, glint; varying vec3 vW;
    float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7)))*43758.5453); }
    float noise(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f); return mix(mix(hash(i),hash(i+vec2(1,0)),f.x), mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x), f.y); }
    void main(){ vec2 p = vW.xz*vec2(.12,.35) + vec2(-t*.25, 0.);
      float n = noise(p) * .6 + noise(p*2.3 + 7.) * .4; float edge = 1. - smoothstep(-30., -8., vW.z);
      vec3 c = mix(deep, shal, .35 + .4*n + .4*(1.-edge));
      float streak = smoothstep(.72, .78, noise(vW.xz*vec2(.09,.8) + vec2(-t*.6, 0.)));
      c = mix(c, glint, streak*.7);
      gl_FragColor = vec4(c,1.);
      #include <fog_fragment>
    }`,
});

// ---------- painted cloud billboards ----------
const clouds = [];
{ const r = P.rng(90);
  for (let i = 0; i < 12; i++) {
    const [c, x] = cvs(600, 400); const pen = new T.Pen(x); pen.ol = 0;
    pen.g.translate(300, 200); pen.g.scale(1.4, 1.2); pen.g.translate(-300, -200); T.fxCloud(pen, i + 1);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 0.667), new THREE.MeshBasicMaterial({ map: P.tex(c), transparent: true, fog: false, depthWrite: false }));
    const a = -Math.PI / 2 + (r() - 0.5) * 2.6, d = 650 + r() * 250; m.position.set(Math.cos(a) * d, 110 + r() * 170, Math.sin(a) * d); m.scale.setScalar(160 + r() * 140);
    m.userData.ndSkip = true; m.renderOrder = -1; scene.add(m); clouds.push(m);
  } }

// ---------- set dressing ----------
const R = (seed) => P.rng(seed);
/** keep the stage and the camera corridor clear: nothing tall in |x|<5 in front of z=-3 */
const clear = (x, z, pad = 0) => !(Math.abs(x) < 5.5 + pad && z > -3.5 - pad);
const roundTree = (p, x, z, h = 4.6, mat = MT.leaf) => { const t = group(p, x, 0, z); add(new THREE.CylinderGeometry(0.16, 0.26, h * 0.6, 7), MT.trunk, 0, h * 0.3, 0, t);
  for (const [dx, dy, r] of [[0, 0.82, 0.34], [-0.22, 0.66, 0.26], [0.24, 0.68, 0.27]]) add(new THREE.SphereGeometry(h * r, 12, 9), mat, dx * h, dy * h, 0, t); return t; };
const pine = (p, x, z, h = 6, mat = MT.pine) => { const t = group(p, x, 0, z); add(new THREE.CylinderGeometry(0.14, 0.22, h * 0.3, 6), MT.trunk, 0, h * 0.15, 0, t);
  for (let i = 0; i < 3; i++) add(new THREE.ConeGeometry(h * (0.3 - i * 0.07), h * 0.42, 8), mat, 0, h * (0.36 + i * 0.2), 0, t); return t; };
const cypress = (p, x, z, h = 7) => { const t = group(p, x, 0, z); add(new THREE.CylinderGeometry(0.15, 0.2, 1, 6), MT.trunk, 0, 0.5, 0, t); const c = add(new THREE.SphereGeometry(1, 10, 10), MT.cypress, 0, 0.9 + h / 2, 0, t); c.scale.set(0.95, h / 2, 0.95); return t; };
const bush = (p, x, z, r = 1) => { const b = add(new THREE.SphereGeometry(r, 10, 8), MT.bush, x, r * 0.35, z, p); b.scale.y = 0.7; return b; };
const rock = (p, x, z, r = 1, mat = MT.rock) => { const k = add(new THREE.DodecahedronGeometry(r, 0), mat, x, r * 0.4, z, p); k.rotation.set(x, z, x * z); k.scale.y = 0.7; return k; };
const hillsRing = (p, seed, mat1 = MT.hill, mat2 = MT.hillFar) => { const r = R(seed);
  for (let i = 0; i < 14; i++) { const a = r() * Math.PI * 2, d = 110 + r() * 140; const h = add(new THREE.SphereGeometry(40 + r() * 40, 20, 10), i % 2 ? mat1 : mat2, Math.cos(a) * d, -14, Math.sin(a) * d, p, { cast: false }); h.scale.y = 0.45 + r() * 0.3; } };
const mountains = (p, seed, mat = MT.mount, n = 12, d0 = 480) => { const r = R(seed);
  for (let i = 0; i < n; i++) { const a = r() * Math.PI * 2, d = d0 + r() * 200, hh = 120 + r() * 120, r_ = 110 + r() * 70; const gr = group(p, Math.cos(a) * d, -5, Math.sin(a) * d);
    add(new THREE.ConeGeometry(r_, hh, 7), mat, 0, hh / 2, 0, gr, { cast: false }); add(new THREE.ConeGeometry(r_ * 0.3, hh * 0.3, 7), MT.snow, 0, hh * 0.86, 0, gr, { cast: false }); } };
const ground = (p, mat, size = 700) => { const m = add(new THREE.PlaneGeometry(size, size), mat, 0, 0, 0, p, { cast: false }); m.rotation.x = -Math.PI / 2; return m; };
const scatter = (seed, n, fn, near = 8, far = 60) => { const r = R(seed); let k = 0, tries = 0;
  while (k < n && tries++ < n * 20) { const a = r() * Math.PI * 2, d = near + r() * (far - near), x = Math.cos(a) * d, z = Math.sin(a) * d - 4; if (!clear(x, z)) continue; fn(x, z, r); k++; } };
const house = (p, x, z, w, d, h, rot, wins, mat = MT.plaster) => {
  const gr = group(p, x, 0, z, rot);
  add(tbox(w, h, d, 2), mat, 0, h / 2, 0, gr);
  const rf = add(new THREE.ConeGeometry(Math.hypot(w, d) / 2 + 0.5, 1.8, 4), MT.roof, 0, h + 0.9, 0, gr); rf.rotation.y = Math.PI / 4; rf.scale.set(w / Math.hypot(w, d) * 1.414, 1, d / Math.hypot(w, d) * 1.414);
  add(box(0.9, 1.8, 0.1), MT.door, 0, 0.9, d / 2 + 0.03, gr, { cast: false });
  for (const s of [-1, 1]) for (const fy of h > 4.4 ? [0.35, 0.72] : [0.62]) wins.push(add(box(0.6, 0.7, 0.1), MT.windowDay, s * w * 0.3, h * fy, d / 2 + 0.03, gr, { cast: false }));
  return gr;
};
const lampPost = (p, x, z, bulbs) => { const gr = group(p, x, 0, z); add(new THREE.CylinderGeometry(0.07, 0.1, 3.4, 8), MT.iron, 0, 1.7, 0, gr);
  add(box(0.5, 0.08, 0.5), MT.iron, 0, 3.42, 0, gr); bulbs.push(add(new THREE.SphereGeometry(0.2, 12, 10), MT.lampOff, 0, 3.22, 0, gr, { cast: false })); return gr; };
const fence = (p, z, x0, x1) => { for (let x = x0; x <= x1; x += 1.6) add(tbox(0.14, 1.0, 0.14, 1), MT.beam, x, 0.5, z, p);
  for (const y of [0.4, 0.82]) add(tbox(x1 - x0 + 0.2, 0.1, 0.08, 2), MT.beam, (x0 + x1) / 2, y, z, p); };
const gear = (p, x, y, z, r, teeth, mat) => { const gr = group(p, x, y, z); add(new THREE.CylinderGeometry(r, r, 0.12, 24), mat, 0, 0, 0, gr).rotation.x = Math.PI / 2;
  for (let i = 0; i < teeth; i++) { const a = i / teeth * Math.PI * 2, t = add(box(r * 0.28, r * 0.28, 0.12), mat, Math.cos(a) * r * 1.08, Math.sin(a) * r * 1.08, 0, gr); t.rotation.z = a; }
  add(new THREE.CylinderGeometry(r * 0.25, r * 0.25, 0.18, 12), MT.iron, 0, 0, 0, gr).rotation.x = Math.PI / 2; return gr; };

const SETS = {};
const BUILD = {
  meadow() {
    const s = { g: new THREE.Group(), env: 'outdoor', anim: [] };
    ground(s.g, groundMat(P.grass(6), 160)); hillsRing(s.g, 3); mountains(s.g, 9);
    scatter(11, 16, (x, z, r) => roundTree(s.g, x, z, 4 + r() * 2.5, r() < .5 ? MT.leaf : MT.leaf2), 9, 45);
    scatter(12, 14, (x, z, r) => bush(s.g, x, z, 0.6 + r() * 0.6), 6, 25);
    fence(s.g, -4.2, -9, 9);
    const fl = R(13), cols = ['#ff7aa8', '#ffe259', '#ffffff', '#b58aff'].map(c => toon({ color: c }));
    for (let i = 0; i < 46; i++) { const x = (fl() - 0.5) * 22, z = -3.6 + fl() * 12; if (Math.abs(x) < 3.2 && z < 2.5) continue; add(new THREE.SphereGeometry(0.09, 6, 5), cols[i % 4], x, 0.12, z, s.g, { cast: false }); }
    return s;
  },
  forest() {
    const s = { g: new THREE.Group(), env: 'outdoor', anim: [] };
    ground(s.g, groundMat(P.grass(16), 160, '#a8c89a')); hillsRing(s.g, 4, MT.pine, MT.leaf2);
    scatter(21, 46, (x, z, r) => (r() < .65 ? pine : roundTree)(s.g, x, z, 6 + r() * 4, r() < .5 ? MT.pine : MT.leaf2), 7, 50);
    scatter(22, 10, (x, z, r) => { const sc = 0.6 + r() * 0.5; add(new THREE.CylinderGeometry(0.08 * sc, 0.1 * sc, 0.4 * sc, 8), MT.stem, x, 0.2 * sc, z, s.g); add(new THREE.SphereGeometry(0.28 * sc, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), MT.cap, x, 0.38 * sc, z, s.g); }, 6, 14);
    const log = add(new THREE.CylinderGeometry(0.35, 0.35, 3.4, 12), MT.trunk, -6.4, 0.35, -2.5, s.g); log.rotation.z = Math.PI / 2; log.rotation.y = 0.4;
    return s;
  },
  town() {
    const s = { g: new THREE.Group(), env: 'outdoor', anim: [], wins: [], bulbs: [] };
    ground(s.g, groundMat(P.stone(62, 30, 10, 62, 64, 48), 420)); hillsRing(s.g, 15); mountains(s.g, 7);
    const r = R(12);
    // a plaza: low houses well behind the stage so the sky shows above them, a few along the sides
    for (let x = -22; x <= 22; x += 5.4) house(s.g, x + r() * 1.2, -17 - r() * 3, 4.2 + r() * 1.2, 4 + r() * 2, 3.2 + r() * 1.8, r() * 0.2 - 0.1, s.wins, r() < .5 ? MT.plaster : MT.plaster2);
    for (const sd of [-1, 1]) for (let z = -9; z <= 9; z += 6) house(s.g, sd * (12.5 + r() * 1.5), z, 4.4, 4.6, 3.2 + r() * 1.6, -sd * Math.PI / 2 + r() * 0.2 - 0.1, s.wins, r() < .5 ? MT.plaster2 : MT.plaster);
    for (let i = 0; i < 12; i++) { const a = -Math.PI * (0.15 + r() * 0.7), d = 40 + r() * 30; house(s.g, Math.cos(a) * d, Math.sin(a) * d, 5, 5, 4 + r() * 4, r() * 3, s.wins, MT.plaster2); }
    const well = group(s.g, -1.2, 0, -8.5); add(new THREE.CylinderGeometry(1.1, 1.2, 0.9, 16), MT.stone, 0, 0.45, 0, well);
    for (const sd of [-1, 1]) add(tbox(0.16, 2.2, 0.16, 1), MT.beam, sd * 1.0, 1.1, 0, well); add(new THREE.ConeGeometry(1.6, 0.9, 4), MT.roof, 0, 2.6, 0, well).rotation.y = Math.PI / 4;
    for (const x of [-3.9, 3.9]) lampPost(s.g, x, -3.4, s.bulbs);
    for (const [x, z] of [[-7.5, -11], [6.5, -12], [9, -5], [-9.5, -4]]) roundTree(s.g, x, z, 4.6 + r() * 1.4);
    scatter(14, 6, (x, z, rr) => cypress(s.g, x, z, 5 + rr() * 3), 24, 40);
    s.update = (f, time) => { const night = time === 'night' || time === 'storm'; s.wins.forEach((w, i) => { w.material = night && (i * 7) % 5 < 3 ? winNight : MT.windowDay; }); s.bulbs.forEach(b => { b.material = night || time === 'sunset' ? lampOn : MT.lampOff; }); };
    return s;
  },
  workshop() {
    const s = { g: new THREE.Group(), env: 'interior', anim: [], glass: [], bulbs: [] };
    ground(s.g, groundMat(P.planks(1), 30, '#e8d0b0'), 60);
    add(tbox(16, 7, 0.4, 2.2), MT.boards, 0, 3.5, -4.8, s.g, { cast: false });
    for (const sd of [-1, 1]) add(tbox(0.4, 7, 18, 2.2), MT.boards, sd * 7.2, 3.5, 4, s.g, { cast: false });
    for (let x = -7; x <= 7; x += 2.8) add(tbox(0.3, 7, 0.3, 2), MT.beamDark, x, 3.5, -4.55, s.g, { cast: false });
    add(tbox(16, 0.35, 0.35, 2), MT.beamDark, 0, 6.6, -4.5, s.g, { cast: false });
    // window
    const wg = group(s.g, -3.6, 2.9, -4.55); add(tbox(2.6, 2.2, 0.2, 1), MT.beam, 0, 0, 0, wg, { cast: false });
    const glass = add(new THREE.PlaneGeometry(2.2, 1.8), glow('#bfe3ff'), 0, 0, 0.12, wg, { cast: false }); s.glass.push(glass);
    add(box(0.1, 1.8, 0.1), MT.beam, 0, 0, 0.18, wg, { cast: false }); add(box(2.2, 0.1, 0.1), MT.beam, 0, 0, 0.18, wg, { cast: false });
    // shelves of gears on the back wall
    for (let i = 0; i < 3; i++) { add(tbox(4.4, 0.14, 0.6, 1), MT.wood, 3.3, 1.5 + i * 1.5, -4.3, s.g); }
    const gm = [MT.gold, toon({ color: '#c9ced6' }), toon({ color: '#9fb0c4' })];
    for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) { const gg = gear(s.g, 1.9 + j * 1.35, 1.95 + i * 1.5, -4.3, 0.3 + ((i + j) % 2) * 0.08, 8, gm[(i + j) % 3]); s.anim.push((f) => { gg.rotation.z = f * 0.02 * ((i + j) % 2 ? -1 : 1); }); }
    const big = gear(s.g, -0.6, 4.6, -4.4, 1.1, 14, toon({ color: '#7d8794' })); s.anim.push((f) => { big.rotation.z = f * 0.01; });
    const small = gear(s.g, 0.95, 5.4, -4.35, 0.6, 10, MT.gold); s.anim.push((f) => { small.rotation.z = -f * 0.0185; });
    // bench + lamp
    const bench = group(s.g, -5.4, 0, -1.6, 0.25); add(tbox(1.4, 0.15, 3.4, 1), MT.wood, 0, 1.0, 0, bench); for (const [dx, dz] of [[-0.55, -1.5], [0.55, -1.5], [-0.55, 1.5], [0.55, 1.5]]) add(tbox(0.14, 1.0, 0.14, 1), MT.wood, dx, 0.5, dz, bench);
    add(new THREE.CylinderGeometry(0.02, 0.02, 2.2, 6), MT.iron, 0, 5.9, -1.2, s.g, { cast: false });
    add(new THREE.ConeGeometry(0.5, 0.4, 16, 1, true), MT.iron, 0, 4.8, -1.2, s.g, { cast: false });
    s.bulbs.push(add(new THREE.SphereGeometry(0.18, 12, 10), MT.lampOff, 0, 4.62, -1.2, s.g, { cast: false }));
    s.update = (f, time) => { s.glass[0].material.color.set({ night: '#1a2550', sunset: '#ffb27a', dawn: '#ffd0c0', storm: '#6a7488' }[time] || '#bfe3ff'); s.bulbs[0].material = time === 'day' ? MT.lampOff : lampOn; };
    return s;
  },
  desert() {
    const s = { g: new THREE.Group(), env: 'outdoor', anim: [] };
    ground(s.g, groundMat(sand(61), 150)); mountains(s.g, 17, MT.mesa, 8, 520);
    const r = R(31);
    for (let i = 0; i < 12; i++) { const a = r() * Math.PI * 2, d = 40 + r() * 120; const dn = add(new THREE.SphereGeometry(20 + r() * 30, 20, 10), MT.dune, Math.cos(a) * d, -12, Math.sin(a) * d - 20, s.g, { cast: false }); dn.scale.set(1.4, 0.4 + r() * 0.2, 1); }
    for (let i = 0; i < 6; i++) { const a = -Math.PI / 2 + (r() - 0.5) * 2.2, d = 150 + r() * 120; const m = add(new THREE.CylinderGeometry(14 + r() * 14, 20 + r() * 14, 20 + r() * 20, 9), MT.mesa, Math.cos(a) * d, 8, Math.sin(a) * d, s.g, { cast: false }); m.scale.z = 0.6; }
    scatter(32, 9, (x, z, rr) => { const c = group(s.g, x, 0, z), h = 2.4 + rr() * 1.6; add(new THREE.CylinderGeometry(0.28, 0.32, h, 10), MT.cactus, 0, h / 2, 0, c);
      for (const sd of [-1, 1]) { const ay = h * (0.45 + rr() * 0.2); add(new THREE.CylinderGeometry(0.16, 0.16, 0.6, 8), MT.cactus, sd * 0.4, ay, 0, c).rotation.z = Math.PI / 2; add(new THREE.CylinderGeometry(0.16, 0.16, 0.9, 8), MT.cactus, sd * 0.7, ay + 0.4, 0, c); } }, 7, 30);
    scatter(33, 10, (x, z, rr) => rock(s.g, x, z, 0.4 + rr() * 0.9, MT.mesa), 6, 30);
    return s;
  },
  shore() {
    const s = { g: new THREE.Group(), env: 'outdoor', anim: [], water: true, glass: [] };
    const sandM = groundMat(sand(66, '#f3dca6', 42), 120);
    const beach = add(new THREE.PlaneGeometry(700, 360), sandM, 0, 0, 174, s.g, { cast: false }); beach.rotation.x = -Math.PI / 2;
    const slope = add(new THREE.PlaneGeometry(700, 5), sandM, 0, -0.5, -8.2, s.g, { cast: false }); slope.rotation.x = -Math.PI / 2 + 0.2;
    const water = add(new THREE.PlaneGeometry(1400, 1400), waterMat, 0, -0.6, 0, s.g, { cast: false }); water.rotation.x = -Math.PI / 2; water.userData.nd = waterNd; water.receiveShadow = false;
    mountains(s.g, 19, MT.mount, 6, 560);
    const lh = group(s.g, 11, -0.6, -34);
    rock(lh, 0, 0, 4.5); for (let i = 0; i < 5; i++) add(new THREE.CylinderGeometry(1.6 - i * 0.14, 1.75 - i * 0.14, 2.6, 16), i % 2 ? MT.red : MT.white, 0, 2.6 + i * 2.6, 0, lh);
    s.glass.push(add(new THREE.CylinderGeometry(1.0, 1.0, 1.4, 12), MT.lampOff, 0, 16.4, 0, lh)); add(new THREE.ConeGeometry(1.4, 1.6, 12), MT.red, 0, 17.9, 0, lh);
    const boat = group(s.g, -8, -0.55, -18, 0.5); const hull = add(box(4.2, 0.9, 1.6), MT.wood, 0, 0.45, 0, boat); hull.scale.set(1, 1, 1);
    add(new THREE.CylinderGeometry(0.06, 0.06, 4.4, 6), MT.trunk, 0.2, 3.1, 0, boat);
    const sail = new THREE.Shape(); sail.moveTo(0, 0); sail.lineTo(2.2, 0); sail.lineTo(0, 3.6); sail.closePath();
    add(new THREE.ExtrudeGeometry(sail, { depth: 0.04, bevelEnabled: false }), MT.white, 0.3, 1.2, 0, boat);
    s.anim.push((f) => { boat.position.y = -0.55 + Math.sin(f * 0.06) * 0.08; boat.rotation.z = Math.sin(f * 0.05) * 0.04; });
    scatter(34, 8, (x, z, rr) => rock(s.g, x, z, 0.4 + rr() * 0.8), 6, 18);
    scatter(35, 7, (x, z, rr) => { if (z < -6) return; const t = group(s.g, x, 0, z); const tr = add(new THREE.CylinderGeometry(0.14, 0.22, 4.6, 7), MT.trunk, 0, 2.3, 0, t); tr.rotation.z = 0.12;
      for (let k = 0; k < 6; k++) { const lf = add(box(2.2, 0.06, 0.5), MT.leaf2, 0.3 + Math.cos(k) * 0.9, 4.55, Math.sin(k) * 0.9, t); lf.rotation.y = -k; lf.rotation.z = -0.35; } }, 7, 22);
    s.update = (f, time) => { s.glass[0].material = time === 'night' || time === 'storm' || time === 'sunset' ? lampOn : MT.lampOff; };
    return s;
  },
  mountain() {
    const s = { g: new THREE.Group(), env: 'outdoor', anim: [] };
    ground(s.g, groundMat(P.grass(26), 160, '#c8c4b0')); mountains(s.g, 27, MT.mount, 14, 380);
    const r = R(28);
    for (let i = 0; i < 7; i++) { const a = -Math.PI / 2 + (r() - 0.5) * 2.4, d = 70 + r() * 70, hh = 50 + r() * 40, rr = 30 + r() * 20; const gr = group(s.g, Math.cos(a) * d, -2, Math.sin(a) * d);
      add(new THREE.ConeGeometry(rr, hh, 8), MT.mount, 0, hh / 2, 0, gr, { cast: false }); add(new THREE.ConeGeometry(rr * 0.36, hh * 0.36, 8), MT.snow, 0, hh * 0.83, 0, gr, { cast: false }); }
    scatter(29, 26, (x, z, rr) => pine(s.g, x, z, 5 + rr() * 4), 8, 45);
    scatter(30, 12, (x, z, rr) => rock(s.g, x, z, 0.5 + rr() * 1.3), 6, 30);
    return s;
  },
  space() {
    const s = { g: new THREE.Group(), env: 'space', anim: [] };
    ground(s.g, groundMat(lunar(65), 90));
    const r = R(41);
    scatter(42, 14, (x, z, rr) => { const rad = 1 + rr() * 2.5, c = add(new THREE.TorusGeometry(rad, rad * 0.18, 8, 24), MT.spaceRock, x, 0, z, s.g); c.rotation.x = Math.PI / 2; c.scale.z = 0.5; }, 6, 40);
    scatter(43, 12, (x, z, rr) => rock(s.g, x, z, 0.4 + rr() * 1.2, MT.spaceRock), 6, 30);
    const planet = add(new THREE.SphereGeometry(70, 32, 20), toon({ color: '#ffb27a', fog: false }), -120, 120, -520, s.g, { cast: false });
    const ring = add(new THREE.TorusGeometry(120, 6, 4, 64), toon({ color: '#ffe6be', fog: false }), -120, 120, -520, s.g, { cast: false }); ring.rotation.set(1.25, 0.3, 0.2); ring.scale.z = 0.2;
    add(new THREE.SphereGeometry(24, 24, 16), toon({ color: '#9fe0ff', fog: false }), 160, 70, -480, s.g, { cast: false });
    s.anim.push((f) => { planet.rotation.y = f * 0.002; });
    return s;
  },
  castle() {
    const s = { g: new THREE.Group(), env: 'outdoor', anim: [], wins: [] };
    ground(s.g, groundMat(P.grass(36), 160)); hillsRing(s.g, 37); mountains(s.g, 38);
    const path = add(new THREE.PlaneGeometry(3.6, 30), groundMat(P.dirt(7), 4), 0, 0.01, -19, s.g, { cast: false }); path.rotation.x = -Math.PI / 2;
    const c = group(s.g, 0, 0, -38);
    add(tbox(30, 7, 2, 2.4), MT.stoneMoss, 0, 3.5, 0, c);
    for (let x = -14.5; x <= 14.5; x += 1.6) add(tbox(0.9, 0.9, 2.1, 1.6), MT.stone, x, 7.4, 0, c);
    add(box(3.2, 4.2, 2.2), toon({ color: '#1b1830' }), 0, 2.1, 0.05, c, { cast: false });
    for (const x of [-15, 15, -6, 6]) { const h = Math.abs(x) > 10 ? 12 : 15; add(new THREE.CylinderGeometry(2.4, 2.6, h, 16), MT.stone, x, h / 2, 0, c); add(new THREE.ConeGeometry(3.1, 4.6, 16), MT.red, x, h + 2.3, 0, c);
      s.wins.push(add(box(0.7, 1.1, 0.1), MT.windowDay, x, h * 0.7, 2.55, c, { cast: false })); const fl = add(new THREE.PlaneGeometry(1.8, 1.0), toon({ color: ['#e5493f', '#ffe259', '#3f7ac0'][Math.abs(x) % 3], side: THREE.DoubleSide }), x + 0.9, h + 5.4, 0, c);
      add(new THREE.CylinderGeometry(0.05, 0.05, 2, 6), MT.iron, x, h + 4.9, 0, c); s.anim.push((f) => { fl.rotation.y = Math.sin(f * 0.12 + x) * 0.35; }); }
    add(tbox(10, 16, 8, 2.4), MT.stone, 0, 8, -6, c); add(new THREE.ConeGeometry(7.4, 6, 4), MT.roof, 0, 19, -6, c).rotation.y = Math.PI / 4;
    scatter(39, 14, (x, z, rr) => roundTree(s.g, x, z, 4 + rr() * 2.5), 9, 40);
    s.update = (f, time) => { const night = time === 'night' || time === 'storm'; s.wins.forEach(w => { w.material = night ? winNight : MT.windowDay; }); };
    return s;
  },
  library() {
    const s = { g: new THREE.Group(), env: 'interior', anim: [], glass: [], bulbs: [] };
    ground(s.g, groundMat(P.planks(19), 30, '#b88a64'), 60);
    add(tbox(16, 7, 0.4, 2.2), MT.plaster2, 0, 3.5, -5.0, s.g, { cast: false });
    for (const sd of [-1, 1]) add(tbox(0.4, 7, 18, 2.2), MT.plaster2, sd * 7.2, 3.5, 4, s.g, { cast: false });
    const front = [MT.wood, MT.wood, MT.wood, MT.wood, MT.shelf, MT.wood];
    for (const x of [-4.4, 0, 4.4]) add(box(4.0, 5.0, 0.7), front, x, 2.5, -4.45, s.g);
    for (const sd of [-1, 1]) for (const z of [-1.6, 2.6]) { const sh = add(box(4.0, 5.0, 0.7), front, sd * 6.6, 2.5, z, s.g); sh.rotation.y = -sd * Math.PI / 2; }
    const rug = add(new THREE.PlaneGeometry(6, 4), toon({ map: P.tex(rugTex()) }), 0, 0.02, -0.4, s.g, { cast: false }); rug.rotation.x = -Math.PI / 2;
    add(new THREE.CylinderGeometry(0.03, 0.03, 2.2, 6), MT.iron, 0, 5.9, -1.4, s.g, { cast: false });
    add(new THREE.ConeGeometry(0.55, 0.45, 16, 1, true), MT.gold, 0, 4.8, -1.4, s.g, { cast: false });
    s.bulbs.push(add(new THREE.SphereGeometry(0.2, 12, 10), lampOn, 0, 4.6, -1.4, s.g, { cast: false }));
    const desk = group(s.g, -5.0, 0, 1.4, 0.5); add(tbox(2.2, 0.14, 1.2, 1), MT.wood, 0, 0.95, 0, desk); for (const [dx, dz] of [[-1, -0.5], [1, -0.5], [-1, 0.5], [1, 0.5]]) add(tbox(0.12, 0.95, 0.12, 1), MT.wood, dx, 0.47, dz, desk);
    return s;
  },
  farm() {
    const s = { g: new THREE.Group(), env: 'outdoor', anim: [] };
    ground(s.g, groundMat(P.grass(46), 160)); hillsRing(s.g, 47); mountains(s.g, 48);
    const field = add(new THREE.PlaneGeometry(26, 12), groundMat(crops(64), 3), 0, 0.02, -12, s.g, { cast: false }); field.rotation.x = -Math.PI / 2;
    const barn = group(s.g, -11, 0, -18, 0.35); add(tbox(7, 5, 9, 2), MT.barn, 0, 2.5, 0, barn);
    const rf = new THREE.Shape(); rf.moveTo(-4, 0); rf.lineTo(4, 0); rf.lineTo(0, 3.2); rf.closePath();
    add(new THREE.ExtrudeGeometry(rf, { depth: 9.6, bevelEnabled: false }), MT.roof, 0, 5, -4.8, barn);
    add(box(2.6, 3.2, 0.1), MT.white, 0, 1.6, 4.53, barn, { cast: false }); for (const sd of [-1, 1]) add(box(0.16, 3.9, 0.12), MT.barn, 0, 1.6, 4.6, barn, { cast: false }).rotation.z = sd * 0.68;
    const mill = group(s.g, 12, 0, -24); add(new THREE.CylinderGeometry(1.0, 1.7, 9, 10), MT.white, 0, 4.5, 0, mill); add(new THREE.ConeGeometry(1.4, 1.6, 10), MT.red, 0, 9.8, 0, mill);
    const blades = group(mill, 0, 8.6, 1.4); for (let i = 0; i < 4; i++) { const b = add(box(0.5, 4.6, 0.08), MT.white, 0, 2.3, 0, group(blades, 0, 0, 0)); b.parent.rotation.z = i * Math.PI / 2; }
    s.anim.push((f) => { blades.rotation.z = f * 0.015; });
    fence(s.g, -4.6, -10, 10);
    scatter(49, 6, (x, z, rr) => { const h = add(new THREE.CylinderGeometry(0.8, 0.8, 1.2, 14), MT.hay, x, 0.8, z, s.g); h.rotation.z = Math.PI / 2; h.rotation.y = rr() * 3; }, 7, 20);
    scatter(50, 8, (x, z, rr) => roundTree(s.g, x, z, 4 + rr() * 2), 14, 40);
    return s;
  },
  underwater() {
    const s = { g: new THREE.Group(), env: 'underwater', anim: [] };
    ground(s.g, groundMat(sand(67, '#e8cf94', 40), 120, '#d8f0ff'));
    scatter(51, 12, (x, z, rr) => rock(s.g, x, z, 0.6 + rr() * 1.4, toon({ color: '#5a7a9a' })), 6, 30);
    scatter(52, 16, (x, z, rr) => { const cm = [MT.coral1, MT.coral2, MT.coral3][(rr() * 3) | 0], c = group(s.g, x, 0, z);
      for (let k = 0; k < 4; k++) { const br = add(new THREE.CylinderGeometry(0.07, 0.12, 0.9 + rr() * 0.8, 7), cm, (rr() - 0.5) * 0.6, 0.5, (rr() - 0.5) * 0.6, c); br.rotation.z = (rr() - 0.5) * 0.9; add(new THREE.SphereGeometry(0.14, 8, 6), cm, br.position.x + Math.sin(-br.rotation.z) * 0.6, 1.05, br.position.z, c); } }, 5, 22);
    scatter(53, 22, (x, z, rr) => { const strand = group(s.g, x, 0, z), n = 6 + ((rr() * 4) | 0); let prev = strand; const segs = [];
      for (let k = 0; k < n; k++) { const sg = group(prev, 0, k ? 0.45 : 0, 0); add(box(0.16, 0.48, 0.06), MT.weed, 0, 0.24, 0, sg); segs.push(sg); prev = sg; }
      const ph = rr() * 6; s.anim.push((f) => segs.forEach((sg, k) => { sg.rotation.z = Math.sin(f * 0.05 + ph + k * 0.6) * 0.12; })); }, 4, 26);
    return s;
  },
};
const useSet = (name) => {
  if (!SETS[name]) { SETS[name] = (BUILD[name] || BUILD.meadow)(); scene.add(SETS[name].g); }
  for (const k in SETS) SETS[k].g.visible = k === name;
  return SETS[name];
};

// ---------- cards (characters + props) ----------
const CM = 2.25, PX = CM / 1000; // card height in metres; metres per card pixel
const charGeo = new THREE.PlaneGeometry(CM * 0.6, CM); charGeo.translate(0, CM / 2 - CM * 0.025, 0);
const propGeo = new THREE.PlaneGeometry(CM, CM); propGeo.translate(0, CM / 2 - CM * 0.025, 0);
const blobTex = P.tex(P.radial('20,14,30', 0.55)); blobTex.wrapS = blobTex.wrapT = THREE.ClampToEdgeWrapping;
class Card {
  constructor(canvas, geo) {
    this.t = new THREE.CanvasTexture(canvas); this.t.colorSpace = THREE.SRGBColorSpace; this.t.anisotropy = 4;
    this.mat = new THREE.MeshBasicMaterial({ map: this.t, transparent: true, alphaTest: 0.02, side: THREE.DoubleSide, fog: true });
    this.mesh = new THREE.Mesh(geo, this.mat); this.mesh.userData.nd = cardNd(this.t); this.mesh.castShadow = true;
    this.mesh.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map: this.t, alphaTest: 0.5 });
    this.blob = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: blobTex, transparent: true, depthWrite: false, fog: true }));
    this.blob.rotation.x = -Math.PI / 2; this.blob.userData.ndSkip = true; this.blob.renderOrder = 1;
    scene.add(this.mesh); scene.add(this.blob); this.key = ''; this.hide();
  }
  hide() { this.mesh.visible = this.blob.visible = false; }
  place(x, y, z, s, flip, tint, blobW = 0.95) {
    this.mesh.visible = this.blob.visible = true; this.mesh.position.set(x, y, z); this.mesh.scale.set(s * (flip ? -1 : 1), s, s);
    this.mesh.rotation.set(0, Math.atan2(camera.position.x - x, camera.position.z - z), 0); this.mat.color.set(tint);
    this.blob.position.set(x, 0.02, z); this.blob.scale.set(blobW * s, 0.6 * s, 1);
  }
}
const castCards = {};
const castCard = (id) => castCards[id] || (castCards[id] = new Card(cardFor(id, {}), charGeo));
const propCards = {};
const ANIMATED = new Set(['clock', 'lantern', 'chest', 'campfire', 'computer', 'phone', 'flowerpot', 'coins', 'robotarm', 'cake', 'rocket', 'globe', 'banner', 'balloon', 'trophy']);
const propCard = (key) => { if (!propCards[key]) { const [c, x] = cvs(1000, 1000); propCards[key] = new Card(c, propGeo); propCards[key].ctx = x; } return propCards[key]; };

// stage pixels -> metres: slots one stride apart, the outer slots a little further back
const STRIDE = 1.15;
const SX = (px) => (px - 540) / 265 * STRIDE;
const SZ = (x) => -0.35 * Math.min(1, (x / 1.8) ** 2);

// ---------- camera ----------
const SHOT = { wide: { d: 9.4, up: 1.55, look: 0.95, fov: 38, cinf: 0 }, mid: { d: 5.3, up: 0.5, look: 1.02, fov: 35, cinf: 6 }, close: { d: 3.6, up: 0.2, look: 1.14, fov: 33, cinf: 11 } };
const YAW = [-0.2, 0.17, -0.11, 0.23, -0.17, 0.1, 0.21, -0.23];
const stageCenter = (b) => { const xs = Object.values(b.to).filter(v => v !== 'off').map(v => SX(SLOT[v])); return xs.length ? xs.reduce((a, c) => a + c, 0) / xs.length : 0; };
function shotFor(i, sc, b) {
  const spx = speakerX(sc, b), kind = spx === null ? (b.shot === 'close' || b.shot === 'mid' ? 'mid' : 'wide') : (b.shot || 'mid');
  const k = SHOT[kind], cx = stageCenter(b), sx = spx === null ? cx : SX(spx);
  const lx = kind === 'wide' ? lerp(cx, sx, 0.25) : lerp(cx, sx, kind === 'close' ? 0.9 : 0.65);
  const yaw = YAW[i % YAW.length] + (spx === null || kind === 'wide' ? 0 : -Math.sign((sx - cx) || 1) * 0.15);
  return { look: [lx, k.look, SZ(lx)], d: k.d, up: k.up, yaw, fov: k.fov, cinf: k.cinf, roll: 0 };
}
const establish = (s) => ({ ...s, d: s.d * 1.2 + 1.6, up: s.up + 1.3, yaw: s.yaw + 0.12, cinf: 0 });
const mixShot = (a, b, t) => ({ look: a.look.map((v, i) => lerp(v, b.look[i], t)), d: lerp(a.d, b.d, t), up: lerp(a.up, b.up, t), yaw: lerp(a.yaw, b.yaw, t), fov: lerp(a.fov, b.fov, t), cinf: lerp(a.cinf, b.cinf, t), roll: lerp(a.roll, b.roll, t) });
function shotAt(seg, f) {
  if (seg.kind === 'title') {
    const sc = spec.scenes[0], est = establish(shotFor(0, sc, sc.beats[0]));
    return mixShot({ ...est, d: est.d * 1.45, up: est.up + 5, yaw: est.yaw - 0.3, look: [est.look[0], est.look[1] + 1.2, est.look[2]] }, est, M.smooth(f / Math.max(1, seg.b)));
  }
  if (seg.kind === 'moral') {
    const from = shotAt(segmentAt(seg.a - 1), seg.a - 1), to = { ...from, d: 8.6, up: 2.2, cinf: 0, yaw: from.yaw + 0.18, look: [from.look[0] * 0.5, 1.1, from.look[2]] };
    return mixShot(from, to, M.smooth((f - seg.a) / 90));
  }
  const sc = seg.sc, b = beatAt(sc, f), j = sc.beats.indexOf(b), cur = shotFor(seg.i, sc, b);
  const prev = j > 0 ? shotFor(seg.i, sc, sc.beats[j - 1]) : establish(cur);
  const c = mixShot(prev, cur, M.smooth((f - b.a) / (j > 0 ? 22 : 42)));
  c.d *= 1 - 0.07 * clamp((f - b.a) / 300); c.yaw += 0.00035 * (f - sc.a); // every hold creeps
  const l = f - b.a; let k = b.emote === '!' && l < 12 ? 0.05 * (1 - l / 12) : 0;
  if (sc.weather === 'lightning' && f % 150 < 8) k = Math.max(k, 0.06 * (1 - (f % 150) / 8));
  if (k) { const s = (f % 2 ? -1 : 1) * k; c.look = [c.look[0] + s * 0.4, c.look[1] + s * 0.6, c.look[2]]; c.roll += s * 8; }
  return c;
}

// ---------- post ----------
const rtColor = new THREE.WebGLRenderTarget(W, H, { samples: 4, type: THREE.HalfFloatType });
const rtNd = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
const rtInk = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType });
const fsCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), fsGeo = new THREE.PlaneGeometry(2, 2);
const fs = (mat) => { const sc = new THREE.Scene(); sc.add(new THREE.Mesh(fsGeo, mat)); return sc; };
const inkU = { col: { value: rtColor.texture }, nd: { value: rtNd.texture }, res: { value: new THREE.Vector2(W, H) }, px: { value: 2.5 },
  sat: { value: 1.08 }, lift: { value: new THREE.Color(0, 0, 0) }, gain: { value: new THREE.Color(1, 1, 1) }, vig: { value: 0.22 }, flash: { value: 0 } };
const inkScene = fs(new THREE.ShaderMaterial({ uniforms: inkU, vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=vec4(position.xy,0.,1.); }`,
  fragmentShader: `uniform sampler2D col, nd; uniform vec2 res; uniform float px, sat, vig, flash; uniform vec3 lift, gain; varying vec2 vUv;
  float edgeAt(vec2 uv, float r){
    vec4 c = texture2D(nd, uv); if (dot(c.rgb,c.rgb) < .01) return 0.; float d = c.a; vec3 n = c.rgb*2.-1.;
    float e = 0.; float rr = r * clamp(7./d, .62, 1.25);
    for (int i=0;i<16;i++){ float a = float(i)*.785398 + (i>7 ? .39 : 0.); float k = i>7 ? .5 : 1.;
      vec2 o = vec2(cos(a), sin(a))*rr*k/res; vec4 s = texture2D(nd, uv+o);
      float ds = s.a; bool card = dot(s.rgb,s.rgb) < .01;
      if (card && ds > 0.) continue;
      if (card) ds = 1e4;
      vec3 ns = s.rgb*2.-1.;
      float rel = (ds - d)/d;
      // same-facing neighbours on both sides: a plane seen at a grazing angle has a steep depth slope but
      // inverse depth stays linear, so only a real step (non-zero second difference) counts as an edge
      if (!card && dot(n, ns) > .97) { vec4 so = texture2D(nd, uv-o);
        if (dot(so.rgb,so.rgb) > .01 && dot(so.rgb*2.-1., n) > .97) rel = abs(d/ds + d/max(so.a,1e-3) - 2.); }
      e = max(e, smoothstep(.006, .02, rel));
      if (!card && abs(ds-d)/d < .06) e = max(e, smoothstep(.88, .72, dot(n, ns)) * .9);
    }
    return e * (1. - smoothstep(140., 520., d)*.8);
  }
  void main(){
    vec3 c = texture2D(col, vUv).rgb;
    float e = edgeAt(vUv, px);
    c = mix(c, vec3(.012,.01,.014), e);
    float l = dot(c, vec3(.299,.587,.114)); c = mix(vec3(l), c, sat);
    c = c*gain + lift;
    vec2 q = vUv-.5; c *= 1. - vig*dot(q*vec2(1.,.75), q*vec2(1.,.75))*2.2;
    c = mix(c, vec3(1.), flash);
    gl_FragColor = vec4(c,1.); }` }));
const dofU = { src: { value: rtInk.texture }, nd: { value: rtNd.texture }, res: { value: new THREE.Vector2(W, H) }, focus: { value: 5 }, cinf: { value: 0 }, near: { value: 1 } };
const dofScene = fs(new THREE.ShaderMaterial({ uniforms: dofU, vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=vec4(position.xy,0.,1.); }`,
  fragmentShader: `uniform sampler2D src, nd; uniform vec2 res; uniform float focus, cinf, near; varying vec2 vUv;
  float coc(vec2 uv){ float d = texture2D(nd, uv).a; if (d <= 0.) d = 2000.; float k = 1. - focus/d; return k > 0. ? cinf*k : min(-k*cinf*near, cinf*1.4); }
  void main(){
    float c0 = coc(vUv);
    if (cinf < .5 || c0 < .6) { gl_FragColor = linearToOutputTexel(vec4(texture2D(src, vUv).rgb, 1.)); return; }
    vec3 acc = vec3(0.); float wsum = 0.;
    for (int i=0;i<48;i++){ float fi = float(i); float r = sqrt((fi+.5)/48.); float a = fi*2.39996;
      vec2 o = vec2(cos(a), sin(a))*r*c0/res; float cs = coc(vUv+o);
      float w = smoothstep(r*c0-1.5, r*c0+.5, cs + .5);
      acc += texture2D(src, vUv+o).rgb*w; wsum += w; }
    gl_FragColor = linearToOutputTexel(vec4(acc/max(wsum,1e-3), 1.)); }` }));

// ---------- per-frame state ----------
const tmpV = new THREE.Vector3();
function applyLight(L, env) {
  hemi.color.set(L.sky); hemi.groundColor.set(L.ground); hemi.intensity = L.hemi;
  sun.color.set(L.sun); sun.intensity = L.sunI;
  scene.fog.color.set(L.fog); scene.fog.near = L.fogNear; scene.fog.far = L.fogFar;
  skyU.top.value.set(L.skyTop); skyU.hor.value.set(L.skyHor); skyU.sunCol.value.set(L.sunDisc || '#000'); skyU.sunSize.value = L.sunSize || 0; skyU.stars.value = L.stars || 0;
  inkU.sat.value = L.sat; inkU.gain.value.set(L.gain || '#ffffff'); inkU.lift.value.set(L.lift || '#000000'); inkU.vig.value = L.vig ?? 0.22;
  waterU.deep.value.set(L.waterDeep); waterU.shal.value.set(L.waterShal); waterU.glint.value.set(L.glint);
  const showClouds = env === 'outdoor'; for (const c of clouds) { c.visible = showClouds; c.material.color.set(L.fog === LIGHTS.storm.fog ? '#9aa4b4' : '#ffffff'); }
  sky.visible = env !== 'interior';
}
function placeSun(L, focus, ext) {
  const az = rx(L.az), el = rx(L.el); tmpV.set(Math.cos(el) * Math.cos(az), Math.sin(el), Math.cos(el) * Math.sin(az));
  skyU.sunDir.value.copy(tmpV);
  sun.position.copy(focus).addScaledVector(tmpV, 60); sun.target.position.copy(focus);
  const sc = sun.shadow.camera; sc.left = -ext; sc.right = ext; sc.top = ext; sc.bottom = -ext; sc.near = 1; sc.far = 160; sc.updateProjectionMatrix();
}
const swapForNd = (on) => {
  scene.traverse((o) => {
    if (!o.isMesh) return;
    if (on) {
      o.userData.mat0 = o.material;
      if (o.userData.ndSkip || o.userData.sky) { o.userData.vis0 = o.visible; o.visible = false; return; }
      o.material = o.userData.nd || ndMat;
    } else {
      o.material = o.userData.mat0; if (o.userData.vis0 !== undefined) { o.visible = o.userData.vis0; delete o.userData.vis0; }
    }
  });
};

/** 3D picture for frame f, then emotes and weather on the 2D canvas (no captions or cards). */
function drawWorld(seg, f) {
  const sc = seg.sc, time = sc.time || 'day', set = useSet(sc.bg), L = lightFor(time, set.env);
  applyLight(L, set.env);
  if (set.update) set.update(f, time); for (const a of set.anim) a(f);
  waterU.t.value = f / 30;
  // camera
  const C = shotAt(seg, f), pos = [C.look[0] + Math.sin(C.yaw) * C.d, C.look[1] + C.up, C.look[2] + Math.cos(C.yaw) * C.d];
  camera.position.set(...pos); camera.up.set(0, 1, 0); camera.lookAt(...C.look); camera.rotateZ(rx(C.roll || 0));
  camera.fov = C.fov; camera.updateProjectionMatrix(); camera.updateMatrixWorld();
  sky.position.copy(camera.position); for (const c of clouds) c.quaternion.copy(camera.quaternion);
  // cast
  for (const k in castCards) castCards[k].hide();
  const actors = actorStates(seg, f), heads = [];
  for (const a of actors) {
    const card = castCard(a.id), key = JSON.stringify(a.opts);
    if (key !== card.key) { cardFor(a.id, a.opts); card.t.needsUpdate = true; card.key = key; }
    const s = a.scale / S.SCALE, x = SX(a.x + a.shake), z = SZ(SX(a.x)), y = -(a.hop + a.walkBob) * PX;
    card.place(x, y, z, s, a.dir < 0, L.tint);
    if (a.emote) heads.push({ a, pos: new THREE.Vector3(x, y + ((975 - headY(a.id)) * PX + 0.55) * s, z) });
  }
  // props: back ones behind the actors, front ones nearer the lens
  for (const k in propCards) propCards[k].hide();
  (sc.props || []).forEach((p, i) => {
    const front = (p.layer || 'back') === 'front', px = typeof p.x === 'number' ? p.x : SLOT[p.x] ?? 540;
    const card = propCard(`${spec.scenes.indexOf(sc)}:${i}`), key = `${p.kind}|${p.label || ''}|${ANIMATED.has(p.kind) ? f : ''}`;
    if (key !== card.key) { card.ctx.clearRect(0, 0, 1000, 1000); drawProp(card.ctx, p.kind, 500, 975, (p.scale || 1) * 0.9, f, p.label || ''); card.t.needsUpdate = true; card.key = key; }
    const x = SX(px) + (front ? 0.35 : 0), z = front ? 1.25 : -1.45;
    card.place(x, 0, z, 1, false, L.tint, 1.4);
  });
  // lights + passes
  const focus = new THREE.Vector3(C.look[0], 0.6, C.look[2]);
  placeSun(L, focus, C.d > 7 ? 13 : 8);
  renderer.setRenderTarget(rtColor); renderer.setClearColor(0x000000, 1); renderer.clear(); renderer.render(scene, camera);
  const fog = scene.fog; scene.fog = null; const sm = renderer.shadowMap.enabled; renderer.shadowMap.enabled = false; renderer.shadowMap.autoUpdate = false;
  swapForNd(true); renderer.setRenderTarget(rtNd); renderer.setClearColor(0x000000, 0); renderer.clear(); renderer.render(scene, camera); swapForNd(false);
  scene.fog = fog; renderer.shadowMap.enabled = sm; renderer.shadowMap.autoUpdate = true;
  inkU.flash.value = 0;
  renderer.setRenderTarget(rtInk); renderer.render(inkScene, fsCam);
  dofU.focus.value = camera.position.distanceTo(new THREE.Vector3(C.look[0], C.look[1] + 0.12, C.look[2])); dofU.cinf.value = C.cinf; dofU.near.value = 1;
  renderer.setRenderTarget(null); renderer.render(dofScene, fsCam);
  // composite + screen-space effects
  g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.drawImage(glc, 0, 0);
  const ppm = H / (2 * Math.tan(rx(camera.fov) / 2));
  for (const { a, pos } of heads) {
    const dist = pos.distanceTo(camera.position), v = pos.clone().project(camera);
    if (v.z > 1) continue;
    const sx = (v.x + 1) / 2 * W, sy = (1 - v.y) / 2 * H, k = clamp(ppm / dist * PX / 0.95, 0.55, 1.35);
    g.save(); g.translate(sx, sy); g.scale(k, k); emote(a.emote.kind, 0, 0, a.emote.p, a.emote.t); g.restore();
  }
  weather(sc.weather, f);
}

// Only the incoming picture transitions; the outgoing shot stays visible through its final frame.
const outgoing = document.createElement('canvas'); outgoing.width = W; outgoing.height = H;
let outgoingBoundary = -1;
window.renderFrame = (f) => {
  const seg = segmentAt(f);
  const transitionFrames = seg.kind === 'scene' ? Math.min(10, seg.b - seg.a) : 0;
  const incoming = seg.kind === 'scene' && seg.i > 0 && f - seg.a < transitionFrames;
  if (incoming && outgoingBoundary !== seg.a) {
    drawWorld(segmentAt(seg.a - 1), seg.a - 1);
    outgoing.getContext('2d').drawImage(out, 0, 0);
    outgoingBoundary = seg.a;
  }
  drawWorld(seg, f);
  if (incoming) cover(seg.sc.transition || 'fade', clamp((f - seg.a) / transitionFrames), g.createPattern(outgoing, 'no-repeat'));
  overlays(seg, f);
  return true;
};
window.renderFrame(0); window.ready = true;
