import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import * as H from './helper.mjs';
await H.fixtureBuild();   // the fixture build (#787): a change to the real data cannot reach this file

// A stuck step fails its own test, by name, instead of the whole file at 300 s with no line (#1821). Each test takes about 5 s.
const LIMIT = { timeout: 90000 };
describe('habitat chips', () => {
  let browser;
  before(async () => { browser = await H.step('launch', H.launch()); });
  after(async () => { await H.step('close browser', browser.close()); });
  const places = H.atWorld(H.readFixturePlaces(false));

  for (const [sizeName, size] of Object.entries(H.SIZES)) {
    test(`${sizeName}: five short chips, no counts, no "Protected areas"`, LIMIT, async () => {
      const t = await H.step(`${sizeName} H.open`, H.open(browser, H.FMAIN, size));
      const labels = await H.step(`${sizeName} H.chipLabels`, H.chipLabels(t.page));
      assert.deepEqual(labels, Object.keys(H.GROUPS));
      assert.ok(labels.every((l) => !/\d/.test(l)), 'no counts on chips');
      await H.step(`${sizeName} t.close`, t.close());
    });

    test(`${sizeName}: each chip filters to its habitats and switches off again`, LIMIT, async () => {
      const t = await H.step(`${sizeName} H.open`, H.open(browser, H.FMAIN, size));
      const all = await H.step(`${sizeName} H.dots`, H.dots(t.page));
      assert.equal(all, places.length);
      for (const [label, kinds] of Object.entries(H.GROUPS)) {
        await H.step(`${sizeName} t.page.click`, t.page.click(`[data-kind="${label}"]`));
        const want = places.filter((e) => kinds.includes(e.kind)).length;
        assert.equal(await H.step(`${sizeName} H.dotsEq`, H.dotsEq(t.page, want)), want, label);
        assert.equal(await H.step(`${sizeName} t.page.getAttribute`, t.page.getAttribute(`[data-kind="${label}"]`, 'aria-pressed')), 'true');
        await H.step(`${sizeName} t.page.click`, t.page.click(`[data-kind="${label}"]`));
        assert.equal(await H.step(`${sizeName} H.dotsEq`, H.dotsEq(t.page, all)), all, label + ' off');
      }
      assert.deepEqual(t.errors, []);
      await H.step(`${sizeName} t.close`, t.close());
    });

    test(`${sizeName}: a filter keeps the camera if something is in view, moves it if nothing is`, LIMIT, async () => {
      const t = await H.step(`${sizeName} H.open`, H.open(browser, H.FPILOT, size));
      await H.step(`${sizeName} H.jump`, H.jump(t.page, [-91, 38.6], 8));
      const start = await H.step(`${sizeName} H.camera`, H.camera(t.page));
      await H.step(`${sizeName} t.page.click`, t.page.click('#locbtn')); await H.step(`${sizeName} H.settle`, H.settle(t.page));
      assert.deepEqual(await H.step(`${sizeName} H.camera`, H.camera(t.page)), start, 'Local parks button keeps the camera');
      await H.step(`${sizeName} t.page.click`, t.page.click('[data-kind="Forest"]')); await H.step(`${sizeName} H.settle`, H.settle(t.page));
      assert.deepEqual(await H.step(`${sizeName} H.camera`, H.camera(t.page)), start, 'Forest chip keeps the camera (forests are in view)');
      await H.step(`${sizeName} t.page.click`, t.page.click('[data-kind="Forest"]')); await H.step(`${sizeName} H.settle`, H.settle(t.page));
      await H.step(`${sizeName} t.page.click`, t.page.click('[data-kind="Cold & high"]'));
      await H.step(`${sizeName} t.page.waitForFunction`, t.page.waitForFunction((z) => window.__M.map.getZoom() < z - 2, start.zoom, { timeout: 30000 }).catch(() => {}));   // the zoom-out starts a moment after the click
      await H.step(`${sizeName} H.settle`, H.settle(t.page));
      const moved = await H.step(`${sizeName} H.camera`, H.camera(t.page));
      assert.ok(moved.zoom < start.zoom - 2, 'nothing cold or high nearby: the map zooms out to find some');
      await H.step(`${sizeName} t.close`, t.close());
    });
  }
});
