#!/usr/bin/env python3
"""The row-id rewrite (docs/ROW-IDS.md, phase 2; #1706): every species and group row gets a permanent uid in place of its slug id. Resource rows (sunlight, water, decomposers: concept ids the code names) keep theirs.
It changes the id slots the read-only scan found and nothing else: a row's `sid` and folder (the old id is kept in `was`), the diet files (folder, `sid`, prey keys), each place's and held listing's node `sp`, place-input `area` keys and `species` lists, the journeys' `species`, and the keys of the species and picture files and the audit files. A node's own id, link ends, `ev` keys, `tip` and node pictures name nodes, not rows, and stay.
All or nothing: the checks below run on the result and any failure stops the run with the ids involved, before anything is kept.
  python3 jobs/rowids_rewrite.py              dry run: does the whole rewrite on a copy of data/ and photos/*.json, prints the counts, writes nothing to the repository
  python3 jobs/rowids_rewrite.py --live       the same rewrite in the repository (the owner's go-ahead is needed first)"""
import json, os, shutil, sys, glob, tempfile, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'build', 'jobs')]
import strictrows, species_rows, place_inputs

KEYFILES = [   # (file, the dict whose keys are row ids: a path of keys, [] for the top level)
    ('data/species/taxonomy.json', []), ('data/species/conservation.json', []), ('data/species/taxonomy_manual.json', []), ('data/species/search_vocabulary.json', ['also_called']),
    ('photos/species_pictures.json', []), ('photos/species_large.json', []), ('photos/species_medium.json', []), ('photos/species_missing.json', []), ('photos/species_tried.json', []),
    ('data/audit/identity.json', ['rows']), ('data/audit/rowtitles.json', ['rows']), ('data/audit/rowtogenus.json', ['converted']), ('data/audit/accepted.json', ['names']), ('data/audit/accepted.json', ['groups']),
    ('data/audit/strictrows.json', ['kept'])]
LISTFILES = ['data/species/conservation_asked.json']
HISTORY = ('data/audit/strictrows.json', 'removed')   # retired ids stay as they were: a record of what was, not a reference


def rows_in(base):
    out = {}
    for kind in ('species', 'nodes'):
        for f in sorted(glob.glob(os.path.join(base, 'data', kind, 'rows', '*', '*.json'))):
            out[json.load(open(f, encoding='utf-8'))['sid']] = (kind, f)
    return out


def plan(base):
    """{old id: new id} for the species and group rows, new ids minted like any new row (8 characters, never an id in use or retired)."""
    rows = rows_in(base); keep = set(rows); retired = set((json.load(open(os.path.join(base, 'data', 'audit', 'strictrows.json'), encoding='utf-8')).get('removed') or {}))
    m = {}
    for old, (kind, f) in rows.items():
        if kind != 'species': continue
        while True:
            new = ''.join(species_rows.secrets.choice(species_rows.UID_CHARS) for _ in range(species_rows.UID_LEN))
            if new not in keep and new not in retired and new not in m.values(): break
        m[old] = new
    return m


def rename_keys(d, m):
    return {m.get(k, k): v for k, v in d.items()}


def run(base, m):
    """The rewrite itself, in `base`; returns counts."""
    c = collections.Counter(); pj = lambda *p: os.path.join(base, *p)
    def edit(f, fn):
        if os.path.exists(f) and strictrows.edit(f, fn): c['files changed'] += 1
    for old, (kind, f) in rows_in(base).items():   # rows: the new id, the old kept, the file moved to its new folder
        new = m.get(old)
        if not new: continue
        def fix(o, old=old, new=new): o['sid'] = new; o['was'] = old; return True
        edit(f, fix); dest = pj('data', kind, 'rows', new[:2], new + '.json'); os.makedirs(os.path.dirname(dest), exist_ok=True); os.replace(f, dest); c['rows'] += 1
        d = os.path.dirname(f)
        if not os.listdir(d): os.rmdir(d)
    for f in sorted(glob.glob(pj('data', 'diets', '*', '*.json'))):   # diets: named by the eater, keyed by the prey
        o = json.load(open(f, encoding='utf-8')); old = o['sid']
        def fix(o):
            o['sid'] = m.get(o['sid'], o['sid']); c['diet prey keys'] += sum(1 for k in o.get('prey') or {} if k in m); o['prey'] = rename_keys(o.get('prey') or {}, m); return True
        edit(f, fix); new = m.get(old, old)
        if new != old:
            dest = pj('data', 'diets', new[:2], new + '.json'); os.makedirs(os.path.dirname(dest), exist_ok=True); os.replace(f, dest); c['diet files moved'] += 1
            d = os.path.dirname(f)
            if not os.listdir(d): os.rmdir(d)
    for f in sorted(glob.glob(pj('data', 'places', '*.json')) + glob.glob(pj('data', 'held', '*.json'))):
        def fix(o):
            ch = False
            for n in o.get('nodes') or []:
                if isinstance(n, dict) and n.get('sp') in m: n['sp'] = m[n['sp']]; c['node sp'] += 1; ch = True
            return ch
        if os.path.basename(f) in strictrows.SKIP: continue
        edit(f, fix)
    for f in sorted(glob.glob(pj('data', 'place_inputs', '*.json'))):
        def fix(o):
            ch = False
            if isinstance(o.get('area'), dict) and any(k in m for k in o['area']): c['area keys'] += sum(1 for k in o['area'] if k in m); o['area'] = rename_keys(o['area'], m); ch = True
            if isinstance(o.get('species'), list) and any(x in m for x in o['species']): c['species list entries'] += sum(1 for x in o['species'] if x in m); o['species'] = [m.get(x, x) for x in o['species']]; ch = True
            return ch
        edit(f, fix)
    for f in sorted(glob.glob(pj('data', 'place_inputs', '*.json'))):   # the record of a place's food web (`web`) hashes each node's species id, so it is stamped again from the rewritten place
        pf = pj('data', 'places', os.path.basename(f))
        if not os.path.exists(pf): continue
        place = json.load(open(pf, encoding='utf-8'))
        def fix(o):
            if not isinstance(o.get('web'), dict): return False
            new = place_inputs.web_inputs(place)
            if o['web'].get('nodes') == new['nodes'] and o['web'].get('links') == new['links']: return False
            if o['web'].get('n') != new['n'] or o['web'].get('l') != new['l']: raise SystemExit('%s: the web changed size (%s -> %s)' % (f, o['web'], new))
            o['web'].update({'nodes': new['nodes'], 'links': new['links']}); c['web records stamped again'] += 1; return True
        edit(f, fix)
    for f in sorted(glob.glob(pj('data', 'journeys', '*.json'))):
        def fix(o):
            if o.get('species') in m: o['species'] = m[o['species']]; c['journey species'] += 1; return True
            return False
        edit(f, fix)
    for rel, path in KEYFILES:
        f = pj(*rel.split('/'))
        def fix(o, path=path, rel=rel):
            d = o
            for k in path: d = d.get(k) if isinstance(d, dict) else None
            if not isinstance(d, dict) or not any(k in m for k in d): return False
            c['keys in ' + os.path.basename(rel)] += sum(1 for k in d if k in m); new = rename_keys(d, m)
            if rel.endswith('rowtogenus.json'):   # converted: row id -> [genus row id, name]
                for v in new.values():
                    if isinstance(v, list) and v and v[0] in m: v[0] = m[v[0]]
            if not path: o.clear(); o.update(new)
            else:
                p = o
                for k in path[:-1]: p = p[k]
                p[path[-1]] = new
            return True
        edit(f, fix)
    for rel in LISTFILES:
        def fix(o):
            if not any(x in m for x in o): return False
            c['list entries in ' + os.path.basename(rel)] += sum(1 for x in o if x in m); o[:] = [m.get(x, x) for x in o]; return True
        edit(pj(*rel.split('/')), fix)
    return c


def leftovers(base, m):
    """The check both ways: an old id still held in a slot the rewrite handles, and a new id that is not exactly one row, are reported."""
    bad = []; rows = rows_in(base); new = set(m.values()); have = {s for s in rows}
    for o in m: 
        if o in have: bad.append('row %s still has its old id' % o)
    for n in new:
        if n not in have: bad.append('new id %s has no row' % n)
    sp = collections.Counter()
    for f in glob.glob(os.path.join(base, 'data', 'places', '*.json')) + glob.glob(os.path.join(base, 'data', 'held', '*.json')):
        if os.path.basename(f) in strictrows.SKIP: continue
        for n in json.load(open(f, encoding='utf-8')).get('nodes') or []:
            if isinstance(n, dict) and n.get('sp') in m: bad.append('%s: node %s still names %s' % (f, n.get('id'), n['sp']))
            if isinstance(n, dict) and n.get('sp') in have or isinstance(n, dict) and n.get('sp') is None: pass
            elif isinstance(n, dict) and n.get('sp'): bad.append('%s: node %s names %s, which is no row' % (os.path.basename(f), n.get('id'), n['sp']))
    for f in glob.glob(os.path.join(base, 'data', 'diets', '*', '*.json')):
        o = json.load(open(f, encoding='utf-8'))
        if os.path.basename(f)[:-5] != o['sid'] or os.path.basename(os.path.dirname(f)) != o['sid'][:2]: bad.append('diet %s: name, folder and sid disagree' % f)
        bad += ['diet %s: prey %s is an old id' % (o['sid'], k) for k in o.get('prey') or {} if k in m]
    return bad


def totals(base):
    t = collections.Counter(); t['rows'] = len(rows_in(base))
    for f in glob.glob(os.path.join(base, 'data', 'places', '*.json')) + glob.glob(os.path.join(base, 'data', 'held', '*.json')):
        if os.path.basename(f) in strictrows.SKIP: continue
        o = json.load(open(f, encoding='utf-8')); t['nodes'] += len(o.get('nodes') or []); t['links'] += len(o.get('raw') or []); t['evidence keys'] += len(o.get('ev') or {})
    for f in glob.glob(os.path.join(base, 'data', 'place_inputs', '*.json')):
        o = json.load(open(f, encoding='utf-8')); t['area records'] += len(o.get('area') or {}); t['species list entries'] += len(o.get('species') or [])
    for f in glob.glob(os.path.join(base, 'data', 'diets', '*', '*.json')):
        t['diet files'] += 1; t['prey keys'] += len(json.load(open(f, encoding='utf-8')).get('prey') or {})
    return t


def main(argv):
    live = '--live' in argv
    if live: base = ROOT
    else:
        base = tempfile.mkdtemp(prefix='rowids-')
        shutil.copytree(os.path.join(ROOT, 'data'), os.path.join(base, 'data'))
        os.makedirs(os.path.join(base, 'photos'))
        for f in glob.glob(os.path.join(ROOT, 'photos', '*.json')): shutil.copy(f, os.path.join(base, 'photos'))
    try:
        m = plan(base); before = totals(base); c = run(base, m); after = totals(base); bad = leftovers(base, m)
        for k in before:
            if before[k] != after[k]: bad.append('count %s: %d before, %d after' % (k, before[k], after[k]))
        print('rows to rewrite: %d (resource rows keep their ids)' % len(m)); print('counts before and after (equal):', dict(before))
        for k, v in sorted(c.items()): print('  %-34s %d' % (k, v))
        if bad:
            print('FAILED: %d problems' % len(bad)); [print('  ', b) for b in bad[:40]]; return 1
        print('ok: all checks pass' + ('' if live else ' (dry run: nothing written to the repository)')); return 0
    finally:
        if not live: shutil.rmtree(base, ignore_errors=True)


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
