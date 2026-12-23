#!/usr/bin/env python3
"""wikinames.py: give each park of one state its real Wikipedia name.

  python3 jobs/wikinames.py IL            fix names and Wikipedia source links for the IL parks in data/places (pilot places only)
  python3 jobs/wikinames.py --selftest    check the matching rules without the web

The park list from PAD-US sometimes has typos ("Horshoe Lake", "Morraine Hills"), and the Wikipedia source link was built
from that name, so it could point at a page that does not exist. For each park this finds the Wikipedia article in the same
state, close in name and within 80 km of the park, then sets name, short and the Wikipedia source from that article's title.
No close match: the park is left as it is and listed in the report. FIXES at the top ({place id: right spelling}) holds the few typos the search cannot find; the right spelling is searched instead. Ids and file names never change.
Needs the web (Wikipedia), so it runs in a GitHub job. The report goes to names_report.md for the pull request."""
import difflib, json, math, os, re, sys, urllib.parse
here = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(here)
sys.path.insert(0, os.path.join(ROOT, 'build')); sys.path.insert(0, here)
wm = None
MAX_KM = 80; MIN_SIM = 0.88; NEAR_KM = 25
LINEAR_KM = 200; LINEAR = re.compile(r'\b(trail|greenway|river|byway|canal)\b', re.I)   # a long trail or river has one article coordinate at one end: the Cumberland Trail place is 127 km from its article's point (22 Dec); only when the article's name holds the place's whole name
# Typos the Wikipedia search cannot find, by place id: the right spelling is searched instead.
FIXES = {'tnpickett': 'Pickett CCC Memorial State Park', 'ilhorshoelake': 'Horseshoe Lake State Park', 'illincolnsnewsalem': "Lincoln's New Salem State Historic Site"}
TYPE = re.compile(r'\b(park|recreation area|historic site|historical site|natural area|conservation area|preserve|forest|fish and wildlife area|wildlife area|wildlife refuge|grassland)\b', re.I)

PARKTEXT = re.compile(r'\b(state park|state beach|state recreation area|state forest|park)\b', re.I)
FEATURE = re.compile(r'\b(islands?|lakes?|points?|mountains?|peak|ridge|trail|bike path|beach|mounds?|rivers?|canyon|creek|bluff|bridge|falls|arch|dunes|swamp|marsh|bay|reservoir|lagoon|wilderness|hills?|springs|caves?|caverns?)\b', re.I)   # a natural feature the place is named for (owner 22 Dec: Jekyll Island, Flathead Lake, Kaena Point)

def base(title): return re.sub(r'\s*\([^)]*\)\s*$', '', title).strip()
def core(s):
    s = base(s).lower().replace('&', 'and').replace("'", '').replace('’', '')
    s = re.split(r'\b(?:state|national)\b', s)[0]
    s = re.sub(r'\b(park|recreation area|historic site|historical site|natural area)\b\s*$', '', s)
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()
ABBR = (('nrma', 'Natural Resources Management Area'), ('wma', 'Wildlife Management Area'), ('sra', 'State Recreation Area'), ('sp', 'State Park'))   # PAD-US writes the type short ("Rocky Gap Sp", "Merkle Nrma"), so no article matched (#1969)
def variants(name):
    """The spellings of a park's name to look for: the type written out, quote marks dropped, and each side of a "/" ("Andy Guest/Shenandoah River State Park")."""
    n = re.sub(r'["“”]', '', name).strip()
    for a, full in ABBR: n = re.sub(r'\b%s$' % a, full, n, flags=re.I)
    out = [n]
    if '/' in n: out += [x.strip() for x in n.split('/') if len(x.split()) >= 2]
    return out
def inside(a, b):
    """The article's whole name, three words or more, is inside the place's longer one ("Jones-Confluence Point" in "Edward ted and Pat Jones-Confluence Point")."""
    return len(b.split()) >= 3 and (' ' + b + ' ') in (' ' + a + ' ')
def km(a, b, c, d):
    p = math.pi / 180; x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))

def choose(cur, state, lat, lon, pages, skip=()):
    """pages: [{title, extract, coords:[lat, lon] or None}] in search order. Returns (page, note) or (None, why).
    Only titles with a park word are accepted ("Cahokia", "Chain O'Lakes" alone are a site and a lake, not the park), and the name must be close.
"""
    best = None; near = None; why = []   # why: the pages that were looked at and the rule that dropped each, so a miss can be explained (#2003)
    for pg in pages:
        if pg['title'] in skip: continue   # titles the caller found to be disambiguation pages (Cumberland Trail, 22 Dec)
        t = base(pg['title']); c = pg.get('coords')
        if state.lower() not in (pg['title'] + ' ' + (pg.get('extract') or '')).lower() and not (c and km(lat, lon, c[0], c[1]) <= NEAR_KM): why.append('%s: does not name %s' % (pg['title'], state)); continue   # a long first sentence can name the state after the 400 characters read; a page with coordinates within 25 km needs no state word (Steamboat Rock State Park, 22 Dec)
        if c and km(lat, lon, c[0], c[1]) > (LINEAR_KM if LINEAR.search(cur) and core(cur) and (' ' + core(cur) + ' ') in (' ' + core(t) + ' ') else MAX_KM): why.append('%s: %d km away' % (pg['title'], km(lat, lon, c[0], c[1]))); continue
        b = core(t); a = max((core(v) for v in variants(cur)), key=lambda x: difflib.SequenceMatcher(None, x, b).ratio())
        if not TYPE.search(t) and not (a and a == b and (PARKTEXT.search(pg.get('extract') or '') or FEATURE.search((pg.get('extract') or '')[:200]))): why.append('%s: no park word and not the place\'s own name with a park in its text' % pg['title']); continue   # #2003: a title with no park word ("Natural Bridge (Virginia)", "East Beach State Beach") is accepted only when its name is the place's own name exactly and its opening text calls it a park or state beach
        sim = difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0
        if a and b and sim < MIN_SIM and (' ' + a + ' ') in (' ' + b + ' ') and len(a.split()) >= 2: sim = MIN_SIM   # #2003: the place's whole name is inside the article's longer official name ("Cumberland Trail" in "Justin P. Wilson Cumberland Trail State Park")
        if a and b and sim < MIN_SIM and c and km(lat, lon, c[0], c[1]) <= NEAR_KM and inside(a, b): sim = MIN_SIM
        if near is None or sim > near[0]: near = (sim, pg['title'])
        if sim >= MIN_SIM and (best is None or sim > best[0]): best = (sim, pg)
    if not best: return None, 'no close match in %s%s%s' % (state, (' [dropped: ' + '; '.join(why[:4]) + ']') if why else '', (' (closest: %s, %.2f)' % (near[1], near[0])) if near else ' (no park pages found; search %s, list %s titles, list pages %s)' % (LAST.get('search'), LAST.get('listed'), LAST.get('listpages')))
    return best[1], ('title has a qualifier: ' + best[1]['title']) if base(best[1]['title']) != best[1]['title'] else ''

def _pages(q, redirects=False):
    d = wm.get('https://en.wikipedia.org/w/api.php?action=query&format=json%s&prop=extracts|coordinates&exintro=1&explaintext=1&exchars=400&exlimit=max&colimit=max&coprimary=primary&%s' % ('&redirects=1' if redirects else '', q))
    ps = sorted(((d or {}).get('query', {}).get('pages', {})).values(), key=lambda p: p.get('index', 99))
    return [dict(title=p['title'], extract=p.get('extract', ''), coords=[p['coordinates'][0]['lat'], p['coordinates'][0]['lon']] if p.get('coordinates') else None) for p in ps if 'missing' not in p]

_list = {}
def state_list(state):
    """Titles linked from Wikipedia's list of the state's parks (several spellings of that page's name are tried)."""
    if state in _list: return _list[state]
    out = []
    for t in ('List of %s state parks', 'List of state parks of %s', 'List of state parks in %s', 'List of %s state parks and recreation areas'):
        cont = ''
        while True:
            d = wm.get('https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&prop=links&pllimit=max&plnamespace=0&titles=%s%s' % (urllib.parse.quote(t % state), cont))
            for pg in ((d or {}).get('query', {}).get('pages', {})).values(): out += [l['title'] for l in pg.get('links', [])]
            c = (d or {}).get('continue', {}).get('plcontinue')
            if not c: break
            cont = '&plcontinue=' + urllib.parse.quote(c)
    _list[state] = list(dict.fromkeys(out)); return _list[state]

LAST = {}
def guess_titles(name, state):
    """The titles Wikipedia would give the park by its own conventions (#2003): the bare name with a park word, with the state in brackets, and a name that already has a park word with the state in brackets. A search by words misses these when many pages share the name."""
    n = base(name); out = []
    for t in ([n] if TYPE.search(n) else [n + ' State Park', n + ' State Beach', n + ' State Recreation Area']):
        out += [t, '%s (%s)' % (t, state)]
    return out

def lookup(name, state):
    vs = variants(name); name = vs[0]
    pages = _pages('generator=search&gsrlimit=6&gsrsearch=%s' % urllib.parse.quote(name + ' ' + state))
    lst = state_list(state)
    near = sorted(lst, key=lambda t: -difflib.SequenceMatcher(None, core(name), core(t)).ratio())[:4]
    extra = _pages('titles=' + urllib.parse.quote('|'.join(near)), True) if near else []
    LAST.update(search=len(pages), listed=len(lst), listpages=len(extra))
    return pages + extra + _pages('titles=' + urllib.parse.quote('|'.join(t for v in vs for t in guess_titles(v, state))), True)

def explicit(title, full, lat, lon, max_km=500):
    """A page named by the candidate itself (`wiki`, #1380): it must exist, name the state or country in its title or opening, and (when it has coordinates) lie within `max_km` of the point. The park-word and name-similarity rules are for pages found by search; a title given by hand skips them, because a lake, a reserve or a World Heritage site has no park word. Returns (page, note) or (None, why)."""
    pages = _pages('titles=' + urllib.parse.quote(title), True)
    if not pages: return None, 'the page %r does not exist' % title
    pg = pages[0]
    if full.lower() not in (pg['title'] + ' ' + (pg.get('extract') or '')).lower(): return None, 'the page %r does not name %s' % (pg['title'], full)
    c = pg.get('coords')
    if c and km(lat, lon, c[0], c[1]) > max_km: return None, 'the page %r lies %d km from the point' % (pg['title'], km(lat, lon, c[0], c[1]))
    return pg, 'title given by the candidate'

def short(n): return re.sub(r' (State )?(Park|Recreation Area)$', '', n)[:20]
def wurl(t): return 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(t.replace(' ', '_'), safe="_(),'")

def selftest():
    P = lambda t, e='In Illinois.', c=None: dict(title=t, extract=e, coords=c)
    ok = []
    def t(label, got, want): ok.append((label, got == want)); print(('ok  ' if got == want else 'FAIL'), label, '' if got == want else (got, want))
    pg, _ = choose('Horshoe Lake State Park', 'Illinois', 38.7, -90.0, [P('Horseshoe Lake State Park (Madison County, Illinois)', c=[38.7, -90.0])]); t('typo fixed', pg and base(pg['title']), 'Horseshoe Lake State Park')
    pg, _ = choose('Horshoe Lake State Park', 'Illinois', 37.1, -89.3, [P('Horseshoe Lake State Park (Madison County, Illinois)', c=[38.7, -90.0])]); t('wrong county rejected by distance', pg, None)
    pg, _ = choose('Morraine Hills State Park', 'Illinois', 42.3, -88.2, [P('Moraine Hills State Park')]); t('Morraine', pg and pg['title'], 'Moraine Hills State Park')
    pg, _ = choose('Cumberland Trail', 'Tennessee', 35.4, -85.1, [P('Justin P. Wilson Cumberland Trail State Park', 'In Tennessee.', [35.4, -85.1])]); t('whole name inside the official name (#2003)', pg and pg['title'], 'Justin P. Wilson Cumberland Trail State Park')
    t('guessed titles (#2003)', guess_titles('Riverside', 'Washington')[:2], ['Riverside State Park', 'Riverside State Park (Washington)'])
    pg, _ = choose('Natural Bridge State Park', 'Virginia', 37.63, -79.54, [P('Natural Bridge (Virginia)', 'Natural Bridge is a natural arch in Rockbridge County, Virginia, and the centre of Natural Bridge State Park.', [37.63, -79.54])]); t('own name, no park word, text says park', pg and pg['title'], 'Natural Bridge (Virginia)')
    pg, _ = choose('Natural Bridge', 'Virginia', 37.63, -79.54, [P('Natural Bridge (Virginia)', 'A small town in Virginia.', [37.63, -79.54])]); t('no park or feature in the text: refused', pg, None)
    pg, _ = choose('Jekyll Island State Park', 'Georgia', 31.07, -81.42, [P('Jekyll Island', 'Jekyll Island is one of the Sea Islands of Georgia, United States.', [31.07, -81.42])]); t('own name, a natural feature (owner 22 Dec)', pg and pg['title'], 'Jekyll Island')
    pg, _ = choose('Jekyll Island State Park', 'Georgia', 31.07, -81.42, [P('Jekyll Island Club', 'A club in Georgia.', [31.07, -81.42])]); t('a longer name with no feature is refused', pg, None)
    pg, note = choose('Cumberland Trail', 'Tennessee', 35.4, -85.1, [P('Cumberland Trail State Park', 'In Tennessee.', [40.0, -80.0])]); t('a miss says why: too far', 'km away' in note, True)
    pg, _ = choose('Silver Lake', 'Virginia', 37.6, -79.5, [P('Silver Lake Mine (Virginia)', 'A mine in Virginia, near the park.', [37.6, -79.5])]); t('a different name is not accepted', pg, None)
    pg, _ = choose('Illini State Park', 'Illinois', 41.3, -88.9, [P('Illini'), P('Illini State Park')]); t('tribe page skipped', pg and pg['title'], 'Illini State Park')
    pg, _ = choose('Rock Cut State Park', 'Illinois', 42.3, -89.0, [P('Rock Cut State Park, Wisconsin', e='In Wisconsin.')]); t('other state rejected', pg, None)
    pg, _ = choose('Silver Springs', 'Illinois', 41.6, -88.4, [P('Silver Springs State Fish and Wildlife Area')]); t('short name', pg and pg['title'], 'Silver Springs State Fish and Wildlife Area')
    pg, _ = choose('Pool No. 26 - Stump Lake', 'Illinois', 39.0, -90.6, [P('Stump Lake Park')]); t('no close match left alone', pg, None)
    pg, _ = choose('Steamboat Rock', 'Washington', 47.87, -119.09, [P('Steamboat Rock State Park', 'A park near the Grand Coulee.', [47.87, -119.09])]); t('near page needs no state word (22 Dec)', pg and pg['title'], 'Steamboat Rock State Park')
    pg, _ = choose('Steamboat Rock', 'Washington', 47.87, -119.09, [P('Steamboat Rock State Park', 'A park.', [47.0, -119.0])]); t('a page 90 km away still needs the state word', pg, None)
    pg, _ = choose('Cumberland Trail', 'Tennessee', 35.44, -85.14, [P('Justin P. Wilson Cumberland Trail State Park', 'A Tennessee hiking trail.', [36.5, -84.2])]); t('a long trail: article point up to 200 km away (22 Dec)', pg and pg['title'], 'Justin P. Wilson Cumberland Trail State Park')
    pg, _ = choose('Pine Lake State Park', 'Tennessee', 35.44, -85.14, [P('Pine Lake State Park', 'A Tennessee park.', [36.5, -84.2])]); t('a park (no linear word) stays within 80 km', pg, None)
    pg, _ = choose('Cumberland Trail', 'Tennessee', 35.4, -85.1, [P('Cumberland Trail', 'In Tennessee.', [35.4, -85.1])], skip=('Cumberland Trail',)); t('a skipped title is not chosen', pg, None)
    pg, _ = choose('Cahokia Mounds State Historical Site', 'Illinois', 38.65, -90.06, [P('Cahokia Mounds State Historic Site')]); t('historical vs historic', pg and pg['title'], 'Cahokia Mounds State Historic Site')
    pg, _ = choose('Cahokia Mounds State Historical Site', 'Illinois', 38.65, -90.06, [P('Cahokia', c=[38.65, -90.06])]); t('a site named in part is not the park', pg, None)
    pg, _ = choose("Chain O'Lakes State Park", 'Illinois', 42.4, -88.2, [P("Chain O'Lakes", c=[42.4, -88.2]), P("Chain O'Lakes State Park (Illinois)", c=[42.4, -88.2])]); t('the lake is not the park', pg and pg['title'], "Chain O'Lakes State Park (Illinois)")
    pg, _ = choose('Lincolns New Salem State Park', 'Illinois', 40.02, -89.84, [P("Lincoln's New Salem State Historic Site", c=[40.02, -89.84])]); t('apostrophe', pg and pg['title'], "Lincoln's New Salem State Historic Site")
    pg, note = choose('Pool No. 26 - Stump Lake', 'Illinois', 39.0, -90.6, [P('Stump Lake Park')]); t('report names the closest page', 'closest: Stump Lake Park' in note, True)
    if not all(x[1] for x in ok): sys.exit(1)

if __name__ == '__main__':
    if '--selftest' in sys.argv: selftest(); sys.exit(0)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))
    import state, wm
    st = sys.argv[1].upper(); full = state.STATES[st]; d = os.path.join(ROOT, 'data', 'places'); rows = []; changed = 0
    for f in sorted(os.listdir(d)):
        if not (f.startswith(st.lower()) and f.endswith('.json')) or f == 'order.json': continue
        e = json.load(open(os.path.join(d, f)))
        if e.get('stage') != 'pilot': continue
        if not e.get('park') or not e.get('nodes'): continue
        qn = FIXES.get(e['id'], e['name'])      # a hand-corrected spelling (FIXES at the top of this file) is searched instead of the typo
        pg, note = choose(qn, full, e['lat'], e['lon'], lookup(qn, full))
        if not pg and qn != e['name']:
            old = e['name']; e['name'] = qn; e['short'] = short(qn); json.dump(e, open(os.path.join(d, f), 'w'), ensure_ascii=False); changed += 1
            rows.append('| %s | %s | spelling fixed by hand, no Wikipedia page matched (%s); source link NOT changed |' % (old, qn, note)); continue
        if not pg: rows.append('| %s | (unchanged) | %s |' % (e['name'], note)); continue
        new = base(pg['title']); src = 'Wikipedia: ' + new; url = wurl(pg['title']); old = e['name']; dirty = False
        if new != old: e['name'] = new; e['short'] = short(new); dirty = True
        for s in e.get('sources', []):
            if s.get('title', '').startswith('Wikipedia:') and (s['title'] != src or s.get('url') != url): s['title'] = src; s['url'] = url; dirty = True
        if dirty:
            json.dump(e, open(os.path.join(d, f), 'w'), ensure_ascii=False); changed += 1
            rows.append('| %s | %s | %s |' % (old, new if new != old else '(same name, source link fixed)', note))
        else: rows.append('| %s | (already right) | |' % old)
    rep = ['# Park names for %s: %d changed' % (full, changed), '', '| Was | Now | Note |', '|---|---|---|'] + rows
    open(os.path.join(ROOT, 'names_report.md'), 'w').write('\n'.join(rep) + '\n'); print('\n'.join(rep))
