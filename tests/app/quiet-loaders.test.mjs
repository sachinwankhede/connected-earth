import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import * as H from './helper.mjs';
await H.fixtureBuild();   // the fixture build (#787)

// #1951 (loading tiers, ARCHITECTURE-APP.md): the state outlines start in the quiet time after the map, but not after a first touch, and a state asked for still loads them.
describe('quiet-time loaders', () => {
  let browser;
  before(async () => { browser = await H.launch(); });
  after(async () => { await browser.close(); });
  const wait = (page, ms) => page.waitForTimeout(ms);

  test('with no touch the state outlines load by themselves a few seconds after the map', async () => {
    const t = await H.open(browser, H.FMAIN, H.SIZES.desktop);
    await t.page.waitForFunction(() => window.__M && window.__M.statesP, null, { timeout: 40000 });   // the 9 s timer starts the release; the outlines follow 4 s later
    await t.close();
  });

  test('after a first touch the outlines are not started by the timer', async () => {
    const t = await H.open(browser, H.FMAIN, H.SIZES.desktop);
    await t.page.mouse.click(5, 5);   // a touch before the quiet time
    await wait(t.page, 7000);
    assert.equal(await t.page.evaluate(() => !!window.__M.statesP), false, 'the quiet-time timer skips after a first touch');
    assert.deepEqual(t.errors, []);
    await t.close();
  });
});
