// Parallel frame renderer for Tech Pop Cinema.
// node render.mjs <webRoot> <outDir> <frameSpec> [workers]
// frameSpec: "0-5399" or "12,40,90". Writes f00000.jpg ... into outDir.
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path';
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const [, , rootArg, outArg, spec, workersArg] = process.argv;
const root = path.resolve(rootArg), out = path.resolve(outArg); fs.mkdirSync(out, { recursive: true });
const frames = [];
for (const part of spec.split(',')) {
  const m = part.match(/^(\d+)-(\d+)$/);
  if (m) { for (let f = +m[1]; f <= +m[2]; f++) frames.push(f); }
  else if (/^\d+$/.test(part)) frames.push(+part); else throw new Error('Invalid frame spec: ' + part);
}
if (!frames.length) throw new Error('No frames requested');
const mime = { '.js': 'text/javascript', '.json': 'application/json', '.html': 'text/html', '.png': 'image/png', '.jpg': 'image/jpeg', '.ttf': 'font/ttf' };
const server = http.createServer((req, res) => {
  let target;
  try { target = path.resolve(root, '.' + decodeURIComponent(new URL(req.url, 'http://localhost').pathname)); } catch { res.writeHead(400); res.end(); return; }
  if (!target.startsWith(root + path.sep) || !fs.existsSync(target) || !fs.statSync(target).isFile()) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'Content-Type': mime[path.extname(target)] || 'application/octet-stream' }); fs.createReadStream(target).pipe(res);
});
const W = JSON.parse(fs.readFileSync(path.join(root, 'spec.json'), 'utf8'));
const workers = Math.max(1, Math.min(+(workersArg || 4), frames.length));
let browser, done = 0; const t0 = Date.now();
try {
  await new Promise((resolve, reject) => { server.once('error', reject); server.listen(0, '127.0.0.1', resolve); });
  browser = await chromium.launch({ headless: true, args: ['--ignore-gpu-blocklist', '--disable-gpu-vsync'] });
  const url = `http://127.0.0.1:${server.address().port}/index.html`;
  const chunks = Array.from({ length: workers }, (_, i) => frames.filter((_, k) => k % workers === i));
  await Promise.all(chunks.map(async chunk => {
    const context = await browser.newContext({ viewport: { width: Math.min(W.W, 1920), height: Math.min(W.H, 1920) } });
    const page = await context.newPage();
    page.on('pageerror', e => console.error('PAGE ERROR:', e.message));
    await page.goto(url);
    await page.waitForFunction(() => window.ready || window.err, null, { timeout: 180000 });
    const error = await page.evaluate(() => window.err); if (error) throw new Error(error);
    for (const f of chunk) {
      const data = await page.evaluate(f => { window.renderFrame(f); return document.getElementById('c').toDataURL('image/jpeg', 0.94); }, f);
      fs.writeFileSync(path.join(out, `f${String(f).padStart(5, '0')}.jpg`), Buffer.from(data.split(',')[1], 'base64'));
      if (++done % 150 === 0) { const s = (Date.now() - t0) / 1000; console.log(`Cinema: ${done}/${frames.length} frames (${(done / s).toFixed(1)} fps)`); }
    }
    await context.close();
  }));
  console.log(`Cinema: complete (${frames.length} frames in ${((Date.now() - t0) / 1000).toFixed(0)}s)`);
} finally { if (browser) await browser.close(); await new Promise(resolve => server.close(resolve)); }
