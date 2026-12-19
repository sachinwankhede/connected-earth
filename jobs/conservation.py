#!/usr/bin/env python3
"""conservation.py [batch size, default 150] [limit of names, default all]: the conservation status of each species, from Wikidata (#680).
Wikidata states a species' conservation status (property P141) as a CC0 statement, using the IUCN category items. For each species in the table (by its Latin
name, property P225) this keeps the one best-ranked value and stores a short code: LC, NT, VU, EN, CR, EW, EX (DD, data deficient, is not stored: there is no
status to show). A species with no value, or with two different best-ranked values, gets no entry. Writes data/species/conservation.json
{species id: {"c": code, "q": Wikidata item}} (#1024: the id of the species row; the Latin name is only what Wikidata is asked by) and prints how many species were found. Only query.wikidata.org is asked (an allowed host, Wikimedia
CC0); nothing is taken from IUCN itself. Resumable: species already in the file are not asked again unless --again."""
import json, os, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'lib')); import fetch
sys.path.insert(0, os.path.join(ROOT, 'build')); import species
OUT = os.path.join(ROOT, 'data/species/conservation.json'); ASKED = os.path.join(ROOT, 'data/species/conservation_asked.json')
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

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]; again = '--again' in sys.argv
    size = int(args[0]) if args else 150; limit = int(args[1]) if len(args) > 1 else 0
    from collections import Counter; unknown = Counter()
    have = json.load(open(OUT)) if os.path.exists(OUT) and not again else {}
    tab = species.table(); sid_of = {species.name_key(r): k for k, r in tab.items()}   # Wikidata is asked by Latin name; everything stored is by species id
    asked = set(have) | set(json.load(open(ASKED)) if os.path.exists(ASKED) and not again else []) | ({k for k, r in tab.items() if r.get('cons')} if not again else set())   # the rows' own `cons` (a status, or `none`) counts as asked (#1802)
    todo = [k for k in tab if k not in asked]
    nones = {}
    if limit: todo = todo[:limit]
    for i in range(0, len(todo), size):
        batch = todo[i:i + size]; rows = sparql(query([tab[k].get('latin') or tab[k]['name'] for k in batch]))
        if rows is None: print('batch failed, stopping', file=sys.stderr); break
        today = time.strftime('%Y-%m-%d', time.gmtime())   # the day Wikidata was read (#1662)
        found = {k: dict(v, at=today) for k, v in by_id(parse(rows, unknown), sid_of).items()}; have.update(found); asked.update(batch)
        nones.update({k: {'none': True, 'at': today} for k in batch if k not in found and tab[k].get('sk') == 'taxon'})   # asked, and Wikidata has no status
        time.sleep(2)
    json.dump(dict(sorted(have.items())), open(OUT, 'w'), indent=1, ensure_ascii=False)
    json.dump(sorted(asked - set(have)), open(ASKED, 'w'))
    sys.path.insert(0, os.path.join(ROOT, 'jobs')); import recheck; c, m = recheck.fill_cons(ROOT, dry=False, cons=have)   # each species' status is part of its own row too (#1802 stage 3)
    import rows as rowlib; w = rowlib.Rows(ROOT)
    for k, n in nones.items():
        if k not in have: w.update(k, {'cons': n})
    print('rows updated: %d; %d asked with no status' % (c, len(nones)))
    print('asked %d names, %d have a status (%.0f%%)' % (len(asked), len(have), 100.0 * len(have) / max(1, len(asked))))
    print(dict(Counter(v['c'] for v in have.values())))
    print('unmapped status items (Wikidata id: count):', dict(unknown.most_common(15)))
