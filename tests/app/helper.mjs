// Shared helpers for the browser tests. Tests run against the built files:
//   index.html (main app) and pilot/index.html (main + auto-generated places).
import { chromium } from 'playwright';
import { after } from 'node:test';
import fs from 'node:fs';
import http from 'node:http';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadSpecies } from '../speciestable.mjs';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
export const MAIN = path.join(ROOT, 'index.html');
export const PILOT = path.join(ROOT, 'pilot', 'index.html');
// The fixture build (#787): the app built from the small frozen dataset in tests/fixtures/data, so a change to the real data cannot reach a test that opens it.
// `python3 build/build.py --fixture` writes it to tests/fixtures/build; a test file calls `await H.fixtureBuild()` once before opening FMAIN or FPILOT.
export const FDATA = path.join(ROOT, 'tests', 'fixtures', 'data');
export const FBUILD = path.join(ROOT, 'tests', 'fixtures', 'build');
export const FMAIN = path.join(FBUILD, 'index.html');
export const FPILOT = path.join(FBUILD, 'pilot', 'index.html');
export const readFixturePlaces = (pilot) => readPlaces(pilot, FDATA);
const newest = (p) => { const st = fs.statSync(p); if (!st.isDirectory()) return st.mtimeMs; return fs.readdirSync(p).reduce((m, f) => Math.max(m, newest(path.join(p, f))), st.mtimeMs); };
const ready = path.join(FBUILD, '.ready'), lock = path.join(ROOT, 'tests', 'fixtures', '.build.lock');
const fresh = () => fs.existsSync(ready) && fs.statSync(ready).mtimeMs >= Math.max(...['build', 'src', path.join('tests', 'fixtures', 'data')].map((d) => newest(path.join(ROOT, d))));
// Build the fixture app unless a current one exists. Test files run in parallel processes: one builds (holding a lock folder), the others wait for `.ready`.
export async function fixtureBuild() {
  const deadline = Date.now() + 240000;
  while (!fresh()) {
    let mine = false;
    try { fs.mkdirSync(lock); mine = true; } catch { /* another process is building */ }
    if (mine) {
      try {
        fs.rmSync(FBUILD, { recursive: true, force: true });
        const r = spawnSync('python3', ['build/build.py', '--fixture'], { cwd: ROOT, encoding: 'utf8' });
        if (r.status !== 0) throw new Error('fixture build failed: ' + r.stdout + r.stderr);
      } finally { fs.rmSync(lock, { recursive: true, force: true }); }
    } else {
      if (Date.now() > deadline) throw new Error('the fixture build did not finish');
      await new Promise((r) => setTimeout(r, 500));
    }
  }
}
// The app fetches its place files with fetch(). Newer Chromium builds (as on CI) refuse fetch() on file:// pages,
// so tests load the built files from a small local web server instead, as the real site does.
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.webmanifest': 'application/manifest+json', '.css': 'text/css', '.svg': 'image/svg+xml' };
let serverP = null;
let serverOffline = false;
function server() {
  if (!serverP) serverP = new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      if (serverOffline) { req.socket.destroy(); return; }
      const rel = decodeURIComponent((req.url || '/').split('?')[0].split('#')[0]);
      let f = path.join(ROOT, rel === '/' ? 'index.html' : rel);
      if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, 'index.html');   // a folder answers with its index.html, as the site does: the service worker keeps "./" (SHELL_FILES), which for the fixture build is a folder below the root
      if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.statusCode = 404; res.end(); return; }
      res.setHeader('content-type', MIME[path.extname(f)] || 'application/octet-stream'); res.end(fs.readFileSync(f));
    });
    srv.unref(); srv.listen(0, '127.0.0.1', () => resolve(srv));
  });
  return serverP;
}
export async function urlFor(file) { const srv = await server(); return `http://127.0.0.1:${srv.address().port}/` + path.relative(ROOT, file).split(path.sep).join('/'); }
export function setServerOffline(offline) { serverOffline = offline; }

export const SIZES = { phone: { width: 390, height: 750 }, desktop: { width: 1280, height: 800 } };

// Places drawn on the map at the world view with the Local parks button off: auto-generated national places appear only once zoomed in.
export const atWorld = (places) => places.filter((e) => !e.auto && e.level !== 'local');
const TABLES = new Map();
const tableOf = (root) => { if (!TABLES.has(root)) TABLES.set(root, Object.fromEntries(Object.values(loadSpecies(root)).filter((r) => r.sid).map((r) => [r.sid, r]))); return TABLES.get(root); };   // by species id: a place node's `sp` is the id (#1013)
// Same join as build/species.py: a place keeps only what differs from the shared species row.
const join = (e, root) => ({ ...e, nodes: e.nodes.map((n) => {
  const { sp, no, ...rest } = n, base = tableOf(root)[sp] || {}, full = { ...base, ...rest };
  for (const f of no || []) delete full[f];
  if (base.wiki && full.wiki && full.wiki !== base.wiki) full.canonicalWiki = base.wiki;
  return full;
}) });
export function readPlaces(pilot, root = ROOT) {
  const dir = (d) => fs.readdirSync(path.join(root, d)).filter((f) => f.endsWith('.json') && !['links.json', 'order.json', 'species.json', 'bounds.json'].includes(f))
    .map((f) => join(JSON.parse(fs.readFileSync(path.join(root, d, f), 'utf8')), root));
  const all = dir('data/places');   // the pilot places are in data/places too, marked stage: pilot
  return pilot ? all : all.filter((e) => e.stage !== 'pilot');
}

// One Chromium per test file (each file runs in its own process). Starting a browser is slow with software rendering,
// so tests share it; every test still gets its own fresh context, and b.close() closes that test's contexts only.
let shared = null;
after(async () => { if (shared) { const br = await shared; await br.close().catch(() => {}); } });
export async function launch() {
  if (!shared) {
    const exe = process.env.CHROMIUM_PATH || undefined;
    shared = chromium.launch({
      executablePath: exe,
      args: ['--allow-file-access-from-files', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--no-sandbox'],
    });
  }
  const br = await shared, mine = [];
  return {
    newContext: async (o) => { const c = await br.newContext(o); mine.push(c); return c; },
    close: async () => { await Promise.all(mine.splice(0).map((c) => c.close().catch(() => {}))); },
  };
}

// Fixture places (#292): small made-up places in tests/fixtures/places/ that a test can ask for with { fixtures: true }, so it checks the app's behaviour
// and not whatever the real data says today. They are added to the world places and answered from the files; nothing else about the page changes.
// Testland has a web of 11 species over all five levels and is related to Testwater; ids: FIXTURE_IDS.
export const FIXTURE_JOURNEYS = JSON.parse(fs.readFileSync(path.join(ROOT, 'tests', 'fixtures', 'journeys.json'), 'utf8'));   // fixture journeys (#377): added to the journeys file of a page opened with { fixtures: true }
export const FIXTURE_IDS = ['testland', 'testwater'];
const FIXTURES = FIXTURE_IDS.map((id) => JSON.parse(fs.readFileSync(path.join(ROOT, 'tests', 'fixtures', 'places', id + '.json'), 'utf8')));
// For a test that runs its own file server instead of using open(): fixtureList(url path, text of the built file) returns the world index or cards with the
// fixtures added (or null for any other file); fixturePlace(url path) returns a copy of a fixture's place file (or null).
export function fixtureList(urlPath, builtText) {
  if (/\/api\/places\/main\/index-world\.json$/.test(urlPath)) return JSON.stringify(JSON.parse(builtText).concat(FIXTURES.map((f) => f.index)));
  if (/\/api\/places\/main\/cards-world\.json$/.test(urlPath)) return JSON.stringify({ ...JSON.parse(builtText), ...Object.fromEntries(FIXTURES.map((f) => [f.index.id, f.card])) });
  return null;
}
export function fixturePlace(urlPath) {
  const m = /\/api\/([\w-]+)\.json$/.exec(urlPath), f = m && FIXTURES.find((x) => x.index.id === m[1]);
  return f ? JSON.parse(JSON.stringify(f.place)) : null;
}
async function routeFixtures(page) {
  await page.route(/\/api\/journeys\/main\.json(?:\?|$)/, async (r) => {
    const d = await (await r.fetch()).json();
    await r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...d, cross: d.cross.concat(FIXTURE_JOURNEYS) }) });
  });
  await page.route(/\/api\/places\/main\/(?:index|cards)-world\.json(?:\?|$)/, async (r) => {
    const res = await r.fetch();
    await r.fulfill({ response: res, body: fixtureList(new URL(r.request().url()).pathname, await res.text()) });
  });
  for (const f of FIXTURES) await page.route(new RegExp('/api/' + f.index.id + '\\.json(?:\\?|$)'), (r) => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(f.place) }));
}

// Open a page on a build. Map tiles, photos and fonts are blocked so tests are fast and offline.
// #994: a test that hangs for the whole 300 s is killed without a word about the page. watch() keeps the requests still in flight and the last console lines, and after `ms` (default 200 s, before the runner's 300 s) writes them with the address and what is visible to stderr, so the log names the stage that stalled. It reads the page with a 5 s limit (a busy page cannot answer) and stops when the context closes.
export function watch(page, ms = 200000) {
  const pending = new Set(), logs = [];
  page.on('request', (r) => pending.add(r.url().slice(-90))); page.on('requestfinished', (r) => pending.delete(r.url().slice(-90))); page.on('requestfailed', (r) => pending.delete(r.url().slice(-90)));
  page.on('console', (m) => { logs.push(m.type() + ': ' + m.text().slice(0, 160)); if (logs.length > 20) logs.shift(); });
  const timer = setTimeout(async () => {
    const st = await Promise.race([page.evaluate(() => ({ hash: location.hash, d3: typeof window.d3, styleReady: !!(window.__M && window.__M.styleReady), pid: window.__M && window.__M.pid, jid: window.__M && window.__M.jid, shown: ['mapview', 'pview', 'jview', 'webview'].filter((i) => { const e = document.getElementById(i); return e && !e.hidden; }) })).catch((e) => 'page did not answer: ' + e.message), new Promise((r) => setTimeout(() => r('page did not answer in 5 s (busy?)'), 5000))]);
    console.error('[watch] test still running after ' + ms + ' ms. page: ' + JSON.stringify(st) + '\n[watch] requests in flight: ' + JSON.stringify([...pending].slice(0, 10)) + '\n[watch] console: ' + JSON.stringify(logs.slice(-8)));
  }, ms);
  timer.unref(); page.on('close', () => clearTimeout(timer));
  return timer;
}

// A wait that gives up is not silent any more (#1762: filters.test.mjs timed out after 300 s on CI with no sign of which step stalled): the wait still ends the same way, but a wait that takes over 15 s or runs out says which step it was,
// and the line shows in the test log. Behaviour is unchanged; the timeout is not lengthened.
export const noted = async (label, promise, t0 = Date.now()) => {
  let out = false;
  try { await promise; out = true; } catch (e) { /* the wait ran out: reported below, as before the test goes on */ }
  const ms = Date.now() - t0;
  if (!out || ms > 15000) console.error('[helper] %s %s after %d ms', label, out ? 'was slow:' : 'RAN OUT', ms);
};
// #1821: noted() speaks only once a wait has ended, so a step that never ends (an evaluate or a close on a stuck page has no limit of its own) left no line. step() says which one is still waiting; the result and errors pass through unchanged.
export async function step(label, promise, ms = 45000) {
  const timer = setTimeout(() => console.error('[helper] still waiting after %d ms: %s', ms, label), ms);
  try { return await promise; } finally { clearTimeout(timer); }
}
export async function open(browser, file, size, { hash = '', geo = null, extraCss = '', fixtures = false } = {}) {
  const ctx = await browser.newContext({
    viewport: size,
    ...(geo ? { geolocation: geo, permissions: ['geolocation'] } : {}),
  });
  const page = await ctx.newPage(); watch(page);
  page.setDefaultTimeout(90000); // CI machines draw the map in software and can be several times slower than a laptop
  const errors = [], failed = [];   // failed: requests that did not complete or answered 4xx/5xx (not the outside hosts the test aborts on purpose), named in a wait's timeout message
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('requestfailed', (r) => { if (!/openfreemap|arcgis|amazonaws|wikipedia|wikimedia|fonts|cdnjs/.test(r.url())) failed.push(`${r.url().slice(-80)}: ${r.failure() && r.failure().errorText}`); });
  page.on('response', (r) => { if (r.status() >= 400 && !/openfreemap|arcgis|amazonaws|wikipedia|wikimedia|fonts|cdnjs/.test(r.url())) failed.push(`${r.url().slice(-80)}: ${r.status()}`); });
  await page.route(/openfreemap|arcgis|amazonaws|wikipedia|wikimedia|fonts|cdnjs/, (r) => r.abort());
  if (fixtures) await routeFixtures(page);
  await page.goto((await urlFor(file)) + hash);
  if (hash) await page.reload();
  await noted('open: map style ready', page.waitForFunction(() => window.__M && window.__M.map && window.__M.styleReady, null, { timeout: 90000 }));
  await page.evaluate(() => window.__M && window.__M.loadD3 && window.__M.loadD3());   // the diagram library is its own file: have it ready before the test opens a food web or journey
  await noted('open: diagram library loaded', page.waitForFunction(() => window.d3, null, { timeout: 30000 }));
  await page.waitForTimeout(500);
  if (extraCss) await page.addStyleTag({ content: extraCss });
  return { ctx, page, errors, failed, close: () => ctx.close() };
}

// Wait until a food web has drawn more than `min` nodes. A timeout says which stage was reached (address, map style, diagram library, drawn nodes, page errors, failed requests), so a slow runner and a
// food web that never opens can be told apart; the wait is never lengthened to hide a stall (#984).
export async function nodesDrawn(t, min = 3, timeout = 60000) {
  try { await t.page.waitForFunction((m) => document.querySelectorAll('.node').length > m, min, { timeout }); }
  catch (e) {
    const where = await t.page.evaluate(() => ({ hash: location.hash, styleReady: !!(window.__M && window.__M.styleReady), d3: typeof window.d3, svgNodes: document.querySelectorAll('#svg .node').length, nodes: document.querySelectorAll('.node').length })).catch(() => 'page gone');
    throw new Error(`timed out after ${timeout} ms waiting for more than ${min} nodes; the page was at ${JSON.stringify(where)}; page errors ${JSON.stringify(t.errors)}; failed requests ${JSON.stringify(t.failed.slice(0, 8))}`);
  }
}

export const dots = async (page) => {
  await page.waitForFunction(() => window.__M && window.__M.map && window.__M.map.getSource('atl-e'), null, { timeout: 60000 });   // the map style may still be loading on a slow runner
  return page.evaluate(() => {
    const n = (id) => { const s = window.__M.map.getSource(id); return s ? ((s._data && s._data.features) || []).length : 0; };
    return n('atl-e') + n('atl-f');
  });
};
// Wait until the map shows `want` dots (or give up after `ms`), then return the real count so an assertion shows what was there. Replaces fixed sleeps after a click (#786).
export const dotsEq = async (page, want, ms = 30000) => {
  await noted('dotsEq: ' + want + ' dots', page.waitForFunction((w) => {
    const n = (id) => { const s = window.__M.map.getSource(id); return s ? ((s._data && s._data.features) || []).length : 0; };
    return n('atl-e') + n('atl-f') === w;
  }, want, { timeout: ms }));
  return dots(page);
};
// Wait until the camera has stopped (three quiet checks in a row).
export const settle = (page) => page.evaluate(async () => {
  const m = window.__M.map; await new Promise((r) => setTimeout(r, 150));
  let quiet = 0; for (let i = 0; i < 150 && quiet < 3; i++) { await new Promise((r) => setTimeout(r, 100)); quiet = m.isMoving() ? 0 : quiet + 1; }
});
// Wait at least `ms`, then until nothing is animating and the camera is still (at most 5 s more). Never shorter than the old fixed wait, longer on a slow runner (#786).
export async function pause(page, ms) {
  await page.waitForTimeout(ms);
  await page.evaluate(async () => {
    const sleep = (t) => new Promise((r) => setTimeout(r, t)), m = window.__M && window.__M.map;
    const busy = () => (document.getAnimations ? document.getAnimations().some((a) => { const t = a.effect && a.effect.getComputedTiming(); return a.playState === 'running' && t && t.iterations !== Infinity; }) : false) || !!(m && m.isMoving && m.isMoving());
    let quiet = 0; for (let i = 0; i < 50 && quiet < 3; i++) { await sleep(100); quiet = busy() ? 0 : quiet + 1; }
  }).catch(() => {});   // the page may have navigated
}
export const camera = (page) => page.evaluate(() => {
  const m = window.__M.map, c = m.getCenter();
  return { lng: +c.lng.toFixed(2), lat: +c.lat.toFixed(2), zoom: +m.getZoom().toFixed(2) };
});
export const jump = async (page, center, zoom) => {
  await page.evaluate(([c, z]) => { window.__M.map.jumpTo({ center: c, zoom: z }); }, [center, zoom]);
  await settle(page);
};
export const chipLabels = (page) => page.evaluate(() => [...document.querySelectorAll('#kinds .chip')].map((x) => x.textContent.trim()));
export const dimmed = (page) => page.evaluate(() => [...document.querySelectorAll('#kinds .chip.dim')].map((x) => x.getAttribute('data-kind')).sort());
export const hookText = (page) => page.evaluate(() => { const h = document.getElementById('hook'); return h && !h.hidden ? h.querySelector('.stat').textContent : null; });

// The five habitat chips and the data kinds each one stands for
export const GROUPS = {
  'Forest': ['Forest'],
  'Grass & desert': ['Grassland', 'Desert'],
  'Freshwater': ['Lakes & wetlands'],
  'Ocean': ['Coast & ocean'],
  'Cold & high': ['Polar & mountain'],
};

// What the home line should say for a set of places
export const HOOK = 'What eats what, and where it travels';
export function expectedHook(places) {
  const sp = new Set(); let links = 0;
  for (const e of places) {
    for (const n of e.nodes) if (!n.cat && n.latin) sp.add(n.latin.toLowerCase());
    for (const r of e.raw) if (r.length === 2 || r[2] === 's') links++;
  }
  const f = (x) => x.toLocaleString('en-US');
  return `${f(places.length)} places \u00b7 ${f(sp.size)} species`;
}
