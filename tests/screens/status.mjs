// Pictures of the data status page (build/status_page.py), for the `screens-dashboard` workflow. Not a test: it never fails the build.
// Usage: node tests/screens/status.mjs <folder with index.html and audit.json> <out folder>. Writes status-desktop.png and status-phone.png (full page).
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import { chromium } from 'playwright';

const dir = path.resolve(process.argv[2] || 'dist/status-preview'), out = path.resolve(process.argv[3] || 'screens-out');
fs.mkdirSync(out, { recursive: true });
const types = { '.html': 'text/html', '.json': 'application/json', '.js': 'text/javascript', '.css': 'text/css' };
const srv = http.createServer((q, r) => {
  const f = path.join(dir, q.url.split('?')[0].replace(/\/$/, '/index.html'));
  if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r);
});
await new Promise((ok) => srv.listen(0, ok));
const url = `http://127.0.0.1:${srv.address().port}/`;
const br = await chromium.launch(), notes = [];
for (const [name, size] of [['desktop', { width: 1280, height: 900 }], ['phone', { width: 390, height: 844 }]]) {
  try {
    const c = await br.newContext({ viewport: size }), p = await c.newPage();
    await p.goto(url, { waitUntil: 'networkidle', timeout: 60000 }); await p.waitForTimeout(1500);
    await p.screenshot({ path: path.join(out, `status-${name}.png`), fullPage: true }); await c.close(); notes.push(`ok ${name}`);
  } catch (e) { notes.push(`skip ${name}: ${String(e.message).split('\n')[0]}`); }
}
fs.writeFileSync(path.join(out, 'index.txt'), notes.join('\n') + '\n');
await br.close(); srv.close();
