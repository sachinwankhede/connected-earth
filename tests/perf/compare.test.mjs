// Unit test of compare-lib.mjs with synthetic runs (no browser, no network; #1015 item 9). Run: node --test tests/perf/compare.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { compare, judge, liveJudge } from './compare-lib.mjs';

const run = (v) => ({ phone: { 'first paint (ms)': v.fp, 'requests': v.req ?? 21, 'download (KB)': v.kb ?? 797, 'tap: open place requests': v.tapReq ?? 26 }, desktop: {} });
const side = (vals) => vals.map((x) => run(typeof x === 'number' ? { fp: x } : x));

test('a timing difference without agreement between the pairs is not flagged', () => {
  const j = judge('first paint (ms)', [400, 410, 405, 400, 1500], [600, 405, 410, 395, 640]);   // median 405 vs 600 passes 15% and 20, but only 2 of 5 pairs are worse
  assert.equal(j.flag, '');
});
test('a steady slowdown is flagged', () => {
  const j = judge('first paint (ms)', [400, 410, 405, 400, 395], [520, 530, 525, 510, 540]);
  assert.equal(j.flag, ' ⚠');
  assert.match(j.change, /^\+\d+%/);
});
test('a steady speed-up is flagged better', () => {
  const j = judge('first paint (ms)', [520, 530, 525, 510, 540], [400, 410, 405, 400, 395]);
  assert.equal(j.flag, ' ✓');
});
test('fewer than three pairs never flag a timing difference', () => {
  assert.equal(judge('first paint (ms)', [400, 410], [900, 950]).flag, '');
});
test('small differences are not flagged: under 20 ms, or under 15%', () => {
  assert.equal(judge('first paint (ms)', [100, 100, 100], [118, 118, 118]).flag, '');
  assert.equal(judge('first paint (ms)', [1000, 1000, 1000], [1100, 1100, 1100]).flag, '');
});
test('first-view requests and KB flag above 1 request or 2 KB, and not below', () => {
  assert.equal(judge('requests', [21, 21, 21], [22, 22, 22]).flag, '');
  assert.equal(judge('requests', [21, 21, 21], [23, 23, 23]).flag, ' ⚠');
  assert.equal(judge('download (KB)', [797, 797, 797], [799, 799, 799]).flag, '');
  assert.equal(judge('download (KB)', [797, 797, 797], [830, 830, 830]).flag, ' ⚠');
  assert.equal(judge('download (KB)', [797], [830]).det, true);
});
test('tap request and KB rows are never flagged', () => {
  assert.equal(judge('tap: open place requests', [7, 7, 7], [33, 33, 33]).flag, '');
  assert.equal(judge('tap: open place (KB)', [40, 40, 40], [230, 230, 230]).flag, '');
});
test('the place-with-locals timing is never flagged', () => {
  assert.equal(judge('tap: open place with locals (ms)', [30, 30, 30], [300, 300, 300]).flag, '');
});
test('main against main: noise on one run does not flag', () => {
  const a = side([400, 405, 1200, 402, 399]), b = side([401, 398, 404, 1100, 400]);
  const r = compare(a, b, 'main', 'main');
  assert.equal(r.detWorse, 0); assert.equal(r.timingWorse, 0);
});
test('a seeded slowdown and a seeded extra file are both caught, with the deterministic one counted apart', () => {
  const a = side([400, 405, 402, 401, 399]), b = side([{ fp: 540, kb: 900 }, { fp: 545, kb: 900 }, { fp: 538, kb: 900 }, { fp: 550, kb: 900 }, { fp: 541, kb: 900 }]);
  const r = compare(a, b, 'main', 'slow');
  assert.equal(r.timingWorse, 1); assert.equal(r.detWorse, 1);
  assert.match(r.md, /First view: requests and size \(deterministic\)/);
});
test('a failed run on one side keeps the pairs aligned and the CSV lists every run', () => {
  const a = side([400, 405, 402]), b = [run({ fp: 500 }), null, run({ fp: 505 })];
  const r = compare(a, b);
  assert.match(r.md, /3 and 2 time/);
  assert.equal(r.csv.split('\n')[0], 'side,run,profile,metric,value');
  assert.ok(r.csv.includes('b,3,phone,"first paint (ms)",505'));
  assert.ok(!r.csv.includes('b,2,'));
});
test('duplicate rows are dropped', () => {
  const r = compare([{ phone: { 'stage: Map loaded (ms)': 1, 'map drawn (ms)': 1 } }], [{ phone: { 'stage: Map loaded (ms)': 1, 'map drawn (ms)': 1 } }]);
  assert.ok(!r.md.includes('stage: Map loaded')); assert.ok(r.md.includes('map drawn'));
});
test('no results on one side is said plainly', () => {
  assert.match(compare([], [run({ fp: 1 })]).md, /nothing to compare/);
});

test('live alert: median of the last nights, and never a tap size or a with-locals row (#2331)', () => {
  assert.equal(liveJudge('tap: open place (KB)', 146, [167, 60, 56]).flag, false);
  assert.equal(liveJudge('tap: open place with locals blocked (ms)', 81, [41, 41]).flag, false);
  assert.equal(liveJudge('tap: search mar blocked (ms)', 645, [650, 700, 519]).flag, false);   // worse than last night only
  assert.equal(liveJudge('tap: search mar blocked (ms)', 645, [400, 410, 420]).flag, true);
  assert.equal(liveJudge('download (KB)', 900, []).flag, false);
  assert.equal(liveJudge('download (KB)', 900, [900, 100, 700, 700, 700, 700, 700]).typical, 700);
});
