#!/usr/bin/env python3
"""conservation.py [batch size, default 150] [limit of names, default all]: the conservation status of each species, from Wikidata (#680).
Wikidata states a species' conservation status (property P141) as a CC0 statement, using the IUCN category items. For each species in the table (by its Latin
name, property P225) this keeps the one best-ranked value and stores a short code: LC, NT, VU, EN, CR, EW, EX (DD, data deficient, is not stored: there is no
status to show). A species with no value, or with two different best-ranked values, is recorded as asked with no status. Writes each species row's `cons`
{"c": code, "q": Wikidata item, "at": day} or {"none": true, "at": day} (#1802 stage 3: the row is the one place; the Latin name is only what Wikidata is asked by) and prints how many species were found. Only query.wikidata.org is asked (an allowed host, Wikimedia
CC0); nothing is taken from IUCN itself. Resumable: species whose row already has a `cons` are not asked again unless --again."""
import json, os, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'lib')); import fetch
sys.path.insert(0, os.path.join(ROOT, 'build')); import species
UA = 'ConnectedEarth/1.0 (https://connected-earth-5ps.pages.dev/; data job)'
CODES = {'Q211005': 'LC', 'Q719675': 'NT', 'Q278113': 'VU', 'Q11394': 'EN', 'Q96377276': 'EN', 'Q219127': 'CR', 'Q239509': 'EW', 'Q237350': 'EX'}   # Wikidata items for the IUCN categories (EN is both Q11394 and, as 'Endangered status', Q96377276: 117 species use the latter, found by the unmapped report)

def query(names):
    """SPARQL asking the best-ranked conservation status of every taxon with one of these names."""
    vals = ' '.join('"%s"' % n.replace('\\', '').replace('"', '') for n in names)
    return 'SELECT ?n ?i ?s WHERE { VALUES ?n { %s } ?i wdt:P225 ?n ; wdt:P141 ?s . }' % vals

def parse(rows, unknown=None):
    """{name: {"c": code, "q": item}} from SPARQL bindings: unknown categories (DD and others) are dropped, and a name whose items give different codes is dropped."""
    seen = {}
    for r in rows:
        name = r['n']['value']; item = r['i']['value'].rsplit('/', 1)[-1]; code = CODES.get(r['s']['value'].rsplit('/', 1)[-1])
        if code: seen.setdefault(name.lower(), set()).add((code, item))
        elif unknown is not None: unknown[r['s']['value'].rsplit('/', 1)[-1]] += 1   # #680: which status items are not mapped (an IUCN category missing from CODES shows up here)
    out = {}
    for name, vals in seen.items():
        if len({c for c, _ in vals}) == 1: c, q = sorted(vals)[0]; out[name] = {'c': c, 'q': q}
    return out

def by_id(found, sid_of):
    """{species id: entry} from parse()'s {lowercase name: entry}; sid_of is {lowercase name: species id}. A name no species row has is dropped."""
    return {sid_of[n]: v for n, v in found.items() if n in sid_of}

def sparql(q):
    for t in range(5):
        try:
            r = urllib.request.Request('https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(q), headers={'User-Agent': UA, 'Accept': 'application/sparql-results+json'})
            return json.load(fetch.urlopen(r, timeout=120))['results']['bindings']
        except Exception as ex:
            print('retry', t, ex, file=sys.stderr); time.sleep(10 * (t + 1))
    return None

def fill(root, ask, size=150, limit=0, again=False, pause=2):
    """Ask the status of every taxon row under `root` that has none recorded (`again`: every taxon row) and write it, or `none`, on the row. `ask(latin names)` -> SPARQL bindings, or None on failure (the run stops there).
    Returns (rows given a status, rows asked with no status, {name: status} found, unmapped status items)."""
    from collections import Counter; unknown = Counter()
    sys.path.insert(0, os.path.join(ROOT, 'jobs')); import recheck, rows as rowlib
    tab = species.table(root); sid_of = {species.name_key(r): k for k, r in tab.items()}   # Wikidata is asked by Latin name; everything stored is by species id
    todo = [k for k in tab if tab[k].get('sk') == 'taxon' and (again or not tab[k].get('cons'))]   # a row's own `cons` (a status, or `none`) means it was asked
    if limit: todo = todo[:limit]
    have = {}; nones = {}
    for i in range(0, len(todo), size):
        batch = todo[i:i + size]; got = ask([tab[k].get('latin') or tab[k]['name'] for k in batch])
        if got is None: print('batch failed, stopping', file=sys.stderr); break
        today = time.strftime('%Y-%m-%d', time.gmtime())   # the day Wikidata was read (#1662)
        found = {k: dict(v, at=today) for k, v in by_id(parse(got, unknown), sid_of).items() if k in batch}; have.update(found)
        nones.update({k: {'none': True, 'at': today} for k in batch if k not in found})   # asked, and Wikidata has no status
        if pause: time.sleep(pause)
    kept = {k: r['cons'] for k, r in tab.items() if (r.get('cons') or {}).get('c') and k not in have and k not in nones}   # fill_cons clears any status it is not given: hand it the ones not asked again (23 Dec: 2,217 were wiped)
    c, _ = recheck.fill_cons(root, dry=False, cons=dict(kept, **have))   # each species' status goes in its own row
    w = rowlib.Rows(root)
    for k, n in nones.items(): w.update(k, {'cons': n})
    return c, len(nones), have, unknown

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    size = int(args[0]) if args else 150; limit = int(args[1]) if len(args) > 1 else 0
    c, n, have, unknown = fill(ROOT, lambda names: sparql(query(names)), size, limit, '--again' in sys.argv)
    from collections import Counter
    print('rows updated: %d; %d asked with no status' % (c, n))
    print('asked %d names, %d have a status (%.0f%%)' % (len(have) + n, len(have), 100.0 * len(have) / max(1, len(have) + n)))
    print(dict(Counter(v['c'] for v in have.values())))
    print('unmapped status items (Wikidata id: count):', dict(unknown.most_common(15)))
