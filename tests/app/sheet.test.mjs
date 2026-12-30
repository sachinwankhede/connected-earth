import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import * as H from './helper.mjs';
import { mockPhotos } from './mockphotos.mjs';

await H.fixtureBuild();   // the fixture build (#787): a change to the real data cannot reach this file

describe('place sheet', () => {
  let browser;
  before(async () => { browser = await H.launch(); });
  after(async () => { await browser.close(); });

  for (const [sizeName, size] of Object.entries(H.SIZES)) {
    test(`${sizeName}: a place opens as just the graph; picking a species brings up its sheet; clearing it takes the sheet away`, async () => {
      const t = await H.open(browser, H.FMAIN, size, { hash: '#stub&e=nparches' });
      const vis = () => t.page.evaluate(() => { const v = (id) => { const e = document.getElementById(id); return !!e && e.getBoundingClientRect().width > 0 && getComputedStyle(e).display !== 'none'; }; return { sheet: v('psheet'), back: v('pbk'), graph: document.querySelectorAll('.node').length }; });
      await H.nodesDrawn(t, 3);
      let s = await vis();
      assert.equal(s.sheet, false, 'no sheet or side panel while nothing is selected'); assert.equal(s.back, true, 'a way back is always there');
      assert.match(await t.page.textContent('#pbk'), /^\u2039 Arches National Park$/);
      await t.page.click('.node >> nth=0'); await H.pause(t.page, 1000);
      s = await vis(); assert.equal(s.sheet, true, 'the species sheet appears'); assert.equal(s.back, true, 'back stays in the same place');
      const picked = await t.page.evaluate(() => ({ lead: document.querySelector('#panel p')?.textContent, sel: document.querySelectorAll('.node.sel,.node.on').length }));
      assert.ok(picked.lead, 'species details shown'); assert.equal(picked.sel, 1, 'exactly one species selected in the graph');
      await t.page.keyboard.press('Escape'); await H.pause(t.page, 500);
      s = await vis(); assert.equal(s.sheet, false, 'sheet goes away'); assert.equal(s.back, true);
      assert.equal(await t.page.evaluate(() => !!document.querySelector('.autotag')), false, 'hand-built place has no auto-generated tag');
      assert.deepEqual(t.errors, []);
      await t.close();
    });

    test(`${sizeName}: the long species description arrives after the sheet opens (one small file per species, fetched once)`, async () => {
      const t = await H.open(browser, H.FMAIN, size, { hash: '#stub&e=yellowstone' });
      await mockPhotos(t.page, { fixture: true });
      let hits = 0; t.page.on('request', (r) => { if (/api\/species\/[a-z0-9-]+\.json/.test(r.url())) hits++; });
      await H.nodesDrawn(t, 3);
      assert.equal(hits, 0, 'nothing is fetched before a species sheet opens');
      await t.page.evaluate(() => [...document.querySelectorAll('.node')].find((n) => /Elk/.test(n.getAttribute('aria-label'))).dispatchEvent(new MouseEvent('click', { bubbles: true })));
      await t.page.waitForFunction(() => { const a = document.querySelector('#panel .about'); return a && a.textContent.length > 40 && a.querySelector('a'); }, null, { timeout: 30000 });
      await t.page.keyboard.press('Escape'); await H.pause(t.page, 300);
      await t.page.evaluate(() => [...document.querySelectorAll('.node')].find((n) => /Bison/.test(n.getAttribute('aria-label'))).dispatchEvent(new MouseEvent('click', { bubbles: true })));
      await t.page.waitForFunction(() => { const a = document.querySelector('#panel .about'); return a && a.textContent.length > 40; }, null, { timeout: 30000 });
      assert.equal(hits, 2, 'one description file per species opened');
      await t.page.keyboard.press('Escape'); await H.pause(t.page, 300);
      await t.page.evaluate(() => [...document.querySelectorAll('.node')].find((n) => /Elk/.test(n.getAttribute('aria-label'))).dispatchEvent(new MouseEvent('click', { bubbles: true })));
      await t.page.waitForFunction(() => { const a = document.querySelector('#panel .about'); return a && a.textContent.length > 40; }, null, { timeout: 30000 });
      assert.equal(hits, 2, 'a species opened again is not fetched again');
      assert.deepEqual(t.errors, []);
      await t.close();
    });

    test(`${sizeName}: a species sheet shows what it eats and what eats it as photo cards, sources and credits tucked away, What if last`, async () => {
      const t = await H.open(browser, H.FMAIN, size, { hash: '#stub&e=yellowstone' });
      await mockPhotos(t.page, { thinPlaces: true, fixture: true });
      await H.nodesDrawn(t, 3);
      await t.page.evaluate(() => [...document.querySelectorAll('.node')].find((n) => /Elk/.test(n.getAttribute('aria-label'))).dispatchEvent(new MouseEvent('click', { bubbles: true })));
      await t.page.waitForSelector('#panel .prow .pmc', { timeout: 30000 });
      const r = await t.page.evaluate(() => {
        const pn = document.getElementById('panel'), top = (e) => e.getBoundingClientRect().top + pn.scrollTop;
        const heads = [...pn.querySelectorAll('h3')].map((h) => h.textContent.replace(/\s*\(\d+\)/, ''));
        const wi = pn.querySelector('.wi'), more = pn.querySelector('details.srcd'), last = pn.lastElementChild;
        return { heads, whatIfLast: last === wi, moreClosed: !!more && !more.open, moreBeforeWhatIf: top(more) < top(wi), cards: pn.querySelectorAll('.prow .pmc').length };
      });
      await t.page.waitForFunction(() => document.querySelector('#panel .art.hasph img'), null, { timeout: 30000 });
      await t.page.waitForFunction(() => !document.getElementById('where-else'), null, { timeout: 30000 });   // the places of the species come in a small file of their own
      const lay = await t.page.evaluate(() => { const a = document.querySelector('#panel .art').getBoundingClientRect(), l = document.querySelector('#panel .latin').getBoundingClientRect(); return { photoLeft: a.right <= l.left, close: !!document.querySelector('.pclose'), found: [...document.querySelectorAll('#panel h3')].some((h) => /^Also found in \d+ other place/.test(h.textContent)) }; });
      assert.ok(lay.photoLeft, 'photo on the left, details on the right'); assert.equal(lay.close, false, 'no close button'); assert.ok(lay.found, 'Also found in is a row of places');
      await t.page.waitForFunction(() => [...document.querySelectorAll('#panel .pph[data-eid]')].some((x) => x.querySelector('img')), null, { timeout: 30000 });
      const placePhotos = await t.page.evaluate(() => { const c = [...document.querySelectorAll('#panel .pph[data-eid]')]; return { total: c.length, images: c.filter((x) => x.querySelector('img')).length, placeholders: c.filter((x) => !x.querySelector('img') && x.querySelector('svg')).length }; });
      assert.ok(placePhotos.images > 0 && placePhotos.placeholders > 0, 'approved place photos show while missing ones keep their icons');
      assert.deepEqual(r.heads.slice(0, 2), ['What Elk eats', 'What eats Elk']); assert.ok(r.whatIfLast, 'What if is the last thing'); assert.ok(r.moreClosed && r.moreBeforeWhatIf);
      await t.page.waitForFunction(() => [...document.querySelectorAll('#panel .prow .pmc .pph')].some((x) => x.querySelector('img')), null, { timeout: 30000 });
      const speciesPhotos = await t.page.evaluate(() => { const c = [...document.querySelectorAll('#panel .prow .pmc .pph')]; return { total: c.length, images: c.filter((x) => x.querySelector('img')).length, placeholders: c.filter((x) => !x.querySelector('img') && x.querySelector('svg')).length }; });
      assert.ok(speciesPhotos.images > 0 && speciesPhotos.placeholders > 0, 'approved species photos show while missing ones keep their icons');
      // tapping a neighbour moves the selection to it
      const before = await t.page.evaluate(() => document.querySelector('#panel h2, #prow .stt').textContent);
      await t.page.evaluate(() => document.querySelectorAll('#panel .prow')[1].querySelector('.pmc').click()); await H.pause(t.page, 800);
      const after = await t.page.evaluate(() => document.querySelector('#prow .stt').textContent);
      assert.notEqual(after, before, 'selection moved to the tapped species');
      if (sizeName === 'phone') {
        const h = () => t.page.evaluate(() => Math.round(document.getElementById('psheet').getBoundingClientRect().height));
        await H.pause(t.page, 2000); const full = await h(); await t.page.click('.pchev');
        await t.page.waitForFunction(() => document.getElementById('psheet').getBoundingClientRect().height < 100, null, { timeout: 5000 }).catch(() => {});
        const hh = await h(); assert.ok(hh < 100, 'the chevron collapses the sheet to its top line: ' + hh + ' ' + await t.page.evaluate(() => document.getElementById('psheet').className));
        await t.page.click('#phead');
        await t.page.waitForFunction((f) => document.getElementById('psheet').getBoundingClientRect().height > f - 5, full, { timeout: 5000 }).catch(() => {});
        assert.ok((await h()) > full - 5, 'tapping the top line opens it again');
      }
      assert.deepEqual(t.errors, []); await t.close();
    });

    test(`${sizeName}: picking an environment item shows the environment so the selection is visible`, async () => {
      const t = await H.open(browser, H.FMAIN, size, { hash: '#stub&pg=yellowstone' });
      await t.page.waitForSelector('#pgraph .pn', { timeout: 60000 });
      const env = await t.page.evaluate(() => { const c = document.querySelector('.prow .pmc[data-pnode]'); return [...document.querySelectorAll('#pview h3')].find((h) => /^Environment/.test(h.textContent)).nextElementSibling.querySelector('[data-pnode]').getAttribute('data-pnode'); });
      await t.page.click(`#pview [data-pnode="${env}"]`); await H.pause(t.page, 2500);
      const r = await t.page.evaluate(() => { const n = document.querySelector('.node.sel,.node.on'); const b = n && n.getBoundingClientRect(); return { shown: !!n && b.width > 0, env: document.getElementById('env').getAttribute('aria-pressed'), sheet: document.getElementById('psheet').getBoundingClientRect().width > 0 }; });
      assert.equal(r.env, 'true'); assert.ok(r.shown, 'the selected environment item is on the graph'); assert.ok(r.sheet);
      assert.deepEqual(t.errors, []); await t.close();
    });

    test(`${sizeName}: the graph has no toolbar until it is moved; the environment is always shown; sharing lives on the place page`, async () => {
      const t = await H.open(browser, H.FMAIN, size, { hash: '#stub&e=yellowstone' });
      await H.nodesDrawn(t, 3); await H.pause(t.page, 1500);
      const vis = () => t.page.evaluate(() => { const v = (id) => { const e = document.getElementById(id); return !!e && e.getBoundingClientRect().width > 0 && getComputedStyle(e).display !== 'none'; }; return { env: v('env'), web: v('vt'), more: v('moreb'), share: v('share'), key: v('kbtn'), fit: v('fit'), bar: v('webctl'), cap: v('gcap'), sun: [...document.querySelectorAll('.node')].some((n) => /Sunlight/.test(n.getAttribute('aria-label')) && n.getBoundingClientRect().width > 0) }; });
      let s = await vis();
      assert.deepEqual([s.env, s.web, s.more, s.share, s.key, s.fit, s.bar], [false, false, false, false, false, false, false], 'no buttons on a fresh graph'); assert.ok(s.cap && s.sun, 'caption and environment shown');
      await t.page.mouse.move(size.width / 2, size.height / 2); await t.page.mouse.wheel(0, -500); await H.pause(t.page, 800);
      s = await vis(); assert.ok(s.fit, 'Fit appears once the graph has been moved'); await t.page.click('#fit'); await H.pause(t.page, 900);
      s = await vis(); assert.equal(s.fit, false, 'and goes away once it is back');
      await t.page.evaluate(() => window.__M.showPlace('yellowstone')); await t.page.waitForSelector('#pgraph .pn', { timeout: 60000 });
      assert.ok(await t.page.evaluate(() => !!document.querySelector('#pview .shbtn')), 'place page has a share icon');
      assert.ok(await t.page.evaluate(() => !!document.querySelector('#pview details.srcd summary') && /Sources & credits/.test(document.querySelector('#pview details.srcd summary').textContent)), 'and the shared footer');
      assert.deepEqual(t.errors, []); await t.close();
    });

    test(`${sizeName}: auto-generated places show no tag (the flag stays in the data)`, async () => {
      const t = await H.open(browser, H.FMAIN, size, { hash: '#stub&e=ribeavertail' });
      assert.equal(await t.page.evaluate(() => !!document.querySelector('.autotag')), false);
      assert.ok(await t.page.evaluate(() => !document.getElementById('webview').hidden), 'the place opened');
      assert.deepEqual(t.errors, []);
      await t.close();
    });
  }
});

describe('peek card swipe (#746)', () => {
  let browser;
  before(async () => { browser = await H.launch(); });
  after(async () => { await browser.close(); });

  async function drag(t, dx, dy) {
    const cdp = await t.page.context().newCDPSession(t.page);
    await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: true });
    const box = await t.page.locator('#peek h2').boundingBox(), x = box.x + 10, y = box.y + 5;
    const at = (type, i) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x: x + (dx * i) / 8, y: y + (dy * i) / 8 }] });
    await at('touchStart', 0); for (let i = 1; i <= 8; i++) await at('touchMove', i); await at('touchEnd', 8);
    await H.pause(t.page, 500);
  }
  const card = (t) => t.page.evaluate(() => { const p = document.getElementById('peek'); return { open: !p.hidden, moved: p.style.transform, mapview: !document.getElementById('mapview').hidden }; });

  test('phone: a long drag down closes the card; a short drag, a drag up and a sideways drag leave it open and in place', async () => {
    const t = await H.open(browser, H.FMAIN, H.SIZES.phone, { hash: '#p=yellowstone' });
    await t.page.waitForSelector('#peek:not([hidden]) h2');
    for (const [dx, dy, what] of [[0, 30, 'short drag'], [0, -80, 'drag up'], [120, 10, 'sideways drag']]) {
      await drag(t, dx, dy);
      assert.deepEqual(await card(t), { open: true, moved: '', mapview: true }, what);
    }
    await drag(t, 0, 90);
    assert.deepEqual(await card(t), { open: false, moved: '', mapview: true }, 'long drag down');
    assert.deepEqual(t.errors, []);
    await t.close();
  });

  test('desktop: a drag does not close the floating card', async () => {
    const t = await H.open(browser, H.FMAIN, H.SIZES.desktop, { hash: '#p=yellowstone' });
    await t.page.waitForSelector('#peek:not([hidden]) h2');
    await drag(t, 0, 90);
    assert.equal((await card(t)).open, true);
    await t.close();
  });
});
