#!/usr/bin/env python3
"""Build Connected Earth.

  python3 build/build.py --all            build index.html (main), pilot/index.html and sw.js
  python3 build/build.py --out FILE       build the main app to FILE
  python3 build/build.py --pilot --out F  build with the auto-generated places included
  --fixture                               build main and pilot on tests/fixtures/data into tests/fixtures/build (#787)
  --data-root DIR / --out-root DIR        read data/ and photos/ from DIR, write the output under DIR (default: the repository; #787, see build/paths.py)

Source: src/app.html (one file, with placeholders), data/places/*.json (every place; those with "stage": "pilot" are auto-generated and only in the pilot build,
listed in data/order/ since #277, before that data/journeys/pilot-order.json), node_modules (d3, maplibre-gl).
"""
import collections, json, re, sys, os, shutil, hashlib, urllib.parse, base64, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if '--fixture' in sys.argv:   # the app on the small frozen dataset of tests/fixtures/data, for the browser tests (#787): same as --all --data-root tests/fixtures/data --out-root tests/fixtures/build
    os.environ.setdefault('CE_DATA_ROOT', os.path.join(ROOT, 'tests', 'fixtures', 'data')); os.environ.setdefault('CE_OUT_ROOT', os.path.join(ROOT, 'tests', 'fixtures', 'build'))
for _flag, _env in (('--data-root', 'CE_DATA_ROOT'), ('--out-root', 'CE_OUT_ROOT')):   # before paths is imported (#787)
    if _flag in sys.argv: os.environ[_env] = sys.argv[sys.argv.index(_flag) + 1]
import paths
import species, journeydata, geoids
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import species_pics, journey_pics, node_photos
from photo_registry import https_license
P = lambda *a: os.path.join(ROOT, *a)                  # code: src/, node_modules/, icons
D = lambda *a: os.path.join(paths.DATA_ROOT, *a)       # data/ and photos/ (#787)
O = lambda *a: os.path.join(paths.OUT_ROOT, *a)        # everything the build writes (#787)


def load_places(pilot):
    links = journeydata.links(pilot=pilot)   # a pilot journey is drawn on the pilot page only (#1443)
    order, pilot_order = journeydata.order()
    ecos = [json.load(open(D('data', 'places', i + '.json'))) for i in order]
    if pilot:
        for i in pilot_order:
            ecos.append(json.load(open(D('data', 'places', i + '.json'))))
    tab = species.table()
    bad = ['%s: %s' % (e['id'], ', '.join(map(repr, geoids.name_form(e)))) for e in ecos if geoids.name_form(e)]
    if bad: sys.exit('country and state must be ids from data/geo/geo.json (run python3 build/places_ids.py to rewrite names; an unknown name is a mistake):\n  ' + '\n  '.join(bad[:20]))
    ecos = [geoids.names(species.join(e, tab)) for e in ecos]
    for e in ecos:   # the one-sentence park summary is stored on the place with its source (#1969); the page shows its text
        sm = e.get('summary')
        if isinstance(sm, dict):
            if e.get('story') or not sm.get('text'): e.pop('summary')
            else: e['summary'] = sm['text']
    return links, ecos


def cross_ends(links):
    """Every (place, node) that a cross-place link mentions."""
    out = {}
    def walk(x):
        if isinstance(x, dict):
            if 'eco' in x and 'node' in x: out.setdefault(x['eco'], set()).add(x['node'])
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(links['cross'])
    return out


# Text that only shows once a place is open (sources, notes, the web's opening tip): kept in api/<id>.json, not in the page.
HEAVY = ('sources', 'notes', 'tip', 'story', 'matters', 'summary')   # kept out of the page: they go to api/<id>.json and load when the place opens
UNUSED = ('link_ideas', 'stage')   # in the source data but never read by the app (stage only tells the build which places are pilot-only)


def split(ecos, links, sp=None, nps=None):
    """Light copy of each place for the page, plus the heavy part (nodes, links, evidence) for api/<id>.json.
    The species of every place are listed as numbers into one shared table (spt: [Latin name, usual name, species id]); a species that a place names differently
    is [number, that name]. The page expands them back to [latin, name] at start."""
    import collections
    ends = cross_ends(links); light = []; webs = {}; sidx = {}; qs = {}
    seen = collections.defaultdict(collections.Counter); lat = {}
    for e in ecos:
        for n in e['nodes']:
            if not n.get('cat') and n.get('latin'): seen[n['sid']][n['name']] += 1; lat[n['sid']] = n['latin']
    spt = [[lat[k], c.most_common(1)[0][0], k] for k, c in sorted(seen.items(), key=lambda kv: lat[kv[0]])]; at = {k: i for i, (_, _, k) in enumerate(spt)}   # one row per species: [Latin name, usual name, species id], in Latin-name order
    for e in ecos:
        nodes = e['nodes']
        s = [at[n['sid']] if n['name'] == spt[at[n['sid']]][1] else [at[n['sid']], n['name']] for n in nodes if not n.get('cat') and n.get('latin')]
        idx = {'nr': len(e['raw']), 'ns': sum(1 for n in nodes if not n.get('cat')), 'nl': sum(1 for r in e['raw'] if len(r) == 2 or r[2] == 's'), 'cx': {n['id']: n['name'] for n in nodes if n['id'] in ends.get(e['id'], ())}}
        qs[e['id']] = ' '.join(n['name'] for n in nodes if n.get('cat'))   # words for search only, not in the page
        sidx[e['id']] = s   # the species lists are not in the page: the search index is built from them
        wnodes = [dict(n, nid=node_photos.node_id(n['wiki'])) if n.get('cat') and n.get('wiki') else n for n in nodes]   # the id of a node's species (sid, kept by the join) or concept (nid) is written with it: the app reads it and works out no id from a name (#973)
        webs[e['id']] = {'nodes': wnodes, 'raw': e['raw'], 'ev': e.get('ev', {})} | {k: e[k] for k in HEAVY if k in e}
        if True:   # the picture entries of this place's own species travel with the place, so opening it needs no list of every species
            # a species with a picture of its own (by species id, #934) is listed under its id, so two species on one title never share a picture; a species without one shows none (#973 phase 4: it no longer borrows the picture of a Wikipedia title, 2 species did)
            own = {}; ownm = {}
            for n in nodes:
                nid = node_photos.node_id(n.get('wiki')) if n.get('cat') and n.get('wiki') else None   # a non-species node (sunlight, rain, soil...) has its picture by node id (#976), listed under node:<id>; a node without a node picture keeps its icon
                nr = nps.get(nid) if nps and nid else None
                if nr:
                    own['node:' + nid] = [nr['f'], nr.get('page') or nr.get('wiki')]
                    ncr = {k: nr[k] for k in ('a', 'l', 'lu', 'p') if nr.get(k)}
                    if ncr.get('lu'): ncr['lu'] = https_license(ncr['lu'])
                    ownm['node:' + nid] = ncr
                    continue
                sid = n['sid'] if n.get('latin') and not n.get('cat') else None
                r = sp['pics'].get(sid) if sp is not None and sid else None
                if r:
                    own[sid] = [r['f'], r.get('page') or r.get('wiki')]
                    if species_pics.credit(r): ownm[sid] = species_pics.credit(r)
            webs[e['id']]['ph'] = own
            webs[e['id']]['phm'] = ownm
        light.append({k: v for k, v in e.items() if k not in ('nodes', 'raw', 'ev') + HEAVY + UNUSED} | {'idx': idx})
    return light, webs, spt, sidx, qs


# The places the page lists, in two files (item #228, step 1). INDEX: what the map, the filters and the region lists read. CARDS: the rest (card and place-page text).
# A field not listed here goes to CARDS, unless it is listed in NOT_SHIPPED. The two files together hold the light place minus the not-shipped fields.
INDEX_FIELDS = ('id', 'short', 'lat', 'lon', 'kind', 'icon', 'level', 'auto', 'park', 'conts', 'countries', 'states')
# Fields the app never reads (item #313, step 1; checked by searching src/app.html): they stay in the source data, they are only left out of the files.
# tier, cont and country are the singular forms of what the app reads as conts and countries; side and ly are unused; idx.nl (the number of links of one kind) too.
# imgwiki is the Wikipedia title the data jobs search a place's picture, coordinates and links from (#908); the app reads pictures by place id, so it is left out (about 80 KB, #1008).
NOT_SHIPPED = ('tier', 'cont', 'country', 'side', 'ly', 'imgwiki')
NOT_SHIPPED_IDX = ('nl',)


def shipped(e):
    """The light place as the files carry it: without the fields the app never reads."""
    return {k: ({a: b for a, b in v.items() if a not in NOT_SHIPPED_IDX} if k == 'idx' else v) for k, v in e.items() if k not in NOT_SHIPPED}


def split_places(light):
    """(index, cards): index is a list in page order; cards is {id: the other fields}. index[i] merged with cards[id] is shipped(the light place)."""
    light = [shipped(e) for e in light]
    index = [region_ids({k: e[k] for k in INDEX_FIELDS if k in e}) for e in light]
    cards = {e['id']: {k: v for k, v in e.items() if k not in INDEX_FIELDS} for e in light}
    return index, cards


# Places by region (item #313, step 2): the same places as the split (index and cards), cut for loading one region at a time. The app does not read them yet.
# api/places/main/ (pilot: api/places/pilot/) holds: positions.json (what the world map draws: the places that are not "local"), positions-local.json,
# index-world.json + cards-world.json (those places in the two formats), index-<region>.json + cards-<region>.json (the local places of one region), counts.json.
# A local place's region is its US state, or its continent when it is not in a state of the US. A place is in exactly one file; a reader merges by id.
def slug(t):
    import unicodedata
    t = ''.join(c for c in unicodedata.normalize('NFKD', t.lower()) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '-', t).strip('-')


def region_ids(row):
    """The index row with its continents, countries and states as ids (#1016): the app finds a region by id and reads its name from the geo tables."""
    row = dict(row)
    if 'conts' in row: row['conts'] = [geoids.continent_id(x) for x in row['conts']]
    if 'countries' in row: row['countries'] = [geoids.country_id(x) for x in row['countries']]
    if 'states' in row: row['states'] = [geoids.state_id(x) for x in row['states']]
    return row


def region_key(e):
    """The file a local place lives in: its US state, else its continent (a slug of the name; e has names or ids)."""
    us = 'United States of America' in [geoids.country_name(c) for c in e['countries']]
    return slug(geoids.state_name(e['states'][0])) if us and e.get('states') else slug(geoids.continent_name(e['conts'][0]))


def split_regions(light):
    """{file name: content} for api/places/<main|pilot>/. Counts are [not local, local] so the app can answer any combination of the local button, kind and parks."""
    index, cards = split_places(light)
    kinds = sorted({e['kind'] for e in index})
    loc = [e.get('level') == 'local' for e in index]
    files = {}
    # region membership: the distinct (continents, countries, states) of all places are a table g, and a row names its entry (the app answers inRegion from it);
    # the entry also holds the shard a local place lives in, so one lookup finds the file to fetch for its card
    mem = {}
    for e in index:
        mem.setdefault((tuple(e['conts']), tuple(e['countries']), tuple(e.get('states') or [])), len(mem))
    groups = [[list(c), list(k), list(st)] for c, k, st in mem]   # by id (#1016): continents, countries, states
    def pos(rows):
        return {'kinds': kinds, 'g': groups, 'p': [[e['id'], e['short'], e['lat'], e['lon'], kinds.index(e['kind']), (1 if e.get('auto') else 0) | (2 if e.get('park') else 0),
                                                    mem[(tuple(e['conts']), tuple(e['countries']), tuple(e.get('states') or []))], region_key(e) if e.get('level') == 'local' else 'world'] for e in rows]}
    world = [e for e, l in zip(index, loc) if not l]
    files['positions.json'] = pos(world)
    files['positions-local.json'] = pos([e for e, l in zip(index, loc) if l])
    files['index-world.json'] = world
    files['cards-world.json'] = {e['id']: cards[e['id']] for e in world}
    shards = {}
    for e, l in zip(index, loc):
        if l: shards.setdefault(region_key(e), []).append(e)
    for k, rows in sorted(shards.items()):
        files['index-%s.json' % k] = rows
        files['cards-%s.json' % k] = {e['id']: cards[e['id']] for e in rows}
    regions = {}
    def add(name, e, l):
        r = regions.setdefault(name, {'n': [0, 0], 'k': {}, 'p': [0, 0], 's': set()})
        r['n'][l] += 1; r['k'].setdefault(e['kind'], [0, 0])[l] += 1
        if e.get('park'): r['p'][l] += 1
        if l: r['s'].add(region_key(e))
    for e, l in zip(index, loc):
        l = int(l)
        add('w', e, l)
        for c in e['conts']: add('c:' + c, e, l)
        for c in e['countries']: add('k:' + c, e, l)
        for c in e.get('states') or []: add('s:' + c, e, l)   # keys are region ids (#1016)
    for r in regions.values(): r['s'] = sorted(r['s'])
    locs = [e for e, l in zip(index, loc) if l]   # all the local places together: what the app fetches in one go when it needs them all (before it loads one region at a time)
    files['index-local.json'] = locs
    files['cards-local.json'] = {e['id']: cards[e['id']] for e in locs}
    files['counts.json'] = {'kinds': kinds, 'regions': regions}
    return files


def write_regions(light, pilot):
    d = os.path.join(O('api'), 'places', 'pilot' if pilot else 'main'); os.makedirs(d, exist_ok=True)
    files = split_regions(light)
    for f in os.listdir(d):
        if f not in files: os.remove(os.path.join(d, f))
    for f, obj in files.items():
        open(os.path.join(d, f), 'w').write(json.dumps(obj, separators=(',', ':'), ensure_ascii=False))


def write_journeys(data, pilot):
    """The journeys (and the couple and source settings) are their own file, fetched by the page's head with the world places (#377): api/journeys/main|pilot.json."""
    d = os.path.join(O('api'), 'journeys'); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'pilot.json' if pilot else 'main.json'), 'w').write(data)


def clear_old_places_files():
    """The first places files (api/places/index.json, cards.json and the -pilot pair) are not written any more: the app reads api/places/main|pilot/ (#313). Old copies are removed."""
    d = os.path.join(O('api'), 'places'); os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        if os.path.isfile(os.path.join(d, f)): os.remove(os.path.join(d, f))


# The search index (item #260, step 1): a ready-made word list, so a query is a lookup and not a scan of every place. The app does not read it yet.
# Place numbers are the places' positions in the page order of the same build. Words of a place: its name, place line, short name, kind, the common and Latin
# names of its species and its environment words (what the page's search string holds today). Accents and apostrophes are dropped; letters and digits only.
SEARCH_ROWS = 256   # places per rows file


def search_words(text):
    import unicodedata
    t = unicodedata.normalize('NFKD', text.lower().replace("'", '').replace('\u2019', ''))
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return {w for w in re.findall(r'[a-z0-9]+', t) if len(w) >= 2}


def search_bucket(word):
    return word[:2]   # words are letters and digits only, at least 2 long


# Other words people type for the same name (#602): the build writes them into the index, so the app's lookup stays a plain prefix match.
# Spelling pairs apply to every word of a species' usual name; the plural (or, for an irregular plural, the singular) of its last word is added too.
_SV = json.load(open(D('data', 'species', 'search_vocabulary.json'), encoding='utf-8'))   # spelling pairs and plurals for the search index (#602): data, see the note in the file
SPELLING_PAIRS = [tuple(p) for p in _SV['spelling_pairs']]
IRREGULAR_PLURALS = _SV['irregular_plurals']
ALSO_CALLED = {}   # {species id: [names it had before a rename]}: each species row carries its own (`alsoCalled`, #2016)
for _sid, _r in species.table().items():
    for _n in _r.get('alsoCalled') or []:
        if _n not in ALSO_CALLED.setdefault(_sid, []): ALSO_CALLED[_sid].append(_n)
SAME_PLURAL = set(_SV['same_plural'])   # elk keeps "elks" as well, see _plural


def _plural(w):
    if w in IRREGULAR_PLURALS: return IRREGULAR_PLURALS[w]
    if w in SAME_PLURAL - {'elk'}: return None
    if re.search(r'(s|x|z|ch|sh)$', w): return w + 'es'
    if re.search(r'[^aeiou]y$', w): return w[:-1] + 'ies'
    return w + 's'


def search_aliases(common):
    """Extra words for a species' usual name: the spelling partner of any word, the plural of the last word, and the singular when the last word is an irregular plural."""
    import unicodedata
    t = unicodedata.normalize('NFKD', common.lower().replace("'", '').replace('\u2019', ''))
    toks = [w for w in re.findall(r'[a-z0-9]+', ''.join(c for c in t if not unicodedata.combining(c))) if len(w) >= 2]
    out = set()
    for w in toks:
        for a, b in SPELLING_PAIRS:
            if w == a: out.add(b)
            elif w == b: out.add(a)
    if toks:
        last = toks[-1]
        inv = {v: k for k, v in IRREGULAR_PLURALS.items()}
        if last in inv: out.add(inv[last])
        else:
            pl = _plural(last)
            if pl: out.add(pl)
    return out - set(toks)


def also_called_words(sid):
    """The words of the names a row had before it was renamed, with their spelling partners and plurals (#1061): a search for the old name still finds the row."""
    out = set()
    for n in ALSO_CALLED.get(sid, []): out |= search_words(n) | search_aliases(n)
    return out


def split_search(light, spt, sidx, qs):
    """(meta, buckets, rows). buckets: {two letters: {'w': sorted words, 'p': [place numbers, each list delta-coded]}}; rows: list of files, each a list of
    place ids for SEARCH_ROWS places in page order (the app reads only the id; name, place, position, continent and state were dropped in #561)."""
    posting = {}
    for n, e in enumerate(light):
        names = []; alias = set()
        for k in sidx[e['id']]:
            lat, common = (spt[k][0], spt[k][1]) if isinstance(k, int) else (spt[k[0]][0], k[1])
            names += [common, lat]; alias |= search_aliases(common) | also_called_words(spt[k][2] if isinstance(k, int) else spt[k[0]][2])
        for w in search_words(' '.join([e['name'], e['place'], e['short'], e.get('kind') or '', qs[e['id']]] + names)) | alias:
            posting.setdefault(w, []).append(n)
    buckets = {}
    for w in sorted(posting):
        b = buckets.setdefault(search_bucket(w), {'w': [], 'p': []})
        ns = posting[w]   # already ascending
        b['w'].append(w); b['p'].append([v - (ns[i - 1] if i else 0) for i, v in enumerate(ns)])
    flat = [e['id'] for e in light]
    rows = [flat[i:i + SEARCH_ROWS] for i in range(0, len(flat), SEARCH_ROWS)]
    meta = {'n': len(light), 'rows': SEARCH_ROWS, 'buckets': sorted(buckets)}
    return meta, buckets, rows


SUGGEST_PER = 40   # most places and most species kept for one two-letter start (the app narrows them to what is typed)


def split_suggest(light, spt, sidx, pics=None):
    """Suggestions while typing (item #413): {two letters: {'p': places, 's': species}} for the first two letters of every word of a name.
    p: [id, name] in page order (the home list order, featured first). s: [latin, usual name, number of places, hosted picture file or 0, species id] most places first, then by name (the picture shows in the dropdown and in the Species tab's search, #443).
    The app keeps the entries whose name starts with what is typed above those that only have a word that starts with it."""
    count = {}
    for e in light:
        for k in {spt[k if isinstance(k, int) else k[0]][2] for k in sidx[e['id']]}: count[k] = count.get(k, 0) + 1
    out = {}
    for e in light:
        for w in search_words(e['name'] + ' ' + e['short']):
            b = out.setdefault(search_bucket(w), {'p': [], 's': []})['p']
            if len(b) < SUGGEST_PER and not any(x[0] == e['id'] for x in b): b.append([e['id'], e['name']])
    sp = sorted(((-count[k], c, l, k) for l, c, k in spt if k in count), key=lambda t: (t[0], t[1], t[2]))
    for neg, c, l, k in sp:
        al = (search_aliases(c) | also_called_words(k)) - search_words(c + ' ' + l)   # other words for the same name (#602) and for its former names (#1061): the row carries them as a sixth field the app matches against
        for w in search_words(c + ' ' + l) | al:
            b = out.setdefault(search_bucket(w), {'p': [], 's': []})['s']
            if len(b) < SUGGEST_PER and not any(x[0] == l for x in b): b.append([l, c, -neg, (pics or {}).get(k, 0), k] + ([' '.join(sorted(al))] if al else []))
    return out


def write_search(light, spt, sidx, qs, pilot, pics=None):
    """api/search/ (main) or api/search-pilot/: meta.json, w-<two letters>.json, rows-<n>.json. One build writes one folder; it replaces the folder's old files."""
    d = os.path.join(O('api'), 'search-pilot' if pilot else 'search'); os.makedirs(d, exist_ok=True)
    meta, buckets, rows = split_search(light, spt, sidx, qs)
    sug = split_suggest(light, spt, sidx, pics); meta['sug'] = sorted(sug)   # the two-letter starts that have suggestions
    files = {'meta.json': meta} | {'w-%s.json' % k: v for k, v in buckets.items()} | {'rows-%d.json' % i: r for i, r in enumerate(rows)} | {'s-%s.json' % k: v for k, v in sug.items()}
    for f in os.listdir(d):
        if f not in files: os.remove(os.path.join(d, f))
    for f, obj in files.items():
        open(os.path.join(d, f), 'w').write(json.dumps(obj, separators=(',', ':'), ensure_ascii=False))


# Species shared between places (items #252 and #253), worked out by the build so the app does not scan every place's species list.
# Same answers the app used to compute: RELATED (top 10 places by species in common, "Shares species with"), TIES (places that share a species found in
# 2 to 10 places, with the species names, for the map arcs) and SPECIES_PLACES (the places of each species found in 2 or more places, "Also found in").
RELATED_N = 10


DIET_N = 4   # what it eats and what eats it: at most this many of each on the species page (#447)


def species_diet(ecos, about, common, pics):
    """Adds 'ea' (what it eats) and 'eb' (what eats it) to the species files in about (by species id; common and pics are by species id too): [[usual name, number of places, hosted picture file or 0, species id], ...], the links found in
    the most places first, then by name. A link is a food link of a place (raw row [food, eater] with no third entry); resources and groups without a Latin name are left out."""
    places = {}; eats = {}; eaten = {}
    for e in ecos:
        lat = {n['id']: n['sid'] for n in e['nodes'] if not n.get('cat') and n.get('latin')}
        for l in set(lat.values()): places[l] = places.get(l, 0) + 1
        for r in e['raw']:
            if len(r) != 2 or r[0] not in lat or r[1] not in lat or lat[r[0]] == lat[r[1]]: continue
            a, b = lat[r[1]], lat[r[0]]   # a eats b
            eats.setdefault(a, {})[b] = eats.setdefault(a, {}).get(b, 0) + 1
            eaten.setdefault(b, {})[a] = eaten.setdefault(b, {}).get(a, 0) + 1
    latin = {k: f['l'] for k, f in about.items()}   # a tie on the number of places and the name is settled by the Latin name, as it always was
    def rows(d):
        return [[common.get(k, latin.get(k, k)), places.get(k, 0), pics.get(k, 0), k] for k, _ in sorted(d.items(), key=lambda kv: (-kv[1], common.get(kv[0], latin.get(kv[0], kv[0])).lower(), latin.get(kv[0], kv[0])))[:DIET_N]]
    for k, f in about.items():
        if eats.get(k): f['ea'] = rows(eats[k])
        if eaten.get(k): f['eb'] = rows(eaten[k])
    return places


RELATED_ROWS = 5   # the same family: at most this many on the species page (#448)


def species_related(about, common, pics, places):
    """Adds 'rl' (other species of the same family) to the species files in about: [[usual name, number of places, hosted picture file or 0, species id], ...], found in the most places first, then by name. Needs 'fa' (family) and 'l'; about, common, pics and places are by species id."""
    fam = {}; latin = {k: f['l'] for k, f in about.items()}
    for k, f in about.items():
        if f.get('fa'): fam.setdefault(f['fa'], []).append(k)
    for k, f in about.items():
        if not f.get('fa'): continue
        o = sorted((x for x in fam[f['fa']] if x != k), key=lambda x: (-places.get(x, 0), common.get(x, latin[x]).lower(), latin[x]))[:RELATED_ROWS]
        if o: f['rl'] = [[common.get(x, latin[x]), places.get(x, 0), pics.get(x, 0), x] for x in o]


def species_overlap(ecos):
    """-> (related, ties, species_places) for this set of places, in the order of the list. related[id] = [[id, species in common], ...] (at most 10, most first, ties in page order);
    ties[id] = [[other id, [species names]], ...] (most first, then by id); species_places[species id] = [place ids in page order] for every species, also one found in a single place (#420: the species page and the map filter need it)."""
    ids = [e['id'] for e in ecos]
    lists = {e['id']: [(n['sid'], n['name']) for n in e['nodes'] if not n.get('cat') and n.get('latin')] for e in ecos}
    by = {}
    for i in ids:
        for lat, name in lists[i]: by.setdefault(lat, []).append((i, name))
    related = {}
    for p in ids:
        c = {}
        for lat in {l for l, _ in lists[p]}:
            for o, _ in by[lat]:
                if o != p: c[o] = c.get(o, 0) + 1
        related[p] = [[o, c[o]] for o in sorted((o for o in ids if o in c), key=lambda o: -c[o])[:RELATED_N]]
    ties = {}
    for lat, g in by.items():
        if len(g) < 2 or len(g) > 10: continue
        for a, an in g:
            for b, _ in g:
                if a != b: ties.setdefault(a, {}).setdefault(b, []).append(an)
    ties = {a: [[b, t[b]] for b in sorted(t, key=lambda b: (-len(t[b]), b))] for a, t in ties.items()}
    sp = {}
    for lat, g in by.items():
        places = list(dict.fromkeys(i for i, _ in g))
        if len(places) >= 1: sp[lat] = places
    return related, ties, sp


TIES_N, TIES_NAMED = 16, 5   # places kept per place; the first TIES_NAMED also carry up to 3 species names (the map card lists 5, the arcs use up to 8 of those inside the view)


def tie_key(e):
    """The ties file of a place: a local place's region file; every other place by continent ('world-africa'), because one file for them all passed its size limit as parks were added."""
    return region_key(e) if e.get('level') == 'local' else 'world-' + slug(geoids.continent_name(e['conts'][0]))


def split_ties(light, ties):
    """{file name: {place id: [[other id, species in common, [first 3 names]] x5, then other ids]}}: one file per region (a US state, a continent, or for places that are not local, 'world-' and the continent).
    A tap on a place asks for the file of its region once. Only the first TIES_NAMED entries carry the count and names; the others are the bare id, in order."""
    files = {}
    for e in light:
        t = ties.get(e['id'])
        if not t: continue
        k = tie_key(e)
        files.setdefault('%s.json' % k, {})[e['id']] = [[b, len(names), names[:3]] if i < TIES_NAMED else b for i, (b, names) in enumerate(t[:TIES_N])]
    return dict(sorted(files.items()))


def write_ties(light, ties, pilot):
    """api/ties/ (main) or api/ties-pilot/: one file per region. One build writes one folder."""
    d = os.path.join(O('api'), 'ties-pilot' if pilot else 'ties'); os.makedirs(d, exist_ok=True)
    files = split_ties(light, ties)
    for f in os.listdir(d):
        if f not in files: os.remove(os.path.join(d, f))
    for f, obj in files.items():
        open(os.path.join(d, f), 'w').write(json.dumps(obj, separators=(',', ':'), ensure_ascii=False))


def species_bucket(sid):
    """The file a species is in: the first two letters or digits of its id (anything else dropped), padded with _."""
    return (re.sub(r'[^a-z0-9]', '', sid.lower()) + '__')[:2]


def split_species_places(sp):
    """{file name: {species id: [place ids]}}: sp is {species id: [place ids]}; the files are keyed by the species id (the stored sid of the species row, the key of the species' picture and description too) (#973)."""
    byid = {sid: list(dict.fromkeys(places)) for sid, places in sp.items()}
    files = {}
    for sid in sorted(byid): files.setdefault(species_bucket(sid), {})[sid] = byid[sid]
    return {'%s.json' % k: v for k, v in sorted(files.items())}


def write_species_places(sp, pilot):
    """api/species-places/ (main) or api/species-places-pilot/: one file per two-letter bucket. One build writes one folder."""
    d = os.path.join(O('api'), 'species-places-pilot' if pilot else 'species-places'); os.makedirs(d, exist_ok=True)
    files = split_species_places(sp)
    for f in os.listdir(d):
        if f not in files: os.remove(os.path.join(d, f))
    for f, obj in files.items():
        open(os.path.join(d, f), 'w').write(json.dumps(obj, separators=(',', ':'), ensure_ascii=False))


# The Species tab (#422): what the tab reads, in api/species-tab/ (main) and api/species-tab-pilot/. top.json: the species found in the most places; groups.json: the groups with
# their number of species and pages; g-<group>-<n>.json: one page of a group. A row is [usual name, number of places, hosted picture file or 0, species id] (no Latin name: the app shows the usual name and opens the species by its id), most places first, then by name.
TAB_TOP, TAB_PAGE = 60, 250
TAB_MIN = 5   # a group, order or family with fewer species than this is not a pill: its species join the Other of the level above (#534, owner, 11 Nov)
ORDER_NAMES = json.load(open(D('data', 'species', 'order_names.json'), encoding='utf-8'))['names']   # everyday names for the biggest orders (#534): data, see the note in the file
_TG = json.load(open(D('data', 'species', 'tab_groups.json'), encoding='utf-8'))   # the Species tab's groups and which classes are fish or reptiles (#534): data, see the note in the file
TAB_GROUPS = [tuple(g) for g in _TG['groups']]
TAB_FISH, TAB_REPTILES = set(_TG['fish']), set(_TG['reptiles'])


def species_group(tx):
    """The group key of a taxonomy record ({kingdom, class, ...}, or None when the species has none): the everyday groups, from the kingdom and the class."""
    k, c = (tx or {}).get('kingdom'), (tx or {}).get('class')
    if k == 'Animalia':
        return ('mammals' if c == 'Mammalia' else 'birds' if c == 'Aves' else 'reptiles' if c in TAB_REPTILES else 'amphibians' if c == 'Amphibia'
                else 'fish' if c in TAB_FISH else 'insects' if c == 'Insecta' else 'other')
    return 'plants' if k == 'Plantae' else 'other'


def order_key(name):
    """The file-name part of an order ('Carnivora' gives 'carnivora'); species with no order share 'other'."""
    return re.sub(r'[^a-z0-9]+', '-', (name or '').lower()).strip('-') or 'other'


def split_species_tab(sp, common, groupof, pics, orderof=None, min_species=TAB_MIN, latin=None):
    """{file name: content}. sp: {species id: [place ids]}; common: {species id: usual name}; groupof: {species id: group key}; pics: {species id: hosted file name};
    orderof: {species id: order name} (#519 level 2); latin: {species id: Latin name}, only to settle a tie in the order of the rows. min_species (#534): a group with fewer species joins the group Other; an order with fewer joins the Other of its group, which is always the last order. A group with two or more orders also gets o-<group>.json ([order key, order, species, pages] most species first) and
    g-<group>-<order key>-<n>.json pages; its row in groups.json then carries the number of orders as a fifth value."""
    latin = latin or {}
    rows = sorted(([latin.get(k, k), common.get(k, latin.get(k, k)), len(ids), pics.get(k, 0), k] for k, ids in sp.items()), key=lambda r: (-r[2], r[1].lower(), r[0]))   # [Latin name, usual name, places, picture, species id]; the Latin name is dropped before the rows ship
    files = {'top.json': rows[:TAB_TOP]}; groups = []
    size = collections.Counter(groupof.get(r[4], 'other') for r in rows)
    small = {k for k, n in size.items() if n < min_species and k != 'other'}   # too few species for a pill of their own
    for key, label in TAB_GROUPS:
        g = [r for r in rows if (('other' if groupof.get(r[4], 'other') in small else groupof.get(r[4], 'other'))) == key]
        if not g: continue
        pages = [g[i:i + TAB_PAGE] for i in range(0, len(g), TAB_PAGE)]
        for i, pg in enumerate(pages): files['g-%s-%d.json' % (key, i)] = pg
        row = [key, label, len(g), len(pages)]
        if orderof:
            by = {}
            for r in g: by.setdefault((orderof.get(r[4]) or '').strip(), []).append(r)
            rest = by.pop('', [])   # the species without an order and every order under min_species make the group's Other, which comes last
            for name in [n for n, rs in by.items() if len(rs) < min_species]: rest += by.pop(name)
            if rest: by[''] = sorted(rest, key=lambda r: (-r[2], r[1].lower(), r[0]))
            if len(by) > 1:
                olist = []
                for name, rs in sorted(by.items(), key=lambda kv: (kv[0] == '', -len(kv[1]), kv[0])):
                    k = order_key(name); pgs = [rs[i:i + TAB_PAGE] for i in range(0, len(rs), TAB_PAGE)]
                    for i, pg in enumerate(pgs): files['g-%s-%s-%d.json' % (key, k, i)] = pg
                    olist.append([k, ORDER_NAMES.get(name, name or 'Other'), len(rs), len(pgs)])
                files['o-%s.json' % key] = olist; row.append(len(olist))
        groups.append(row)
    files['groups.json'] = groups
    for k in files:   # the pages of species rows (top and the group and order pages) carry no Latin name: the app shows the usual name and opens a species by its id
        if k == 'top.json' or k.startswith('g-'): files[k] = [r[1:] for r in files[k]]
    return files


def write_species_tab(sp, common, groupof, pics, pilot, orderof=None, latin=None):
    d = os.path.join(O('api'), 'species-tab-pilot' if pilot else 'species-tab'); os.makedirs(d, exist_ok=True)
    files = split_species_tab(sp, common, groupof, pics, orderof, latin=latin)
    for f in os.listdir(d):
        if f not in files: os.remove(os.path.join(d, f))
    for f, obj in files.items():
        open(os.path.join(d, f), 'w').write(json.dumps(obj, separators=(',', ':'), ensure_ascii=False))


def add_overlap(webs, ecos, main_ids):
    """Put the related places into each place's own file. The files are shared by the main and the pilot page, so a main place keeps the main-set answer in 'rel'
    and, when the pilot set gives another answer or the place is pilot-only, the pilot one in 'relp'. (The ties are not here: a map tap needs them before the place
    file is open, so they are in api/ties/, see write_ties.)"""
    mrel, _, _ = species_overlap([e for e in ecos if e['id'] in main_ids])
    prel, _, _ = species_overlap(ecos)
    for e in ecos:
        i, w = e['id'], webs[e['id']]
        mine, theirs = mrel.get(i, []), prel.get(i, [])
        if i in main_ids and mine: w['rel'] = mine
        if i not in main_ids or mine != theirs:
            if theirs: w['relp'] = theirs
            elif i in main_ids: w['relp'] = []


def journey_cover_pictures(jpics, links):
    """The journey covers by journey id for api/species-pictures.json: `jpic` {journey id: [cover file (192 px; an older cover is 96 px under the same name), Wikipedia page]}, `jpicm` {id: credit} and `jpicl` [ids that have a larger copy]. Empty (so the file is
    unchanged) while photos/journey_pictures.json does not exist; the app adopts it later (docs/DATA-PLAN.md, "Journey pictures: by journey id", phase 5)."""
    if jpics['shape'] != 'journey': return {}
    ids = [c['id'] for c in links['cross'] if c.get('id') in jpics['pics']]
    out = {'jpic': {}, 'jpicm': {}, 'jpicl': []}
    for i in sorted(ids):
        r = dict(jpics['pics'][i])
        if r.get('lu'): r['lu'] = https_license(r['lu'])
        out['jpic'][i] = [r['f'], r.get('page') or r.get('wiki')]
        cr = species_pics.credit(r)
        if cr: out['jpicm'][i] = cr
        if jpics['large'].get(i) == r['f']: out['jpicl'].append(i)
    return out


def write_webs(webs, about, pictures=None):
    d = O('api'); os.makedirs(d, exist_ok=True)
    if os.path.isdir(O('webs')): shutil.rmtree(O('webs'))   # the folder used to be webs/ (#305): drop a stale copy so nothing serves the old path
    for f in os.listdir(d):
        if f.endswith('.json') and f[:-5] not in webs and f != 'species-pictures.json': os.remove(os.path.join(d, f))
    if pictures is not None:   # every hosted picture's entry and credit, for the journey and related-place views
        open(os.path.join(d, 'species-pictures.json'), 'w').write(json.dumps(pictures, separators=(',', ':'), ensure_ascii=False))
    for i, w in webs.items():
        open(os.path.join(d, i + '.json'), 'w').write(json.dumps(w, separators=(',', ':'), ensure_ascii=False))
    # one small file per species, named by the species id (the app asks for api/species/<id>.json when its sheet or page opens): l Latin name, n usual name, tl level, t description (when there is one), ph and phm the picture entry and credit (when hosted), cs the conservation status code LC NT VU EN CR EW EX (when Wikidata has one, #680)
    sd = os.path.join(d, 'species'); os.makedirs(sd, exist_ok=True); keep = set()
    for sid, f in about.items():
        open(os.path.join(sd, sid + '.json'), 'w').write(json.dumps(f, separators=(',', ':'), ensure_ascii=False)); keep.add(sid + '.json')
    for f in os.listdir(sd):
        if f not in keep: os.remove(os.path.join(sd, f))


def check(ecos, links, tpl, geo):
    cnames = {c['name']: c['cont'] for c in geo['countries']}
    snames = {s['name'] for s in geo['states']}
    icons = set(re.findall(r"^\s{4}(\w+): ['\"]?<|^\s{4}(\w+): (?:QUAD|WINGS|CANID)", tpl, re.M))
    icons = {a or b for a, b in icons}
    icons |= set(re.findall(r"^\s{4}(\w+): (?:QUAD|WINGS|CANID)", tpl, re.M))
    errs = []
    seen_ids = set()
    for e in ecos:
        if e['id'] in seen_ids: errs.append(e['id'] + ': duplicate place id')
        seen_ids.add(e['id'])
        e.setdefault('countries', [e['country']])
        if e['country'] not in e['countries']: e['countries'].insert(0, e['country'])
        for c in e['countries']:
            if c not in cnames: errs.append(e['id'] + ': unknown country ' + c)
        e['conts'] = sorted({cnames.get(c) for c in e['countries'] if cnames.get(c)})
        if cnames.get(e.get('country')) != e.get('cont'): errs.append(e['id'] + ': country/continent not found or mismatched')
        for s in e.get('states', []):
            if s not in snames: errs.append(e['id'] + ': unknown state ' + s)
        ids = [n['id'] for n in e['nodes']]
        if len(ids) != len(set(ids)): errs.append(e['id'] + ': duplicate ids')
        S = set(ids)
        for n in e['nodes']:
            if n['tl'] not in (0, 1, 2, 3, 4): errs.append('%s/%s bad tl' % (e['id'], n['id']))
            if not (0 <= n['xh'] <= 1): errs.append('%s/%s bad xh' % (e['id'], n['id']))
            if n.get('ic') not in icons: errs.append('%s/%s unknown icon %s' % (e['id'], n['id'], n.get('ic')))
        seen = set()
        for r in e['raw']:
            if r[0] not in S or r[1] not in S: errs.append('%s: edge %s' % (e['id'], r))
            k = tuple(r[:2]) + ((r[2],) if len(r) > 2 else ())
            if k in seen: errs.append('%s: dup edge %s' % (e['id'], r))
            seen.add(k)
        if not e.get('sources'): print('note: no sources for', e['id'])
    byid = {e['id']: {n['id'] for n in e['nodes']} for e in ecos}
    for c in links['cross']:
        for x in c['stops']:
            if x['node'] not in byid.get(x['eco'], ()): errs.append('cross %s bad end %s' % (c['id'], x))
    return errs


def app_source():
    """src/app.html with each line `__INCLUDE:app/<file>__` replaced by that file under src/ (item #257: the app is kept as several
    files, joined here before anything else, so the built page is the same single file as before). One level only; the pieces are cut on line boundaries."""
    return re.sub(r'^__INCLUDE:([\w./-]+)__\n', lambda m: open(P('src', m.group(1))).read(), open(P('src', 'app.html')).read(), flags=re.M)


def build(pilot, out_path, write=False, places=False):
    links, ecos = load_places(pilot)
    tpl = app_source()
    geo = json.load(open(D('data', 'geo', 'geo.json')))
    errs = check(ecos, links, tpl, geo)
    if errs:
        print('\n'.join(errs)); sys.exit(1)
    tab = species.table()
    used = {n['sid'] for e in ecos for n in e['nodes'] if n.get('sid')}   # the species ids on the nodes
    nodetitles = {}   # the titles a species' place nodes carry (wiki, canonicalWiki, latin), by species id: the old shape looked a picture up under them
    for e in ecos:
        for n in e['nodes']:
            if n.get('latin') and not n.get('cat'): nodetitles.setdefault(n['sid'], set()).update(k for k in (n['latin'], n.get('wiki'), n.get('canonicalWiki')) if k)
    sp = species_pics.load(paths.DATA_ROOT, nodetitles)   # the pictures by species id, from either shape on disk (lib/species_pics.py; #934)
    for _c in list(sp['pics'].values()) + list(sp['titles'].values()):
        if _c.get('lu'): _c['lu'] = https_license(_c['lu'])   # credit links are always https
    # the app reads our own hosted copies only: an entry is [hosted file name, Wikipedia page], and a species without a hosted copy has no entry (the placeholder shows)
    nps = node_photos.NodePhotos(paths.DATA_ROOT).pics
    light, webs, spt, sidx, qs = split(ecos, links, sp, nps)   # + the non-species node pictures by node id (photos/node_pictures.json; none until it exists)
    tax = species.taxonomy_of(tab)   # each species row's own GBIF match (#1802); `tab` is the species table read above
    groupof = {k: species_group(tax.get(k)) for _, _, k in spt}   # the Species tab's groups (#422), by species id
    orderof = {k: (tax.get(k) or {}).get('order') or '' for _, _, k in spt}   # and their orders (#519)
    # the species page (#420) reads one small file per species: its names, kind, description and own picture entry (api/species/<id>.json)
    common = {k: c for _, c, k in spt}   # usual names, by species id
    CS_WORDS = {'LC': 'Least concern', 'NT': 'Near threatened', 'VU': 'Vulnerable', 'EN': 'Endangered', 'CR': 'Critically endangered', 'EW': 'Extinct in the wild', 'EX': 'Extinct'}
    cons = {k: r['cons'] for k, r in tab.items() if (r.get('cons') or {}).get('c')}   # #680: the conservation status code (LC to EX) from Wikidata, kept in the species row (#1802); a row asked with no status ({none, at}) has none
    about = {}; pics = {}
    for k in sorted(used, key=lambda k: species.name_key(tab[k])):   # in Latin-name order, as the files have always been written
        row = tab.get(k)
        if not row or k not in common: continue
        f = {'l': row['latin'], 'n': common[k], 'tl': int(row['tl'])} | ({'ic': row['ic']} if row.get('ic') else {}) | ({'t': row['about']} if row.get('about') else {})
        c = cons.get(k)   # the row's own conservation status (#1802)
        if c: f['cs'] = c['c']; f['cl'] = CS_WORDS[c['c']]   # a species with no status has no cs; cl is the word the species page shows (#680)
        tx = tax.get(row['sid'])   # the group, order and family of the species page (#446); a species with no taxonomy record has none of them
        if tx: f['g'] = species_group(tx); f.update({a: tx[b] for a, b in (('od', 'order'), ('fa', 'family')) if tx.get(b)})
        own = sp['pics'].get(row['sid'])   # this species' own picture; a species without one shows none (#973 phase 4: no borrowing of a title's picture)
        if own: f['ph'] = [own['f'], own.get('page') or own.get('wiki')]; f['phm'] = species_pics.credit(own) or None; pics[k] = own['f']
        if own and sp['large'].get(row['sid']) == own['f']: f['pl'] = 1
        if f.get('phm') is None: f.pop('phm', None)
        about[row['sid']] = f
    species_related(about, common, pics, species_diet(ecos, about, common, pics))
    # the journey views need the pictures of the journeys themselves (their cover species and the species at their ends); every place brings its own
    byid = {e['id']: {n['id']: n for n in e['nodes']} for e in ecos}; js = {}; jn = {}   # js: the species id of each species at a journey end that has a hosted picture of its own (#973)
    for eco_id, node_ids in cross_ends(links).items():
        for nid in node_ids:
            n = byid.get(eco_id, {}).get(nid)
            if n:
                sid = n['sid'] if n.get('latin') and not n.get('cat') else None
                if sid and sp['pics'].get(sid): js[sid] = sp['pics'][sid]
                nid = node_photos.node_id(n.get('wiki')) if n.get('cat') and n.get('wiki') else None   # a non-species node at a journey end (sunlight, rain...) has its picture by node id (#976, #973 phase 4)
                if nid and nps.get(nid): jn[nid] = nps[nid]
    jp = {}   # by species id only: the title keys are gone (#973 phase 4)
    jpm_ids = {}
    for sid, r in sorted(js.items()):
        jp[sid] = [r['f'], r.get('page') or r.get('wiki')]
        if species_pics.credit(r): jpm_ids[sid] = species_pics.credit(r)
    for nid, r in sorted(jn.items()):
        jp['node:' + nid] = [r['f'], r.get('page') or r.get('wiki')]
        cr = {k: r[k] for k in ('a', 'l', 'lu', 'p') if r.get(k)}
        if cr.get('lu'): cr['lu'] = https_license(cr['lu'])
        if cr: jpm_ids['node:' + nid] = cr
    if write: add_overlap(webs, ecos, set(links['order']))
    pictures = {'ph': jp, 'phm': jpm_ids}
    pictures.update(journey_cover_pictures(journey_pics.load(paths.DATA_ROOT), links))   # additive: the covers by journey id, only once photos/journey_pictures.json exists (lib/journey_pics.py)
    if write: write_webs(webs, about, pictures)
    if places: clear_old_places_files(); write_regions(light, pilot); write_search(light, spt, sidx, qs, pilot, pics); ov = species_overlap(ecos); write_species_places(ov[2], pilot); write_species_tab(ov[2], common, groupof, pics, pilot, orderof, latin={k: l for l, _, k in spt}); write_ties(light, ov[1], pilot)
    data = json.dumps({'couple': links['couple'], 'cross': links['cross']},
                      separators=(',', ':'), ensure_ascii=False).replace('</', '<\\/')
    if places: write_journeys(data, pilot)
    # big data goes in as JSON.parse("...") rather than a JavaScript object literal: the browser parses JSON text about twice as fast
    lit = lambda text: "JSON.parse('" + text.replace('\\', '\\\\').replace("'", "\\'").replace('\u2028', '\\u2028').replace('\u2029', '\\u2029') + "')"   # single quotes: the JSON has many double quotes, which would each need a backslash
    tpl = tpl.replace('__PLACES_SFX__', '-pilot' if pilot else '')
    tpl = species_address(tpl)
    tpl = tpl.replace('__PLACES_DIR__', 'pilot' if pilot else 'main').replace('__NLOCAL__', str(sum(1 for e in light if e.get('level') == 'local')))
    out = tpl.replace('<!--__BOOT__-->', boot_html()).replace('__GEO__', lit(json.dumps({'continents': geo['continents'], 'states': [{'id': x['id'], 'name': x['name']} for x in geo['states']], 'countries': [{k: v for k, v in c.items() if k != 'cont'} for c in geo['countries']]}, separators=(',', ':'), ensure_ascii=False).replace('</', '<\\/')))
    out = out.replace('__PHOTO_REGISTRY__', open(P('src', 'photo-registry.js')).read())
    ml = P('node_modules', 'maplibre-gl', 'dist')
    out = out.replace('/*__MLCSS__*/', open(os.path.join(ml, 'maplibre-gl.css')).read())
    mlver = ml_version()
    open(O('geo-states.json'), 'w').write(json.dumps(geo['states'], separators=(',', ':'), ensure_ascii=False))   # US state outlines: their own file, fetched after the map
    shutil.copyfile(os.path.join(ml, 'maplibre-gl.js'), O('maplibre-gl-%s.js' % mlver))   # the map library is its own file (not part of the page): see the loader in src/app.html
    out = out.replace('__MLVER__', mlver)
    d3ver = json.load(open(P('node_modules', 'd3', 'package.json')))['version']
    shutil.copyfile(P('node_modules', 'd3', 'dist', 'd3.min.js'), O('d3-%s.js' % d3ver))   # the diagram library is its own file, loaded when a food web or journey map is first needed
    out = out.replace('__D3VER__', d3ver)
    tv = chunk_version(); shutil.copyfile(P('src', 'chunks', 'species-tab.js'), O('species-tab-%s.js' % tv))   # app code that is not in the first view: loaded when the Species tab first opens (#422)
    out = out.replace('__TABVER__', tv)
    pv = chunk_version('pulse'); shutil.copyfile(P('src', 'chunks', 'pulse.js'), O('pulse-%s.js' % pv)); out = out.replace('__PULSEVER__', pv)   # the attention pulse (#689): loaded a moment after the map settles
    if out_path == O('index.html'): open(O('index.unmin.html'), 'w').write(out)   # the page before minifying, for the tests that cut code out of it by its text (tests/data/*_lookup.test.mjs); not committed
    out = minify_page(out)   # last, after every placeholder is filled
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    open(out_path, 'w').write(out)
    print('built %s: %d bytes, %d places, %d nodes' % (os.path.relpath(out_path, paths.OUT_ROOT), len(out), len(ecos), sum(len(e['nodes']) for e in ecos)))
    return out


def boot_html():
    """The start screen shown while the page's scripts and the map download: the app logo, big, and the name. Removed (fade) when the map has drawn."""
    icon = base64.b64encode(open(P('icon-192.png'), 'rb').read()).decode()
    return ('<div id="boot" aria-hidden="true"><div class="bt"><img src="data:image/png;base64,' + icon + '" alt="" width="160" height="160">'
            '<b>Connected Earth</b><span>See how nature is connected</span><i class="bar"></i></div></div>')


def ml_version():
    return json.load(open(P('node_modules', 'maplibre-gl', 'package.json')))['version']


def build_id(html):
    return hashlib.md5(html.encode()).hexdigest()[:8]


def species_base():
    """The address that serves the species files when they are published apart from the app (item #692): the environment variable SPECIES_BASE, with a closing slash, or '' when
    they are served from the app's own address (GitHub Pages and a single payload)."""
    b = os.environ.get('SPECIES_BASE', '').strip()
    if b and not re.match(r'^https://[a-z0-9.-]+(:\d+)?/([\w./-]*/)?$', b + ('' if b.endswith('/') else '/')):
        raise SystemExit('SPECIES_BASE must be an https address ending in a slash: ' + b)
    return b + ('/' if b and not b.endswith('/') else '')


def species_address(text):
    """Fill the species placeholders. With no SPECIES_BASE the text becomes exactly what it was before the placeholders existed, so the first view does not grow."""
    b = species_base()
    own = 'location.pathname.replace(/[^\\/]*$/, "").replace(/(pilot|preview\\/[^\\/]+)\\/$/, "")'
    return text.replace('__SPECIES_ROOT__', json.dumps(b) if b else 'root').replace('__SPECIES_PHOTOS__', json.dumps(b) if b else own)


def esbuild(code, loader):
    """Minified JavaScript or CSS (esbuild, a dev dependency: not bundling, no downlevelling, so top-level names stay as the page's scripts share them). Fails the build if esbuild cannot do it."""
    exe = P('node_modules', '.bin', 'esbuild')
    if not os.path.exists(exe): raise SystemExit('esbuild is missing: run npm ci (the build minifies the page, #734)')
    r = subprocess.run([exe, '--minify', '--loader=' + loader, '--log-level=warning'], input=code.encode('utf-8'), capture_output=True)
    if r.returncode: raise SystemExit('esbuild failed on a %s block:\n%s' % (loader, r.stderr.decode('utf-8', 'replace')[:600]))
    return r.stdout.decode('utf-8')


def minify_page(html):
    """The page with each inline <script> (plain JavaScript) and <style> block minified (#734). Blocks that are not plain JavaScript or CSS, or are empty, are left alone."""
    def js(m):
        if m.group(1).strip() or not m.group(2).strip(): return m.group(0)
        return '<script>' + esbuild(m.group(2), 'js').rstrip('\n') + '</script>'
    def css(m): return '<style>' + esbuild(m.group(1), 'css').rstrip('\n') + '</style>' if m.group(1).strip() else m.group(0)
    html = re.sub(r'<script([^>]*)>(.*?)</script>', js, html, flags=re.S)
    return re.sub(r'<style[^>]*>(.*?)</style>', css, html, flags=re.S)


def chunk_version(name='species-tab'):
    return hashlib.md5(open(P('src', 'chunks', name + '.js'), 'rb').read()).hexdigest()[:8]


def stamp_sw(main_html):
    bid = build_id(main_html)
    open(O('sw.js'), 'w').write(open(P('src', 'sw.template.js')).read().replace('__BUILD__', bid).replace('__MLVER__', ml_version()).replace('__D3VER__', json.load(open(P('node_modules', 'd3', 'package.json')))['version']).replace('__TABVER__', chunk_version()).replace('__PULSEVER__', chunk_version('pulse')).replace('__SPECIES_HOSTS__', ', ' + json.dumps(urllib.parse.urlparse(species_base()).hostname) if species_base() else ''))
    print('sw.js stamped', bid)


if __name__ == '__main__':
    a = sys.argv[1:]
    if '--all' in a or '--fixture' in a:
        main = build(False, O('index.html'), places=True)
        build(True, O('pilot', 'index.html'), write=True, places=True)
        stamp_sw(main)
        if '--fixture' in a and os.path.isdir(D('photos', 'places')): shutil.copytree(D('photos', 'places'), O('photos', 'places'), dirs_exist_ok=True)   # the fixture's place pictures and their list, next to the page as on the site
        if '--fixture' in a and os.path.isdir(D('photos', 'places-lg')): shutil.copytree(D('photos', 'places-lg'), O('photos', 'places-lg'), dirs_exist_ok=True)   # and their larger copies (#727)
        if '--fixture' in a:   # the fixture's species pictures (medium and large copies), next to the pages like the place pictures
            for sub in ('species-md', 'species-lg', 'nodes'):
                if os.path.isdir(D('photos', sub)): shutil.copytree(D('photos', sub), O('photos', sub), dirs_exist_ok=True)
        if '--fixture' in a:   # the files the service worker keeps when it installs (SHELL_FILES in src/sw.template.js): without them the install fails and the worker never becomes ready
            for f in ('manifest.webmanifest', 'icon-192.png', 'icon-512.png', 'apple-touch-icon.png'): shutil.copyfile(P(f), O(f))
            if os.path.isdir(D('data', 'outlines')): shutil.copytree(D('data', 'outlines'), O('data', 'outlines'), dirs_exist_ok=True)   # the park outlines the app fetches next to the page (data/outlines/<id>.json), as on the site
        if '--fixture' in a: open(O('.ready'), 'w').write('ok\n')   # written last: the tests wait for it (tests/app/helper.mjs)
    else:
        out = a[a.index('--out') + 1] if '--out' in a else O('dist', 'index.html')
        build('--pilot' in a, out)
