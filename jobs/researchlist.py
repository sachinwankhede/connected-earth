#!/usr/bin/env python3
"""researchlist.py <spec>: research several places in one job (research.py does each one).
  spec = id1,id2,...        those places
  spec = next:N[:prefix]    the next N places (main first, then pilot) in data/ that have no story yet and no research file on the `research` branch,
                            optionally only ids starting with a prefix (wh = World Heritage, np = national parks)
Prints the ids it did. Needs the web (run by the data-gemini-stories workflow (research job))."""
import json, os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(here)
sys.path.insert(0, here); import research
def have():
    r = subprocess.run(['git', 'ls-tree', '--name-only', 'origin/research', 'research/'], capture_output=True, text=True, cwd=ROOT)
    return {os.path.basename(l)[:-3] for l in r.stdout.split() if l.endswith('.md')}
def read_at(pid):
    """When the research file was last written on the `research` branch (seconds), 0 when unknown."""
    r = subprocess.run(['git', 'log', '-1', '--format=%ct', 'origin/research', '--', 'research/%s.md' % pid], capture_output=True, text=True, cwd=ROOT)
    return int(r.stdout.strip() or 0)
def stale():
    """Ids whose research file has no article text, or text with no revision, although the place now names one with its revision: read again, first (23 Dec)."""
    import gemini_stories as g
    out = []
    for pid in sorted(have()):
        f = os.path.join(ROOT, 'data', 'places', pid + '.json')
        if not os.path.exists(f): continue
        with open(f, encoding='utf-8') as h: p = json.load(h)
        if p.get('story') or not any('wikipedia.org/wiki/' in str(s.get('url')) and s.get('rev') for s in p.get('sources') or []): continue
        r = subprocess.run(['git', 'show', 'origin/research:research/%s.md' % pid], capture_output=True, text=True, cwd=ROOT)
        a = g.article_read(r.stdout)
        named = [str(s.get('title')).split(': ', 1)[-1] for s in p.get('sources') or [] if 'wikipedia.org/wiki/' in str(s.get('url')) and s.get('rev')]
        if not a or a[1] is None or not g.names_read(r.stdout) & set(named): out.append(pid)   # no revision: a file from before #1795, read again (Yellowstone, Davidsonville, 24 Dec)
    return sorted(out, key=read_at)   # the longest unread first: a file that stays stale must not keep a later one waiting (Yellowstone, 24 Dec)
def pick(spec):
    if not spec.startswith('next:'): return [s.strip() for s in spec.split(',') if s.strip()]
    a = spec.split(':'); n = int(a[1]); pre = a[2] if len(a) > 2 else ''
    done = have(); out = [i for i in stale() if i.startswith(pre)][:n]
    sys.path.insert(0, os.path.join(ROOT, 'build')); import journeydata
    main_ids, pilot_ids = journeydata.order()
    order = list(main_ids) + list(pilot_ids)   # main first; a pilot park needs a story to reach main (#1478)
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
