#!/usr/bin/env python3
"""researchlist.py <spec>: research several places in one job (research.py does each one).
  spec = id1,id2,...        those places
  spec = next:N[:prefix]    the next N places in data/ that have no story yet and no research file on the `research` branch,
                            optionally only ids starting with a prefix (wh = World Heritage, np = national parks)
Prints the ids it did. Needs the web (run by the data-gemini-stories workflow (research job))."""
import json, os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(here)
sys.path.insert(0, here); import research
def have():
    r = subprocess.run(['git', 'ls-tree', '--name-only', 'origin/research', 'research/'], capture_output=True, text=True, cwd=ROOT)
    return {os.path.basename(l)[:-3] for l in r.stdout.split() if l.endswith('.md')}
def pick(spec):
    if not spec.startswith('next:'): return [s.strip() for s in spec.split(',') if s.strip()]
    a = spec.split(':'); n = int(a[1]); pre = a[2] if len(a) > 2 else ''
    done = have(); out = []
    sys.path.insert(0, os.path.join(ROOT, 'build')); import journeydata
    order = journeydata.order()[0]
    for i in order:
        if len(out) >= n: break
        p = os.path.join(ROOT, 'data', 'places', i + '.json')
        if not i.startswith(pre) or i in done or not os.path.exists(p) or json.load(open(p)).get('story'): continue
        out.append(i)
    return out
def main(spec, root=ROOT, do=None):
    """Research the places `spec` names. With nothing to research (every place already has its file) it still makes the empty `research/` folder and `research.ids`, so the workflow's save step has something to copy (21 Dec: the hourly run failed there)."""
    ids = pick(spec) if do is None else do; print('places:', ' '.join(ids), flush=True)
    os.makedirs(os.path.join(root, 'research'), exist_ok=True); open(os.path.join(root, 'research.ids'), 'w').write(' '.join(ids))
    for i in ids:
        try: research.main(i)
        except SystemExit as e: print('skipped', i, e)
    return ids

if __name__ == '__main__': main(sys.argv[1])
