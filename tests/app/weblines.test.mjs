// The phone Layers view puts every level on fixed lines (#2428): no picture, name or level heading may overlap another.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import * as H from './helper.mjs';

await H.fixtureBuild();

const overlaps = () => {
  const box = (e) => e.getBoundingClientRect(), parts = [];
  for (const n of document.querySelectorAll('#svg .node')) if (n.style.display !== 'none') { parts.push([box(n.querySelector('.core')), n, n.getAttribute('aria-label')]); parts.push([box(n.querySelector('.label')), n, n.getAttribute('aria-label')]); }
  for (const g of document.querySelectorAll('#svg .guides g')) if (g.style.display !== 'none') { const t = g.querySelector('text'); parts.push([box(t), g, t.textContent]); }
  const hit = [];
  for (let i = 0; i < parts.length; i++) for (let j = i + 1; j < parts.length; j++) {
    const [a, x, xn] = parts[i], [b, y, yn] = parts[j];
    if (x !== y && Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) hit.push(xn + ' / ' + yn);
  }
  return { parts: parts.length, hit };
};

describe('phone food web lines', () => {
  let browser;
  before(async () => { browser = await H.launch(); });
  after(async () => { await browser.close(); });
  test('phone: nothing overlaps, with and without the environment', async () => {
    const t = await H.open(browser, H.FMAIN, H.SIZES.phone, { hash: '#e=yellowstone' });
    await t.page.waitForSelector('#svg .node');
    for (const env of [true, false]) {
      if (!env) await t.page.evaluate(() => document.getElementById('env').click());
      await H.pause(t.page, 1500);
      const r = await t.page.evaluate(overlaps);
      assert.ok(r.parts > 20, 'the web is drawn: ' + r.parts);
      assert.deepEqual(r.hit, [], 'env ' + env);
    }
    assert.deepEqual(t.errors, []);
    await t.close();
  });
});
