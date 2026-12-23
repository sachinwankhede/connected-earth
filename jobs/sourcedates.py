#!/usr/bin/env python3
"""jobs/sourcedates.py: date the source entries of the places' `sources` lists (owner 20 Dec, #1662).
An entry records the day the page was read (`at`). For each entry with no date:
  - a Wikipedia article: read now, so `at` is today and `rev` is the revision read (through lib/wm.py, read-only); if Wikipedia does not answer the entry is left for the next run;
  - an `unknown` official page (UNESCO, nps.gov: a host in lib/allowed_sources.json) is read again; when it answers, `at` is today (#2146)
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
                elif __import__('speciessource').page_missing(get, t): s['at'] = 'unknown'; n += 1   # #1935: the page does not exist (a guessed title): nobody can say when it was read, so it is `unknown`, not left blank for ever
            else: s['at'] = 'unknown'; n += 1
        out.append(s)
    return out, n

def rereadable(s):
    """An `unknown` entry that a job can really read now (#2146): not Wikipedia (dated through its revision) and not the GBIF or GloBI home pages (`regenerate` dates those when it reads them), so an official page such as UNESCO or nps.gov."""
    return s.get('at') == 'unknown' and bool(s.get('url')) and not wiki_title(s['url']) and not str(s.get('title') or '').startswith(('GBIF', 'GloBI'))

def reread(sources, page, today):
    """The sources list with each rereadable `unknown` entry dated `today` when `page(url)` answers (True), else left `unknown` -> (new list, how many changed). Only a page that really answered gets a day."""
    out = []; n = 0
    for s in sources:
        s = dict(s)
        if rereadable(s) and page(s['url']): s['at'] = today; n += 1
        out.append(s)
    return out, n

def fetch_page(url):
    """True when lib/fetch.py gets the page (it refuses a host that is not in lib/allowed_sources.json)."""
    import fetch
    try: return len(fetch.fetch_bytes(url, timeout=30)) > 0
    except Exception as e: print('no answer from %s: %s' % (url, e)); return False   # say why, so a blocked site can be told from a dead link (#2146)

MAX_BYTES = 100000   # the lines travel to the next workflow step in one environment variable, which Linux limits to 128 KB (batch 3 of 20 Dec failed with 'Argument list too long')

def decide(root, get, today, cap, max_bytes=MAX_BYTES, page=None):
    """-> (updateplaces lines, counts) for at most `cap` places with an undated entry, and no more than `max_bytes` of lines."""
    import place_inputs
    lines = []; size = 0; cnt = {'places': 0, 'wikipedia': 0, 'unknown': 0, 'waiting': 0}; revs = {}
    for pid, e in place_inputs.places(root):
        if len(lines) >= cap or size >= max_bytes: break
        src = e.get('sources') or []
        if not any(not x.get('at') or (page and rereadable(x)) for x in src): continue
        new, n = dated(src, get, today, revs)
        if page: new, m = reread(new, page, today); n += m; cnt['reread'] = cnt.get('reread', 0) + m
        cnt['wikipedia'] += sum(1 for a, b in zip(src, new) if not a.get('at') and b.get('rev')); cnt['unknown'] += sum(1 for a, b in zip(src, new) if not a.get('at') and b.get('at') == 'unknown')
        cnt['waiting'] += sum(1 for b in new if not b.get('at'))
        if n: lines.append({'id': pid, 'set': {'sources': new}}); cnt['places'] += 1; size += len(json.dumps(lines[-1]))
    return lines, cnt

def main(argv):
    import wm
    out = argv[argv.index('--out') + 1] if '--out' in argv else 'sourcedates.json'
    cap = int(argv[argv.index('--max') + 1]) if '--max' in argv else 300
    lines, cnt = decide(ROOT, wm.get, datetime.date.today().isoformat(), cap, page=fetch_page)
    json.dump(lines, open(out, 'w'))
    print('%d places dated: %s' % (cnt['places'], ', '.join('%d %s' % (v, k) for k, v in sorted(cnt.items()) if k != 'places')))

if __name__ == '__main__': main(sys.argv[1:])
