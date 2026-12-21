#!/usr/bin/env python3
"""Shared species table. data/species/rows/ holds one file per species, named by its id (sid); table() returns {sid: row}:
the usual name, wiki page, icon, description, trophic level, category and badge.
A place file keeps for each species only its species id (`sp`), position (xh) and whatever differs from the shared row.
  python3 build/species.py pack   fold place files into the table and slim them (safe to repeat)
  python3 build/species.py unpack write full nodes back into place files (for inspection)
The build calls join() so the app receives full nodes either way."""
import unicodedata, json, os, re, sys, collections, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))
import paths
ROOT = paths.DATA_ROOT   # data/ lives here; the repository unless CE_DATA_ROOT is set (#787)
TABLE = os.path.join(ROOT, 'data', 'species', 'species.json')
ROWS = os.path.join(ROOT, 'data', 'species', 'rows')   # #276 step 2: one file per species, data/species/rows/<first two letters of sid>/<sid>.json
NODES = os.path.join(ROOT, 'data', 'nodes', 'rows')   # #976: the rows of non-species nodes (sunlight, rain, soil, a river, a current: `sk` resource), one file each, data/nodes/rows/<first two letters of sid>/<sid>.json; they are not species and have no species picture
ORDER = ['id', 'name', 'latin', 'tl', 'xh', 'wiki', 'canonicalWiki', 'desc', 'ic', 'cat', 'badge']
SHARED = ['latin', 'name', 'tl', 'wiki', 'desc', 'ic', 'cat', 'badge']
key = lambda n: (n.get('latin') or n['name']).lower()

def same_name(a, b):
    """#887 step 7 and R5a: two names that differ only in capitals, spacing, punctuation, an accent or gray/grey ("Common Raven", "Common raven") are one name."""
    n = lambda x: re.sub(r'[^a-z0-9]+', '', unicodedata.normalize('NFKD', (x or '').lower()).encode('ascii', 'ignore').decode()).replace('gray', 'grey')   # R5a (26 Nov): an accent and gray/grey are the same name
    return bool(a) and bool(b) and a != b and n(a) == n(b)

GROUP = re.compile(r' spp\.?|,| and |\(|&|/')
def slug(k): return re.sub(r'[^a-z0-9]+', '-', k.lower()).strip('-')
def kind_of(k, row):
    """taxon = one kind of organism at any rank (species, genus, family); group = several named together (a genus, 'bacteria, fungi and worms'); resource = a non-living input (soil, rain, sunlight)."""
    if row.get('cat'): return 'resource'
    return 'group' if GROUP.search(k) else 'taxon'
def assign(new, old):
    """Every row gets a stable id (sid) and a kind (sk). An id is given once and never recomputed from the name, so it survives renames and merges."""
    used = {r['sid'] for r in old.values() if r.get('sid')}
    for k in sorted(new):
        o = old.get(k, {})
        sid = o.get('sid')
        if not sid:
            base = slug(k) or 'x'; sid = base; n = 2
            while sid in used: sid = '%s-%d' % (base, n); n += 1
            used.add(sid)
        new[k]['sid'] = sid; new[k]['sk'] = o.get('sk') or kind_of(k, new[k])

def row_path(sid, rows=None, node=False):
    rows = rows or (NODES if node else ROWS)
    return os.path.join(rows, sid[:2], sid + '.json')

def read_rows(*dirs):
    out = {}
    for rows in dirs:
        if not os.path.isdir(rows): continue
        for d in sorted(os.listdir(rows)):
            for f in sorted(os.listdir(os.path.join(rows, d))):
                if f.endswith('.json'):
                    r = json.load(open(os.path.join(rows, d, f)))
                    out[r['sid']] = r
    return dict(sorted(out.items()))

def taxonomy_of(tab):
    """{species id: its GBIF match}: each species row's own `tax` (#1802 stage 2c). Rows with no match are left out, as data/species/taxonomy.json did."""
    return {sid: r['tax'] for sid, r in tab.items() if r.get('tax')}

def taxonomy(root=None):
    return taxonomy_of(table(root))

def table(root=None):
    """The species table {species id (sid): row}. Read from the row files when data/species/rows/ exists, else from the one old file (keyed by name, rows without an id keep their name as key)."""
    root = root or ROOT
    rows = os.path.join(root, 'data', 'species', 'rows')
    if os.path.isdir(rows): return read_rows(rows, os.path.join(root, 'data', 'nodes', 'rows'))   # species rows and node rows: a place node points at either with `sp`
    old = os.path.join(root, 'data', 'species', 'species.json')
    return {r.get('sid') or k: r for k, r in json.load(open(old)).items()} if os.path.exists(old) else {}

def name_key(r): return (r.get('latin') or r['name']).lower()

def by_name(tab=None):
    """The table keyed by lowercase Latin name (or name) instead of id: for the few steps that start from a name (the vote in pack, the about lines, the conservation list)."""
    return {name_key(r): r for r in (table() if tab is None else tab).values()}

def write_row(r, rows=None):
    p = row_path(r['sid'], rows, node=r.get('sk') == 'resource'); os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(r, open(p, 'w'), indent=1, ensure_ascii=False)

def split():
    """One-off: write every row of the old file as its own file (existing rows are marked src 'legacy': who wrote them is not known) and remove the old file."""
    old = json.load(open(TABLE)); n = 0
    for k, r in old.items():
        write_row({**r, 'src': 'legacy'}); n += 1
    os.remove(TABLE)
    print(n, 'row files written; old species.json removed')

def join(eco, tab):
    import diets
    eco = diets.join(eco, tab)   # #256: the evidence of an eating link that the place does not hold itself comes from data/diets/
    out = []
    by_sid = {r['sid']: r for r in tab.values() if r.get('sid')}   # #1013: a place node names its species row by the row's id (`sp` is a sid, not the Latin name)
    for n in eco['nodes']:
        if 'sp' in n and n['sp'] not in by_sid: raise SystemExit('%s: node %s names species id %r, which is not a row of the species table (run build/species.py pack)' % (eco.get('id'), n.get('id'), n['sp']))
        base = {k: v for k, v in by_sid[n['sp']].items() if k not in ('about', 'aboutFrom', 'nameFrom', 'tax', 'cons', 'sid', 'sk', 'src', 'at', 'descFrom')} if 'sp' in n else None
        full = {**(base or {}), **{k: v for k, v in n.items() if k not in ('sp', 'no')}}
        for f in n.get('no', []): full.pop(f, None)
        full.pop('rc', None)   # #1921: the count is only for the sentence below
        if base is not None and (by_sid[n['sp']].get('descFrom') or {}).get('rule') == 'role-v1' and 'desc' not in full:   # a role-v1 row stores no sentence: it is built from the row and the node count
            import roledesc; built = roledesc.sentence(full.get('name'), full.get('latin'), full.get('tl'), n.get('rc'))
            if built: full['desc'] = built
        if base is not None and 'cat' not in full and full.get('latin'): full['sid'] = n['sp']   # #1013: a species node keeps the id of its row, so the build never works one out from the name (a node with a category is a resource and has a concept id, nid, instead; a node with no Latin name, like Himalaya's lichens, is not a species page and gets none; a place can drop the row's `cat` with `no`, as Togo does for its termites)
        if base and base.get('wiki') and full.get('wiki') and full['wiki'] != base['wiki']:
            full['canonicalWiki'] = base['wiki']
        out.append({k: full[k] for k in ORDER if k in full} | {k: v for k, v in full.items() if k not in ORDER})
    eco['nodes'] = out
    return eco

def load(path):
    return join(json.load(open(path)), table())

def files():
    d = 'data/places'
    names = [f for f in os.listdir(os.path.join(ROOT, d)) if f.endswith('.json') and f not in ('links.json', 'order.json', 'species.json', 'bounds.json')]
    pilot = lambda f: json.load(open(os.path.join(ROOT, d, f))).get('stage') == 'pilot'
    # main places first, then the pilot ones, each sorted by name: the pack counts votes in this order, and a tie goes to the first seen
    for f in sorted(names, key=lambda f: (pilot(f), f)):
        yield os.path.join(ROOT, d, f)

def pack():
    tab = table(); old = by_name(tab); ecos = {}; raw = {}
    by_sid = {r['sid']: r for r in tab.values() if r.get('sid')}
    def rowkey(r, n):   # #1088: a node that names its row (`sp`) is counted under that row, not under the name it may override
        return name_key(by_sid[r['sp']]) if r.get('sp') in by_sid else key(n)
    own_ev = {}   # #256: a place keeps only its own `ev` (the table holds the rest); the join below fills it in for counting, and the file is written back with what it had
    for p in files():
        d = json.load(open(p)); own_ev[p] = d['ev'] if 'ev' in d else None; raw[p] = [dict(n) for n in d['nodes']]; ecos[p] = join(d, tab)   # full nodes
    seen = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for p, e in ecos.items():
        for r, n in zip(raw[p], e['nodes']):
            for f in SHARED:
                seen[rowkey(r, n)][f][json.dumps(n.get(f), ensure_ascii=False)] += 1
    new = {}; rows_mode = os.path.isdir(ROWS)
    for k, fs in sorted(seen.items()):
        row = {}
        for f in SHARED:
            v, c = fs[f].most_common(1)[0]
            if v != 'null': row[f] = json.loads(v)
        if old.get(k, {}).get('about'): row['about'] = old[k]['about']
        if old.get(k, {}).get('aboutFrom'): row['aboutFrom'] = old[k]['aboutFrom']
        if old.get(k, {}).get('nameFrom'): row['nameFrom'] = old[k]['nameFrom']
        if old.get(k, {}).get('tax'): row['tax'] = old[k]['tax']
        if old.get(k, {}).get('cons'): row['cons'] = old[k]['cons']
        new[k] = row
    if rows_mode:
        # The row files are the source of truth: an existing row is never rewritten by a vote, and pack never creates one.
        missing = sorted(k for k in new if k not in old)
        if missing:   # #1214: pack never creates a row. A row is made whole by the species process (data-addspecies: picture, summary, taxonomy; R8), then pack runs again.
            sys.exit('pack: %d species named by a place have no row, and pack no longer creates rows (#1214). Add them with data-addspecies (docs/ADD-SPECIES.md), or use a species that has a row: %s' % (len(missing), ', '.join(missing[:12]) + (' ...' if len(missing) > 12 else '')))
        new = {k: old[k] for k in new}
    assign(new, old)
    for p, e in ecos.items():
        slim = []
        for r, n in zip(raw[p], e['nodes']):
            k = rowkey(r, n); row = new[k]
            s = {'id': n['id'], 'sp': row['sid'], 'xh': n['xh']}
            if isinstance(r.get('rc'), int): s['rc'] = r['rc']   # #1921: the count of a role-v1 sentence stays on the node
            built = (row.get('descFrom') or {}).get('rule') == 'role-v1' and 'rc' in s
            for f in SHARED:
                if f == 'desc' and built and 'desc' not in r: continue   # the build makes the sentence (a node that stored its own text keeps it)
                if n.get(f) == row.get(f): continue
                if f in n: s[f] = n[f]
                else: s.setdefault('no', []).append(f)
            slim.append(s)
        e['nodes'] = slim
        if own_ev[p] is None: e.pop('ev', None)
        else: e['ev'] = own_ev[p]
        json.dump(e, open(p, 'w'), ensure_ascii=False)
    if not rows_mode: json.dump(new, open(TABLE, 'w'), indent=1, ensure_ascii=False)
    print(len(new), 'species rows;', sum(len(e['nodes']) for e in ecos.values()), 'place entries')
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib')); import place_inputs   # #887 step 5b: the food web of each place is recorded after every pack, so a web that changed without a pack fails the validator
    print('food web records: %d written' % len(place_inputs.stamp(ROOT)))
    import diets
    if os.path.isdir(diets.dir_of()):   # #256: new eating links go into data/diets/ in the same step, so every job and CI check that runs this pack covers the table too
        s = diets.pack(src=os.environ.get('SPECIES_SRC')); print('eating links: %d new pairs, %d evidence entries moved to data/diets/' % (s['new_pairs'], s['ev_dropped']))

def clean(t):
    import re
    t = re.sub(r'\s*\((?:[^()]*;[^()]*|[^()]*/[^()]*|[^()]*listen[^()]*)\)', '', t or '')
    t = re.sub(r'\s*\([^()]*(?: or |[A-Z][a-z]+ [a-z]{3,})[^()]*\)', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    if len(t) > 200:
        cut = t[:200]; i = max(cut.rfind('. '), 0)
        t = t[:i + 1] if i > 60 else cut.rsplit(' ', 1)[0] + '…'
    return t

# Wikipedia titles that land on a page that is not about the species: disambiguation pages, people, towns, myths.
NOT_ABOUT = re.compile(r"may refer to|(?:can|could) refer to:|share the common name|is a common name that|:\s*$|\b(given name|female name|male name|surname|unincorporated community|census-designated|is a (village|town|city|municipality|commune)|is an? (album|film|song|band(?![-\w])|novel|company|television))\b", re.I)
def about():
    tab = table(); src = json.load(open(os.path.join(ROOT, 'data', 'species', 'about.json'))); n = 0
    stamps = json.load(open(os.path.join(ROOT, 'data', 'species', 'about_source.json'))) if os.path.exists(os.path.join(ROOT, 'data', 'species', 'about_source.json')) else {}
    before = {r['sid']: json.loads(json.dumps(r)) for r in tab.values()}
    for r in tab.values():
        t = clean(src.get(r.get('wiki'), ''))
        if t and len(t) > 30 and not r.get('cat') and not NOT_ABOUT.search(t): r['about'] = t; n += 1
        else: r.pop('about', None)
        st = stamps.get(r.get('wiki')) or {}   # #1802: the row records the page, revision and day its sentence was read from (the same fact as about_source.json, now kept with the species)
        if r.get('about') and isinstance(st.get('rev'), int) and st.get('at'): r['aboutFrom'] = {'title': r['wiki'], 'rev': st['rev'], 'at': st['at']}
        else: r.pop('aboutFrom', None)
    if os.path.isdir(ROWS):
        for r in tab.values():
            if r != before[r['sid']]: write_row(r)
    else: json.dump(by_name(tab), open(TABLE, 'w'), indent=1, ensure_ascii=False)
    print(n, 'rows have an about line')

if __name__ == '__main__' and sys.argv[1:] == ['pack']: pack()
if __name__ == '__main__' and sys.argv[1:] == ['about']: about()
if __name__ == '__main__' and sys.argv[1:] == ['split']: split()
