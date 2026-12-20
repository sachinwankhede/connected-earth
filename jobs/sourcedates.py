#!/usr/bin/env python3
"""jobs/sourcedates.py: date the source entries of the places' `sources` lists (owner 20 Dec, #1662).
An entry records the day the page was read (`at`). For each entry with no date:
  - a Wikipedia article: read now, so `at` is today and `rev` is the revision read (through lib/wm.py, read-only); if Wikipedia does not answer the entry is left for the next run;
  - any other entry (the GBIF and GloBI home pages of old auto-built places, official sites): nobody recorded when it was read, so `at` is `unknown` (nothing is guessed; owner rule for unknown map points, 14 Dec). Rebuilding the place sets a real date.
Writes `updateplaces` lines ([{"id", "set": {"sources": [...]}}]); writes no data itself. Usage: sourcedates.py --out lines.json [--max 300]."""
import datetime, json, os, re, sys, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))

DAY = re.compile(r'^\d{4}-\d{2}-\d{2}$')
WIKI = re.compile(r'^https://en\.wikipedia\.org/wiki/([^?#]+)$')

def wiki_title(url):
    m = WIKI.match(url or ''); return urllib.parse.unquote(m.group(1)).replace('_', ' ') if m else None

def dated(sources, get, today, revs=None):
    """The sources list with every undated entry dated as above -> (new list, how many entries changed). An entry that has `at` is left as it is, `unknown` included."""
    out = []; n = 0; revs = {} if revs is None else revs
    for s in sources:
        s = dict(s)
        if not s.get('at'):
            t = wiki_title(s.get('url'))
            if t:
                if t not in revs: revs[t] = __import__('speciessource').revision_of(get, t)
                if revs[t]: s['at'] = today; s['rev'] = revs[t]; n += 1
            else: s['at'] = 'unknown'; n += 1
        out.append(s)
    return out, n

def decide(root, get, today, cap):
    """-> (updateplaces lines, counts) for at most `cap` places with an undated entry."""
    import place_inputs
    lines = []; cnt = {'places': 0, 'wikipedia': 0, 'unknown': 0, 'waiting': 0}; revs = {}
    for pid, e in place_inputs.places(root):
        if len(lines) >= cap: break
        src = e.get('sources') or []
        if not any(not x.get('at') for x in src): continue
        new, n = dated(src, get, today, revs)
        cnt['wikipedia'] += sum(1 for a, b in zip(src, new) if not a.get('at') and b.get('rev')); cnt['unknown'] += sum(1 for a, b in zip(src, new) if not a.get('at') and b.get('at') == 'unknown')
        cnt['waiting'] += sum(1 for b in new if not b.get('at'))
        if n: lines.append({'id': pid, 'set': {'sources': new}}); cnt['places'] += 1
    return lines, cnt

def main(argv):
    import wm
    out = argv[argv.index('--out') + 1] if '--out' in argv else 'sourcedates.json'
    cap = int(argv[argv.index('--max') + 1]) if '--max' in argv else 300
    lines, cnt = decide(ROOT, wm.get, datetime.date.today().isoformat(), cap)
    json.dump(lines, open(out, 'w'))
    print('%d places dated: %s' % (cnt['places'], ', '.join('%d %s' % (v, k) for k, v in sorted(cnt.items()) if k != 'places')))

if __name__ == '__main__': main(sys.argv[1:])
