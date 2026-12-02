// compare.mjs: compares two sets of perf.mjs results (one JSON file per run, from `perf.mjs --runs 1`), side A against side B.
//   node tests/perf/compare.mjs --a out/a --b out/b --label-a main --label-b my-branch --md out/compare.md [--csv out/runs.csv]
// The rules (a first-view tier that is deterministic, paired timing flags, dropped duplicate rows) are in compare-lib.mjs; the per-run values are also written as CSV so the spread can be read without the artifact zip (#1015).
import fs from 'node:fs';
import path from 'node:path';
import { compare } from './compare-lib.mjs';

const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const DIR_A = arg('a'), DIR_B = arg('b'), LA = arg('label-a', 'A'), LB = arg('label-b', 'B'), MD = arg('md', 'compare.md');
const CSV = arg('csv', path.join(path.dirname(MD), 'runs.csv'));
if (!DIR_A || !DIR_B) { console.error('usage: compare.mjs --a DIR --b DIR [--label-a X --label-b Y --md FILE --csv FILE]'); process.exit(2); }

function readRuns(dir) {
  if (!fs.existsSync(dir)) return [];
  const n = (f) => Number(/^run-(\d+)/.exec(f)[1]);
  const runs = [];   // index = run number - 1, so run i of A pairs with run i of B even when a run failed on one side (a hole stays null)
  for (const f of fs.readdirSync(dir).filter((f) => /^run-\d+\.json$/.test(f))) {
    try { runs[n(f) - 1] = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')); } catch (e) { console.error('skipping', f, e.message); }
  }
  return Array.from(runs, (r) => r || null);
}

const r = compare(readRuns(DIR_A), readRuns(DIR_B), LA, LB);
fs.writeFileSync(MD, r.md);
fs.writeFileSync(CSV, r.csv);
console.log(r.md);
