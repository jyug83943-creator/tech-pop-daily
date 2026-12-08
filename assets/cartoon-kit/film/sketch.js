// Sketch look: a 16:9 hand-drawn explainer. Paper, a host who acts out the narration, one animated board per scene,
// and the information cards (title, chapter, stat, verdict, tag, answer). Every frame is a pure function of
// spec.json + the frame number. Characters and acting come from stage.js, resized for the wide frame.
import * as T from './toon.js';
import * as S from './stage.js';

S.setStage({ W: 1920, H: 1080, GY: 1010, SCALE: 0.72, SLOT: { farleft: 230, left: 400, center: 960, right: 1520, farright: 1690 } });
const spec = await (await fetch('./spec.json')).json();
await Promise.all(['800 40px FilmBold', '600 40px FilmSemi', '40px FilmTitle', '800 40px FilmHindi', '40px FilmHand'].map(f => document.fonts.load(f)));
const cv = document.getElementById('c'), g = cv.getContext('2d');
S.init(spec, g, T);
const { W, H, GY } = S;

function paper() {
  g.fillStyle = '#f4ecd8'; g.fillRect(0, 0, W, H);
  const r = S.rnd(7); g.fillStyle = 'rgba(120,96,60,.05)';
  for (let i = 0; i < 900; i++) g.fillRect(r() * W, r() * H, 2, 2);
  g.strokeStyle = 'rgba(90,120,160,.10)'; g.lineWidth = 2;
  for (let y = 60; y < H; y += 54) { g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); }
}

function characters(seg, f) {
  for (const a of S.actorStates(seg, f)) {
    const card = S.cardFor(a.id, a.opts);
    g.fillStyle = 'rgba(60,40,20,.16)'; g.beginPath(); g.ellipse(a.x, GY + 8, 150 * a.scale, 20, 0, 0, 7); g.fill();
    g.save(); g.translate(a.x + a.shake, GY + a.hop + a.walkBob); g.scale(a.dir * a.scale, a.scale); g.drawImage(card, -300, -975); g.restore();
  }
}

window.renderFrame = (f) => {
  const seg = S.segmentAt(f);
  g.setTransform(1, 0, 0, 1, 0, 0); paper(); characters(seg, f);
  return true;
};
window.renderFrame(0); window.ready = true;
