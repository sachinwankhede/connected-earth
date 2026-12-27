// compare-lib.mjs: the rules of compare.mjs as plain functions (no files, no browser), so a unit test can feed them synthetic runs (#1015, item 9).
// Two tiers (independent evaluation of 17 Nov, #1015):
//   deterministic: first-view requests and KB. They are stable (at most 2 KB apart in 39 comparisons), so a rise of more than 1 request or 2 KB is a real flag and stops a merge.
//   timing: noisy on a shared runner. A flag needs the median to be worse by more than 15% and 20 AND run i of B to be worse than run i of A in at least 80% of the pairs. Informational until calibrated (#1015 item 5).
import { INITIAL_STAGE_DEFINITIONS } from './metrics.mjs';

export const DET_NAMES = ['requests', 'download (KB)', 'Wikipedia requests'];
export const DET_REQUESTS = 1, DET_KB = 2;      // a rise above this in the first view is a flag
export const PAIR_SHARE = 0.8, REL = 0.15, ABS = 20;
// rows that repeat another row or cannot flag (evaluation, answer 4): dropped from the comparison
export const DUPLICATES = new Set(['stage: First contentful paint (ms)', 'stage: Map loaded (ms)', 'tap: cards tried before locals (ms)', 'tap: cards tried before locals blocked (ms)', 'tap: cards tried before locals requests', 'tap: cards tried before locals (KB)', 'tap: cards tried before locals local files', 'tap: cards tried before locals local files (KB)']);
const RETURNING_LABELS = { fcp: 'First contentful paint', domInteractive: 'DOM interactive', load: 'Load event', mapLoaded: 'Map loaded', blockingMs: 'Blocking time before map loaded' };

export const median = (xs) => { xs = xs.filter(Number.isFinite).sort((p, q) => p - q); return xs.length ? xs[Math.floor(xs.length / 2)] : null; };

// one flat { metric name -> number } per profile of one run result
export function flatten(s) {
  const m = {};
  for (const [k, v] of Object.entries(s)) if (typeof v === 'number') m[k] = v;
  const phases = (s.initialLoad && s.initialLoad.phases) || {};
  for (const [k, v] of Object.entries(phases)) if (v && Number.isFinite(v.p50)) m['stage: ' + INITIAL_STAGE_DEFINITIONS[k].label + ' (ms)'] = v.p50;
  const lt = s.initialLoad && s.initialLoad.longTasks;
  if (lt && lt.blockingMs && Number.isFinite(lt.blockingMs.p50)) m['long-task blocking before first photo (ms)'] = lt.blockingMs.p50;
  const rv = s.returning && s.returning.metrics;
  if (rv) for (const [k, label] of Object.entries(RETURNING_LABELS)) if (rv[k] && Number.isFinite(rv[k].p50)) m['returning: ' + label + ' (ms)'] = rv[k].p50;
  for (const [k, v] of Object.entries(s.navigation || {})) if (v && Number.isFinite(v.p50)) m['open: ' + k + ' (ms)'] = v.p50;
  return m;
}

// "tap:" request, KB and local-file rows count whatever starts in the second after the click, including the background download of the local places: they differ between runs of the same code, so they are shown and never flagged
export const isDeterministic = (n) => DET_NAMES.includes(n);
export const isTapCount = (n) => /^tap: .*(requests|\(KB\)|local files)/.test(n);
// the one tap that exists to find out how many cards are tapped before the local places load: its time depends on that race, so it is shown and never flagged
export const isRace = (n) => /with locals/.test(n);

// The nightly live-site alert (perf.mjs, #2331): one night is compared with the median of the last LIVE_NIGHTS nights, not with the night before,
// and the rows perf-ab never flags (tap counts and sizes, "with locals") are not flagged here either.
export const LIVE_NIGHTS = 5;
export function liveJudge(name, value, earlier) {
  const xs = earlier.filter((x) => x != null).slice(-LIVE_NIGHTS).sort((a, b) => a - b);
  const m = xs.length >> 1;
  const typical = !xs.length ? null : xs.length % 2 ? xs[m] : (xs[m - 1] + xs[m]) / 2;
  const change = value != null && typical ? (value - typical) / typical : null;
  const flag = change != null && !isTapCount(name) && !isRace(name) && change > 0.15 && value - typical > 20;
  return { typical, change, flag };
}

// verdict for one metric: a = values of A per run, b = values of B per run (index = run number; a missing run is null)
export function judge(name, a, b) {
  const av = median(a), bv = median(b);
  const out = { name, av, bv, amin: null, amax: null, bmin: null, bmax: null, flag: '', det: false, change: '' };
  const fin = (xs) => xs.filter(Number.isFinite);
  const fa = fin(a), fb = fin(b);
  if (fa.length) { out.amin = Math.min(...fa); out.amax = Math.max(...fa); }
  if (fb.length) { out.bmin = Math.min(...fb); out.bmax = Math.max(...fb); }
  if (av == null || bv == null) return out;
  const diff = bv - av, d = av > 0 ? diff / av : null;
  if (d != null) out.change = (d > 0 ? '+' : '') + Math.round(d * 100) + '%';
  if (isDeterministic(name)) {
    out.det = true;
    const limit = name === 'download (KB)' ? DET_KB : DET_REQUESTS;
    if (diff > limit) out.flag = ' ⚠';
    else if (diff < -limit) out.flag = ' ✓';
  } else if (!isTapCount(name) && !isRace(name) && d != null) {
    const pairs = [];
    for (let i = 0; i < Math.min(a.length, b.length); i++) if (Number.isFinite(a[i]) && Number.isFinite(b[i])) pairs.push(b[i] - a[i]);
    const worse = pairs.filter((x) => x > 0).length, better = pairs.filter((x) => x < 0).length;
    const share = (k) => pairs.length >= 3 && k / pairs.length >= PAIR_SHARE;
    if (d > REL && diff > ABS && share(worse)) out.flag = ' ⚠';
    else if (d < -REL && diff < -ABS && share(better)) out.flag = ' ✓';
  }
  if (out.flag) out.change += out.flag;
  return out;
}

const fmt = (v) => (v == null ? 'n/a' : Math.round(v).toString());
const range = (v, lo, hi) => (v == null ? 'n/a' : lo === hi ? fmt(v) : `${fmt(v)} (${fmt(lo)}–${fmt(hi)})`);

// runsA, runsB: arrays of run results ({ phone, desktop }), in run order. Returns { md, csv, detWorse, timingWorse, better }
export function compare(allA, allB, LA = 'A', LB = 'B') {
  const runsA = allA, runsB = allB;   // arrays by run number; a failed run is null
  const countA = allA.filter(Boolean).length, countB = allB.filter(Boolean).length;
  let md = `## Perf comparison: ${LA} (A) vs ${LB} (B)\n\nA and B were measured ${countA} and ${countB} time(s), alternating on the same runner and served the same way, so only the difference between them is meaningful; absolute numbers are not comparable with live-site runs. Phone: 4x slower CPU, 1.6 Mbps, 150 ms latency. Desktop: no throttling. Lower is better. Each cell is the median, with the lowest and highest run in brackets.\n\n**Two tiers (#1015).** *First view, requests and size:* stable, so ⚠ means B has more than ${DET_REQUESTS} request or ${DET_KB} KB more than A and it stops a merge. *Timing:* noisy on a shared runner, so ⚠ means the median is more than 15% and 20 worse **and** B was worse than A in at least 80% of the paired runs (run i of A against run i of B, at least 3 pairs); it is informational until the thresholds are calibrated. The \`tap:\` request, KB and local-file rows and the \`open place with locals\` rows are shown but never flagged (they count or wait for a background download that races with the click; the page is now quiet before the first tap, but the rows stay informational until a calibration run shows them stable).\n`;
  const csv = ['side,run,profile,metric,value'];
  let detWorse = 0, timingWorse = 0, better = 0;
  if (!countA || !countB) md += `\nNo results on one side (A: ${countA}, B: ${countB}), so there is nothing to compare.\n`;
  else {
    for (const [side, runs] of [['a', runsA], ['b', runsB]]) runs.forEach((r, i) => ['phone', 'desktop'].forEach((profile) => {
      if (r && r[profile]) for (const [k, v] of Object.entries(flatten(r[profile]))) csv.push(`${side},${i + 1},${profile},"${k.replace(/"/g, '""')}",${v}`);
    }));
    for (const profile of ['phone', 'desktop']) {
      const col = (runs) => runs.map((r) => (r && r[profile] ? flatten(r[profile]) : {}));
      const a = col(runsA), b = col(runsB);
      const names = [...new Set([...a, ...b].flatMap((x) => Object.keys(x)))].filter((n) => !DUPLICATES.has(n));
      const rows = names.map((n) => judge(n, a.map((x) => (x[n] == null ? NaN : x[n])), b.map((x) => (x[n] == null ? NaN : x[n]))));
      const table = (list) => list.map((r) => `| ${r.name} | ${range(r.av, r.amin, r.amax)} | ${range(r.bv, r.bmin, r.bmax)} | ${r.change} |\n`).join('');
      for (const r of rows) { if (r.flag === ' ⚠') { if (r.det) detWorse++; else timingWorse++; } if (r.flag === ' ✓') better++; }
      md += `\n### ${profile}\n\n**First view: requests and size (deterministic)**\n\n| Metric | ${LA} (A) | ${LB} (B) | Change |\n|---|---:|---:|---:|\n${table(rows.filter((r) => r.det))}\n**Timing and the rest**\n\n| Metric | ${LA} (A) | ${LB} (B) | Change |\n|---|---:|---:|---:|\n${table(rows.filter((r) => !r.det))}`;
    }
    md += `\n${detWorse} first-view request or size flag(s) worse (these stop a merge); ${timingWorse} timing flag(s) worse and ${better} flagged better (informational).\n`;
  }
  return { md, csv: csv.join('\n') + '\n', detWorse, timingWorse, better };
}
