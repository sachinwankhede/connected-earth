import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as H from './helper.mjs';

await H.fixtureBuild();   // the fixture build (#787)

// A journey is a network of stops and legs (#1080): a journey with three stops and two legs (the shape the merged osprey journey will have) is drawn leg by leg,
// lists every stop, and the dot flies each leg. The pairs of the fixture (every other journey) are covered by journey.test.mjs.
const TRIO = {
  id: 'trio', type: 'species', species: 'pandion-haliaetus', title: 'Osprey network', text: 'Ospreys from two rivers winter at the same place.', go: 'Follow the route', mark: '🦅',
  when: 'Leave in autumn and return in spring.', matters: 'Both rivers matter to the same birds.', sources: [{ t: 'Wikipedia: Osprey', u: 'https://en.wikipedia.org/wiki/Osprey' }],
  stops: [{ eco: 'yellowstone', node: 'osprey' }, { eco: 'mississippi', node: 'osprey' }, { eco: 'amazon', node: 'osprey' }],
  legs: [{ a: 0, b: 2, dir: 'both', when: 'Leaves in late summer.' }, { a: 1, b: 2, dir: 'both' }],
};
const [name, size] = Object.entries(H.SIZES)[0];

async function start() {
  const b = await H.launch(), ctx = await b.newContext({ viewport: size }), p = await ctx.newPage();
  const errors = [];
  H.watch(p); p.setDefaultTimeout(90000); p.on('pageerror', (e) => errors.push(String(e)));
  await p.route(/openfreemap|arcgis|amazonaws|wikipedia|fonts|cdnjs/, (r) => r.abort());
  await p.route(/\/api\/journeys\/main\.json(?:\?|$)/, async (r) => {
    const d = await (await r.fetch()).json();
    await r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...d, cross: d.cross.concat([TRIO]) }) });
  });
  await p.goto(await H.urlFor(H.FMAIN) + '#stub');
  await H.pause(p, 700);
  await p.evaluate(() => window.__M && window.__M.loadD3 && window.__M.loadD3()); await p.waitForFunction(() => window.d3, null, { timeout: 30000 }).catch(() => {});
  return { b, p, errors };
}

test(`${name}: a journey with three stops lists them, draws one curve per leg and ends where it began`, async () => {
  const { b, p, errors } = await start();
  await p.evaluate(() => window.__M.showJourney('trio')); await H.pause(p, 500);
  const r = await p.evaluate(() => {
    const j = document.getElementById('jview');
    return { ends: j.querySelectorAll('.jend').length, dots: j.querySelectorAll('.jpt').length, curves: (j.querySelector('.jarc').getAttribute('d').match(/M/g) || []).length, labels: [...j.querySelectorAll('.jmap text:not(.jemo)')].length,
      pts: window.__M.jpts.length, nan: window.__M.jpts.some((q) => !isFinite(q[0]) || !isFinite(q[1])), first: window.__M.jpts[0], when: !!j.querySelector('.jwhen') };
  });
  assert.deepEqual([r.ends, r.dots, r.curves, r.labels, r.pts, r.nan, r.when], [3, 3, 2, 3, 82, false, true], JSON.stringify(r));
  const at = () => p.evaluate(() => { const d = document.getElementById('jdot'); return [+d.getAttribute('cx'), +d.getAttribute('cy')]; });
  const a0 = await at(); assert.ok(Math.hypot(a0[0] - r.first[0], a0[1] - r.first[1]) < 2, 'the dot starts at the first stop');
  await p.click('#jfly');
  await p.waitForFunction((s) => { const d = document.getElementById('jdot'); return Math.hypot(+d.getAttribute('cx') - s[0], +d.getAttribute('cy') - s[1]) > 20; }, a0, { timeout: 20000 });
  await p.waitForFunction(() => window.__M.jdone >= 1, null, { timeout: 20000 });
  const end = await at(); assert.ok(Math.hypot(end[0] - a0[0], end[1] - a0[1]) < 2, 'a species round trip returns to the start');
  assert.deepEqual(errors, []); await b.close();
});

