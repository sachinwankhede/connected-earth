#!/usr/bin/env python3
"""jobs/deadlinks.py: find the real Wikipedia article of a place whose Wikipedia source link points at a page that does not exist (#1947, #1662), and replace a source that is a Wikipedia list page ("List of Missouri state parks") by the place's own article (#1982).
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

LIST_TITLE = re.compile(r'^Wikipedia:\s*(List|Lists|Index|Outline) of\b', re.I)

def wiki_title(entry):
    """The article a Wikipedia source entry points at, read from its address ("https://en.wikipedia.org/wiki/Hawn_State_Park" gives "Hawn State Park"; the entry title drops a bracket like "(Idaho)", so it cannot tell two articles apart), else ''."""
    import urllib.parse
    e = entry or {}
    if not str(e.get('title') or '').startswith('Wikipedia:'): return ''
    u = str(e.get('url') or '')
    if '/wiki/' in u: return urllib.parse.unquote(u.split('/wiki/', 1)[1].split('#')[0]).replace('_', ' ')
    return str(e['title']).split(':', 1)[1].strip()

def disambiguation(get, titles):
    """The titles (as asked) that Wikipedia says are disambiguation pages, not articles (#2003): 50 a call, redirects followed. A title the web does not answer is not listed."""
    import urllib.parse
    out = set(); ts = sorted({t for t in titles if t})
    for i in range(0, len(ts), 50):
        b = ts[i:i + 50]
        d = get('https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&prop=pageprops&ppprop=disambiguation&titles=' + urllib.parse.quote('|'.join(b)))
        q = (d or {}).get('query') or {}; redir = {}
        for k in ('normalized', 'redirects'):
            for r in q.get(k, []): redir[r['from']] = r['to']
        dis = {p.get('title') for p in (q.get('pages') or {}).values() if 'disambiguation' in (p.get('pageprops') or {})}
        for x in b:
            y = x
            for _ in range(5):
                if y in redir: y = redir[y]
            if y in dis: out.add(x)
    return out

def opening_texts(get, titles):
    """{title as asked: the first 400 characters of the page's intro}, 20 titles a request (one request a title ran past the workflow's 30 minutes). Redirects are followed; a page that does not exist is left out."""
    import urllib.parse
    out = {}
    for i in range(0, len(titles), 20):
        b = titles[i:i + 20]
        d = get('https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&prop=extracts&exintro=1&explaintext=1&exlimit=20&titles=' + urllib.parse.quote('|'.join(b)))
        q = (d or {}).get('query') or {}; redir = {}
        for k in ('normalized', 'redirects'):
            for r in q.get(k, []): redir[r['from']] = r['to']
        got = {p.get('title'): p.get('extract', '')[:400] for p in (q.get('pages') or {}).values() if 'missing' not in p}
        for x in b:
            y = x
            for _ in range(5):
                if y in redir: y = redir[y]
            if y in got: out[x] = got[y]
    return out

def list_sources(place, disamb=()):
    """The indexes of the Wikipedia source entries of `place` whose page is a list ("List of Missouri state parks", #1982) or a disambiguation page ("Harriman State Park may refer to", #2003), which say nothing about the place itself."""
    return [i for i, s in enumerate(place.get('sources') or []) if LIST_TITLE.match(str(s.get('title') or '')) or (wiki_title(s) and wiki_title(s) in disamb)]

SPECIES = re.compile(r'\b(species|subspecies|genus|reef|wetlands?|reserve|sanctuary|archipelago|ancient|rock|region|protected area|world heritage|seashore|monument|mountains?|range)\b', re.I)   # what a real source of a place speaks of

def _words(text): return re.findall(r'[a-z0-9]+', str(text or '').lower().replace("'", '').replace('’', ''))

def namesake(title, name):
    """The title is made only of words from the place's name ("Raymond", "Pickett"): the page may have been picked from the name alone, so its text is checked."""
    t = _words(title.split(' (')[0]); n = _words(name)
    return bool(t) and set(t) <= set(n)

def wrong_sources(place, pages):
    """The indexes of a park's Wikipedia source entries whose page is about something else ("Raymond", "Pickett" for a park of that name, #1969): the title is made of the place's name, has no park word, and the opening text speaks of no park, natural feature, protected site or species. Any other article (a species the park lists, the place under another name) is a real source and stays. `pages(title)` gives the page's opening text, or None when it cannot be read (then the entry is kept)."""
    import wikinames as W
    out = []
    if not place.get('park'): return out
    for i, s in enumerate(place.get('sources') or []):
        t = wiki_title(s)
        if not t or W.TYPE.search(t) or not namesake(t, place.get('name')): continue
        x = pages(t)
        if x and not (W.TYPE.search(x) or W.PARKTEXT.search(x) or W.FEATURE.search(x) or SPECIES.search(x)): out.append(i)
    return out

def fix_wrong(place, bad, get, lookup, choose, revision_of, wurl, base, today):
    """-> (changes or None, report text): the wrong entries go and the place's own article is looked for. With none found the page name (`imgwiki`, which the writer requires) stays."""
    keep = [dict(s) for j, s in enumerate(place.get('sources') or []) if j not in bad]
    wrong = ', '.join(wiki_title(place['sources'][j]) for j in bad)
    ch, note = find_missing(dict(place, sources=keep), get, lookup, choose, revision_of, wurl, base, today)
    if ch: return ch, 'wrong page %s replaced: %s' % (wrong, note)
    if not keep: return None, 'wrong page %s left: no other source' % wrong
    return {'sources': keep}, 'wrong page %s REMOVED (%s)' % (wrong, note)

def fix_list(place, get, revision_of, speciessource, wurl, base, today, disamb=()):
    """-> (changes {'sources': [...]} or None, report text) for a place whose source is a list page: the place's own article (`imgwiki`, when Wikipedia has it and it is not itself a list) takes the entry's place with the revision and day read; with no such article the entry goes when the place keeps another source."""
    bad = set(list_sources(place, disamb)); srcs = place.get('sources') or []; keep = [dict(s) for j, s in enumerate(srcs) if j not in bad]
    t = str(place.get('imgwiki') or '')
    rev = revision_of(get, t) if t and not LIST_TITLE.match('Wikipedia: ' + t) and t not in disamb else None
    if rev:
        own = [s for s in keep if str(s.get('title') or '') == 'Wikipedia: ' + base(t)]
        if not own: keep.insert(min(bad), {'title': 'Wikipedia: ' + base(t), 'url': wurl(t), 'at': today, 'rev': rev})
        return {'sources': keep}, 'list or disambiguation page replaced by its own article %r' % t
    if any(j not in bad for j in range(len(srcs))):
        return {'sources': keep}, 'list or disambiguation page REMOVED (no article of its own found; other sources kept)'
    return None, 'list or disambiguation page left (no own article and no other source)'

def find_missing(place, get, lookup, choose, revision_of, wurl, base, today):
    """-> (changes {'sources': [...], 'imgwiki': title} or None, report text) for a place that has no Wikipedia source at all (#2003, #1969): its own article is looked up the way a dead link is (the park-word title, a close name, the place's state, within 80 km). Nothing is added unless that finds exactly one article that is not a disambiguation page and Wikipedia gives its revision."""
    place_s = str(place.get('place') or ''); state = place_s[:-5] if place_s.endswith(', USA') else None
    if not state: return None, 'not a US place: left as it is'
    import wikinames
    name = wikinames.FIXES.get(place.get('id'), place['name']); pages = lookup(name, state); skip = set()
    for _ in range(3):   # a disambiguation page is not an article: look for the next close page ("Cumberland Trail" is one; the park is "Justin P. Wilson Cumberland Trail State Park", 22 Dec)
        pg, note = choose(name, state, place['lat'], place['lon'], pages, skip)
        if not pg: return None, note + (' (no Wikipedia source and no close article)' if not skip else ' (the close pages found are disambiguation pages: %s)' % ', '.join(sorted(skip)))
        if not disambiguation(get, [pg['title']]): break
        skip.add(pg['title'])
    else: return None, 'found only disambiguation pages: ' + ', '.join(sorted(skip))
    rev = revision_of(get, pg['title'])
    if not rev: return None, 'found %r but Wikipedia gave no revision' % pg['title']
    srcs = [dict(x) for x in place.get('sources') or []]; srcs.insert(0, {'title': 'Wikipedia: ' + base(pg['title']), 'url': wurl(pg['title']), 'at': today, 'rev': rev})
    return {'sources': srcs, 'imgwiki': pg['title']}, 'no Wikipedia source: now %r (%s)' % (pg['title'], note or 'close name, same state, within 80 km')

# Articles found and read by hand for places whose story was written with no article (owner 23 Dec: fix these right away); the search misses them because the park list shortens or changes the name ("Rocks Sp").
KNOWN = {'mdrockssp': 'Rocks State Park', 'rieastbaybikepath': 'East Bay Bike Path', 'mslegionlake': 'Legion State Park', 'nhsunapee': 'Mount Sunapee State Park', 'ohmosquitocreek': 'Mosquito Lake State Park',
         'utescalante': 'Escalante Petrified Forest State Park', 'nycaptreerobertmos': 'Captree State Park', 'ussilvioocontenationalfi': 'Silvio O. Conte National Fish and Wildlife Refuge',
         'usuppermississippirivern': 'Upper Mississippi River National Wildlife and Fish Refuge', 'wyglendoreservoir': 'Glendo State Park', 'wykeyholereservoir': 'Keyhole State Park', 'okokmulgeedripping': 'Dripping Springs Park'}

def known_lines(root, today, get, revision_of, wurl, base, stage):
    """-> ([updateplaces lines], [report rows]) for the KNOWN places of `stage`: the article becomes the place's source (day and revision read) and the story written with no article comes off, so the story job writes one from the page."""
    import place_inputs
    recs = place_inputs.PlaceInputs(root).recs; out, rep = [], []
    for pid, title in sorted(KNOWN.items()):
        f = os.path.join(root, 'data', 'places', pid + '.json')
        if not os.path.exists(f): continue
        with open(f, encoding='utf-8') as h: p = json.load(h)
        if (p.get('stage') == 'pilot') != (stage == 'pilot'): continue
        if not ((recs.get(pid) or {}).get('story') or {}).get('noArticle'): continue   # done already
        rev = revision_of(get, title)
        if not rev: rep.append((pid, 'known page %r gave no revision' % title)); continue
        srcs = [dict(x) for x in p.get('sources') or [] if not str(x.get('title') or '').startswith('Wikipedia:')]
        srcs.insert(0, {'title': 'Wikipedia: ' + base(title), 'url': wurl(title), 'at': today, 'rev': rev})
        out.append({'id': pid, 'set': {'sources': srcs, 'imgwiki': title, 'dropstory': 'yes'}}); rep.append((pid, 'known page %r; its story is written again' % title))
    return out, rep

def lines(root, today, get, lookup, choose, revision_of, speciessource, wurl, base, limit=60, pilot=False, disamb=(), pages=None, stop=None, order=None):
    """-> ([updateplaces lines], [report rows]). A place with no close match is only reported."""
    out, rep = [], []
    files = sorted(glob.glob(os.path.join(root, 'data', 'places', '*.json')))
    if order: order(files)   # a run that stops on time must not look at the same first places every time
    for f in files:
        if stop and stop():
            rep.append(('-', 'time is up: the rest is left for the next run')); break
        if os.path.basename(f) in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        p = json.load(open(f, encoding='utf-8'))
        if (p.get('stage') == 'pilot') != bool(pilot): continue
        if list_sources(p, disamb):   # #1982, #2003: a list or disambiguation page is not the place's source; fixed first, a dead link is looked at on a later run
            if len(out) + len(rep) >= limit: break
            ch, note = fix_list(p, get, revision_of, speciessource, wurl, base, today, disamb)
            if ch: out.append({'id': p['id'], 'set': ch})
            rep.append((p['id'], note)); continue
        bad = wrong_sources(p, pages) if pages else []
        if bad:
            if len(out) + len(rep) >= limit: break
            ch, note = fix_wrong(p, bad, get, lookup, choose, revision_of, wurl, base, today)
            if ch: out.append({'id': p['id'], 'set': ch})
            rep.append((p['id'], note)); continue
        if not any(str(s.get('title') or '').startswith('Wikipedia:') for s in p.get('sources') or []):   # #2003: no Wikipedia source at all: look for the place's own article
            if len(out) + len(rep) >= limit: break
            ch, note = find_missing(p, get, lookup, choose, revision_of, wurl, base, today)
            if ch: out.append({'id': p['id'], 'set': ch})
            rep.append((p['id'], note)); continue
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
    a = argparse.ArgumentParser(); a.add_argument('--out', required=True); a.add_argument('--report', required=True); a.add_argument('--max', type=int, default=60); a.add_argument('--pilot', action='store_true'); a.add_argument('--minutes', type=float, default=9, help='stop looking after this long, so both stages end inside the job\'s 30 minutes'); a = a.parse_args()
    import random, time, wm, speciessource, wikinames
    end = time.monotonic() + a.minutes * 60   # both stages must end inside the job's 30 minutes
    wikinames.wm = wm
    ts = set()   # every Wikipedia source title and picture article of this stage, asked once for disambiguation pages (#2003)
    for f in glob.glob(os.path.join(ROOT, 'data', 'places', '*.json')):
        if os.path.basename(f) in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        p = json.load(open(f, encoding='utf-8'))
        if isinstance(p, dict) and (p.get('stage') == 'pilot') == bool(a.pilot):
            ts.update(wiki_title(x) for x in p.get('sources') or []); ts.add(str(p.get('imgwiki') or ''))
    disamb = disambiguation(wm.get, ts); print('%d Wikipedia titles are disambiguation pages' % len(disamb))
    want = sorted({wiki_title(x) for f in glob.glob(os.path.join(ROOT, 'data', 'places', '*.json')) if os.path.basename(f) not in ('links.json', 'order.json', 'species.json', 'bounds.json') for p in [json.load(open(f, encoding='utf-8'))] if isinstance(p, dict) and p.get('park') and (p.get('stage') == 'pilot') == bool(a.pilot) for x in p.get('sources') or [] if wiki_title(x) and not wikinames.TYPE.search(wiki_title(x))})
    texts = opening_texts(wm.get, want)
    ls, rep = lines(ROOT, datetime.date.today().isoformat(), wm.get, wikinames.lookup, wikinames.choose, speciessource.revision_of, speciessource, wikinames.wurl, wikinames.base, a.max, a.pilot, disamb, texts.get, lambda: time.monotonic() > end, random.shuffle)
    kl, kr = known_lines(ROOT, datetime.date.today().isoformat(), wm.get, speciessource.revision_of, wikinames.wurl, wikinames.base, 'pilot' if a.pilot else 'main')
    ls = kl + [x for x in ls if x['id'] not in KNOWN]; rep = kr + [r for r in rep if r[0] not in KNOWN]
    json.dump(ls, open(a.out, 'w'))
    open(a.report, 'w').write('# Dead Wikipedia links: %d places given a real article, %d left\n\n| Place | Result |\n|---|---|\n' % (len(ls), len(rep) - len(ls)) + '\n'.join('| %s | %s |' % r for r in rep) + '\n')
    given = {x['id'] for x in ls}
    for pid, note in rep:
        if pid not in given: print('left: %s: %s' % (pid, note))   # why each place was left, in the run log (#2003)
    print('%d places given a real article, %d left as they are' % (len(ls), len(rep) - len(ls)))
