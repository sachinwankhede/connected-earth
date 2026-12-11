#!/usr/bin/env python3
"""carnidiet_look.py: a read-only look at CarniDIET 1.0 (Dryad, CC0 by Dryad's terms; #1439). Writes nothing to the repository.
Downloads the CSV through lib/fetch.py (zenodo.org) and prints: the columns, the number of records, how many name a prey species, how many consumer and prey species match species rows of ours, and the first records.
Usage: carnidiet_look.py [--file local.csv]   (run from the repository root)"""
import argparse, csv, io, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
URL = 'https://zenodo.org/records/6363484/files/CarniDIET_1.0.csv?download=1'   # CarniDIET_1.0.csv, CC0 (Zenodo copy of the Dryad dataset; Dryad refuses anonymous downloads: 403 and 401, 10 Dec)


def latin_set(root):
    import species
    return {(r.get('latin') or '').strip().lower() for r in species.table(root).values() if r.get('latin')}


def sid_map(root):
    import species
    return {(r.get('latin') or '').strip().lower(): r['sid'] for r in species.table(root).values() if r.get('latin')}


def have_pairs(root):
    import diets
    return set(diets.table(root))   # {(prey sid, consumer sid)}


def summarise(text, ours, sid_of=None, have=None):
    """The numbers the owner needs to decide whether a writer is worth building. A column counts as naming a prey species when its name has 'prey' and 'species' (or 'taxon') in it."""
    rows = list(csv.DictReader(io.StringIO(text)))
    cols = list(rows[0].keys()) if rows else []
    low = {c: c.lower() for c in cols}
    prey_cols = [c for c in cols if low[c] == 'scientificnameprey'] or [c for c in cols if 'prey' in low[c] and ('scientific' in low[c] or 'latin' in low[c])]
    cons_cols = [c for c in cols if low[c] == 'scientificnamecarni'] or [c for c in cols if ('predator' in low[c] or 'consumer' in low[c] or 'carni' in low[c]) and ('scientific' in low[c] or 'latin' in low[c])]
    norm = lambda v: (v or '').strip().lower().replace('_', ' ')
    named = [r for r in rows if any(norm(r.get(c)) not in ('', 'na') and ' ' in norm(r.get(c)) for c in prey_cols)]   # a binomial, not a genus or an NA
    consumers = {norm(r.get(c)) for r in rows for c in cons_cols if norm(r.get(c))}
    preys = {norm(r.get(c)) for r in named for c in prey_cols if norm(r.get(c))}
    pairs = set()
    if sid_of:
        for r in named:
            for c in cons_cols:
                for q in prey_cols:
                    a, b = sid_of.get(norm(r.get(c))), sid_of.get(norm(r.get(q)))
                    if a and b and a != b: pairs.add((b, a))
    extra = {'pairs_both_ours': len(pairs), 'pairs_new': len(pairs - (have or set()))} if sid_of else {}
    return {**extra, 'records': len(rows), 'columns': cols, 'prey_columns': prey_cols, 'consumer_columns': cons_cols, 'records_naming_prey': len(named),
            'consumers': len(consumers), 'consumers_in_ours': len(consumers & ours), 'prey_species': len(preys), 'prey_in_ours': len(preys & ours),
            'sample': rows[:3]}


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--file'); a = ap.parse_args(argv)
    if a.file: text = open(a.file, encoding='utf-8', errors='replace').read()
    else:
        import fetch
        text = fetch.fetch_bytes(URL, timeout=180).decode('utf-8', errors='replace')
    sm = sid_map(ROOT); s = summarise(text, set(sm), sm, have_pairs(ROOT))
    for k in ('records', 'records_naming_prey', 'consumers', 'consumers_in_ours', 'prey_species', 'prey_in_ours', 'pairs_both_ours', 'pairs_new'): print('%-22s %s' % (k, s[k]))
    print('columns:', ', '.join(s['columns'])); print('prey columns:', s['prey_columns']); print('consumer columns:', s['consumer_columns'])
    for r in s['sample']: print('sample:', dict(list(r.items())[:12]))
    return 0


if __name__ == '__main__': sys.exit(main())
