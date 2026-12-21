#!/usr/bin/env python3
"""jobs/deadlinks.py: find the real Wikipedia article of a place whose Wikipedia source link points at a page that does not exist (#1947, #1662).
Those links were built by pasting the park name into an address (the old auto-build path), and the page they name does not exist (jobs/sourcedates.py recorded them as `unknown`). For each such place of main (pilot places are paused, #1443) this searches Wikipedia in the place's state the way jobs/wikinames.py does (a park-word title, a close name, within 80 km: `wikinames.choose`) and, when exactly that finds a page, writes the `updateplaces` line that gives the place the real article: the Wikipedia source entry (title, address, the day and revision read) and `imgwiki`. A place with no close match loses the dead entry when it keeps another source (a link to a page that does not exist is a false citation), else it is left as it is; either way it is listed in the report. The name never changes.
Needs Wikipedia (read-only, through lib/wm.py): runs in a GitHub job. Usage: deadlinks.py --out lines.json --report report.md [--max 60] [--pilot]"""
import argparse, datetime, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))

def dead_sources(place, get, speciessource):
    """The index and title of each Wikipedia source entry of `place` that is `unknown` and whose page does not exist."""
    out = []
    for i, s in enumerate(place.get('sources') or []):
        t = str(s.get('title') or '')
        if t.startswith('Wikipedia:') and s.get('at') == 'unknown':
            title = t.split(':', 1)[1].strip()
            if speciessource.page_missing(get, title): out.append((i, title))
    return out

def lines(root, today, get, lookup, choose, revision_of, speciessource, wurl, base, limit=60, pilot=False):
    """-> ([updateplaces lines], [report rows]). A place with no close match is only reported."""
    out, rep = [], []
    for f in sorted(glob.glob(os.path.join(root, 'data', 'places', '*.json'))):
        if os.path.basename(f) in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        p = json.load(open(f, encoding='utf-8'))
        if (p.get('stage') == 'pilot') != bool(pilot): continue
        if not any(str(s.get('title') or '').startswith('Wikipedia:') and s.get('at') == 'unknown' for s in p.get('sources') or []): continue
        dead = dead_sources(p, get, speciessource)
        if not dead: continue
        if len(out) + len(rep) >= limit: break
        place = str(p.get('place') or ''); state = place[:-5] if place.endswith(', USA') else None
        if not state: rep.append((p['id'], 'not a US place: left as it is')); continue
        pg, note = choose(p['name'], state, p['lat'], p['lon'], lookup(p['name'], state))
        if not pg:
            keep = [x for j, x in enumerate(p['sources']) if j not in {i for i, _ in dead}]
            if keep:   # a dead link is a false citation (#1947): with no real article it goes, and the place keeps its other sources
                out.append({'id': p['id'], 'set': {'sources': keep}}); rep.append((p['id'], 'REMOVED the dead link %s (%s)' % ('; '.join(t for _, t in dead), note)))
            else: rep.append((p['id'], note + ' (no other source: left as it is)'))
            continue
        rev = revision_of(get, pg['title'])
        if not rev: rep.append((p['id'], 'found %r but Wikipedia gave no revision' % pg['title'])); continue
        srcs = [dict(s) for s in p['sources']]
        i = dead[0][0]; srcs[i] = {'title': 'Wikipedia: ' + base(pg['title']), 'url': wurl(pg['title']), 'at': today, 'rev': rev}
        out.append({'id': p['id'], 'set': {'sources': srcs, 'imgwiki': pg['title']}}); rep.append((p['id'], 'now %r (%s)' % (pg['title'], note or 'close name, same state, within 80 km')))
    return out, rep

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--out', required=True); a.add_argument('--report', required=True); a.add_argument('--max', type=int, default=60); a.add_argument('--pilot', action='store_true'); a = a.parse_args()
    import wm, speciessource, wikinames
    wikinames.wm = wm
    ls, rep = lines(ROOT, datetime.date.today().isoformat(), wm.get, wikinames.lookup, wikinames.choose, speciessource.revision_of, speciessource, wikinames.wurl, wikinames.base, a.max, a.pilot)
    json.dump(ls, open(a.out, 'w'))
    open(a.report, 'w').write('# Dead Wikipedia links: %d places given a real article, %d left\n\n| Place | Result |\n|---|---|\n' % (len(ls), len(rep) - len(ls)) + '\n'.join('| %s | %s |' % r for r in rep) + '\n')
    print('%d places given a real article, %d left as they are' % (len(ls), len(rep) - len(ls)))
