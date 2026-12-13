#!/usr/bin/env python3
"""updatespecies.py: change fields of existing species, group or resource rows through the row writer (lib/rows.py, #1214). Every data rule is checked at that one door; a refused change writes nothing for that row and is recorded in data/ledger/rows.json.
Usage: updatespecies.py --changes '[{"sid": "canis-lupus", "set": {"name": "Gray wolf"}}, ...]'  (a line {"sid", "set": {"stage": "pilot"}, "remove_nodes": true} also takes the species out of every main place, #1443) | --file changes.json  [--dry] [--out result.json]   (run from the repository root)
Many rows in one run: the lines that pass are applied and the refused ones are reported with the reason (one bad line does not block the others). Only the fields in rows.EDITABLE can change (not `sid`, R12).
Exit 0 when at least one line was applied or nothing needed changing, or a dry run; exit 1 when every line was refused or the input is wrong."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import rows as R, creation_ledger


def parse(text):
    items = json.loads(text)
    if not isinstance(items, list) or not items: raise ValueError('give a non-empty JSON list of {"sid", "set"}')
    for i in items:
        if isinstance(i, dict) and i.get('sid') and i.get('retaxonomy') is True and 'set' not in i: continue   # {"sid", "retaxonomy": true}: look the row up in GBIF again
        if not isinstance(i, dict) or not i.get('sid') or not isinstance(i.get('set'), dict) or not i['set']: raise ValueError('each line needs "sid" and a non-empty "set" object (or "retaxonomy": true): %r' % (i,))
    return items


def leave_main_places(root, sid, dry):
    """Setting `stage: pilot` on a row (owner 12 Dec, #1443: a species without a picture goes to pilot, it is not deleted): a main place may not use it, so its nodes leave every main place through the
    place writer (lib/places.py), with their links and evidence. A place that then falls below a floor goes back to pilot itself (missing data is allowed in pilot). Returns ([{place, status, pilot}], error or None);
    a place whose tip is this species is not touched and the line is refused (a tip cannot be dropped)."""
    import places as P
    pl = P.Places(root); out = []
    for pid, e in sorted(pl.places.items()):
        if e.get('stage') == 'pilot': continue
        drop = {n['id'] for n in e.get('nodes') or [] if n.get('sp') == sid}
        if not drop: continue
        if (e.get('tip') or {}).get('id') in drop: return out, 'the tip of %s is this species: it cannot leave the place' % pid
        raw = [r for r in e.get('raw') or [] if r[0] not in drop and r[1] not in drop]
        was = {x for r in e.get('raw') or [] for x in r[:2]}   # a node that had no link before is not this job's to judge
        while True:   # a node whose only links were to the dropped ones is left with none (N3: every node is linked), so it goes too: a consumer whose only recorded food left, a resource that only fed the dropped plant
            linked = {x for r in raw for x in r[:2]}; lone = {n['id'] for n in e['nodes'] if n['id'] not in drop and n['id'] in was and n['id'] not in linked}
            if not lone: break
            drop |= lone; raw = [r for r in raw if r[0] not in drop and r[1] not in drop]
        if (e.get('tip') or {}).get('id') in drop: return out, 'the tip of %s would be left with no link: it cannot stay in the place' % pid
        ch = {'nodes': [n for n in e['nodes'] if n['id'] not in drop], 'raw': raw,
              'ev': {k: v for k, v in (e.get('ev') or {}).items() if k.split('>')[0] not in drop and k.split('>')[-1] not in drop}}
        r = pl.update(pid, ch, dry=dry); pilot = False
        if r['status'] == 'refused' and r.get('reason') in ('admission', 'place'):   # it would fall below a floor on main: it goes back to pilot
            r = pl.update(pid, dict(ch, stage='pilot'), dry=dry); pilot = True
        if r['status'] == 'refused': return out, 'place %s refused: %s' % (pid, '; '.join(r.get('errors') or [r.get('reason') or '']))
        out.append({'place': pid, 'status': r['status'], 'pilot': pilot})
    return out, None


def retaxonomy(root, sid, dry, src=None):
    """{"sid", "retaxonomy": true} (owner 13 Dec: rows that came in before the add process have no taxonomy entry, so the evidence and genus jobs skip them): the taxonomy step of the add process (jobs/addspecies.py, the same decision as jobs/taxonomy.py) run again on the stored row, written to data/species/taxonomy.json only when GBIF gives an accepted match. A doubtful or missing match writes nothing and says why."""
    import addspecies as A
    row = R.Rows(root).tab.get(sid)
    if row is None: return {'kind': 'species', 'op': 'retaxonomy', 'status': 'refused', 'id': sid, 'dry': dry, 'errors': ['no row %r' % sid]}
    if row.get('sk') != 'taxon': return {'kind': 'species', 'op': 'retaxonomy', 'status': 'refused', 'id': sid, 'dry': dry, 'errors': ['taxonomy is for taxon rows only']}
    have = json.load(open(os.path.join(root, 'data', 'species', 'taxonomy.json'), encoding='utf-8')) if os.path.exists(os.path.join(root, 'data', 'species', 'taxonomy.json')) else {}
    if sid in have: return {'kind': 'species', 'op': 'retaxonomy', 'status': 'unchanged', 'id': sid, 'dry': dry}
    tax, why = (src or A.Sources()).taxonomy({'latin': row.get('latin') or '', 'tl': row.get('tl') or 0})
    if not tax: return {'kind': 'species', 'op': 'retaxonomy', 'status': 'refused', 'id': sid, 'dry': dry, 'errors': ['no accepted GBIF match: %s' % why]}
    if not dry: A._merge(os.path.join(root, 'data', 'species', 'taxonomy.json'), sid, tax, indent=0)
    return {'kind': 'species', 'op': 'retaxonomy', 'status': 'updated', 'id': sid, 'dry': dry, 'match': '%s %s' % (tax.get('match'), tax.get('gname', '')), 'rank': tax.get('rank'), 'key': tax.get('key')}


def run(root, items, dry=False, src=None):
    w = R.Rows(root, creation_ledger.Ledger('rows', root)); out = []
    for i in items:
        moved = []
        if i.get('retaxonomy') is True and 'set' not in i: out.append(retaxonomy(root, i['sid'], dry, src)); continue
        if i['set'].get('stage') == 'pilot' and i.get('remove_nodes'):
            moved, err = leave_main_places(root, i['sid'], dry)
            if err: out.append({'kind': 'species', 'op': 'update', 'status': 'refused', 'id': i['sid'], 'dry': dry, 'errors': [err], 'places': moved}); continue
            if not dry: w = R.Rows(root, creation_ledger.Ledger('rows', root))   # the place writer rewrote the places: read the rows again
        r = w.update(i['sid'], i['set'], dry=dry)
        if moved: r = dict(r, places=moved)
        out.append(r)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--changes'); ap.add_argument('--file'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    try: items = parse(open(a.file).read() if a.file else a.changes or '')
    except ValueError as ex: print('input error: %s' % ex); return 1
    res = run('.', items, a.dry)
    for r in res: print(json.dumps(r, ensure_ascii=False))
    n = {}; [n.__setitem__(r['status'], n.get(r['status'], 0) + 1) for r in res]
    print('summary: %s' % ', '.join('%d %s' % (v, k) for k, v in sorted(n.items())))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if n.get('refused', 0) == len(res) else 0


if __name__ == '__main__': sys.exit(main())
