#!/usr/bin/env python3
"""updateplaces.py: change fields of existing places through the place writer (lib/places.py, #1214). The place as it would be afterwards is checked at that one door; a refused change writes nothing for that row and is recorded in data/ledger/rows.json.
Usage: updateplaces.py --changes '[{"id": "akdenali", "set": {"blurb": "..."}}, ...]' | --file changes.json  [--dry] [--out result.json]   (run from the repository root)
Many places in one run: the lines that pass are applied and the refused ones are reported with the reason (one bad line does not block the others). Only the fields in places.EDITABLE can change (never the id).
Exit 0 when at least one line was applied or nothing needed changing, or a dry run; exit 1 when every line was refused or the input is wrong."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import places as PL


def parse(text):
    items = json.loads(text)
    if not isinstance(items, list) or not items: raise ValueError('give a non-empty JSON list of {"id", "set"}')
    for i in items:
        if isinstance(i, dict) and i.get('id') and i.get('hold') == 'unsupported' and 'set' not in i: continue   # {"id", "hold": "unsupported"}: species with no evidence go to data/held/ (#1601)
        if isinstance(i, dict) and i.get('id') and isinstance(i.get('keep'), dict) and 'set' not in i: continue   # {"id", "keep": {"nodes", "raw"}}: one-off, records what left a place before removals were recorded (#1544)
        if isinstance(i, dict) and i.get('id') and isinstance(i.get('drop_species'), list) and i['drop_species'] and 'set' not in i: continue   # {"id", "drop_species": [row ids]}: those rows leave this one place
        if not isinstance(i, dict) or not i.get('id') or not isinstance(i.get('set'), dict) or not i['set']: raise ValueError('each line needs "id" and a non-empty "set" object (or "drop_species": [row ids]): %r' % (i,))
    return items


def run(root, items, dry=False):
    w = PL.Places(root)
    before = _used(root) if not dry else set()
    out = [_keep(w, i['id'], i['keep'], dry) if 'keep' in i else w.hold_unsupported(i['id'], dry=dry) if i.get('hold') else w.drop_species(i['id'], i['drop_species'], dry=dry) if 'set' not in i else w.update(i['id'], i['set'], dry=dry, area=i.get('area')) for i in items]
    if not dry and any(r.get('held') or r.get('status') == 'updated' for r in out): _unused_to_pilot(root, before)
    return out


def _keep(w, pid, rec, dry):
    """One-off (#1544): write removed resource nodes and their links to data/held/. Only resource rows the place does not have."""
    p = w.places.get(pid); nodes = rec.get('nodes') or []
    bad = [n.get('sp') for n in nodes if (w.tab.get(n.get('sp')) or {}).get('sk') != 'resource' or any(x.get('sp') == n.get('sp') for x in (p or {}).get('nodes') or [])]
    if p is None or not nodes or bad: return {'kind': 'place', 'op': 'keep', 'status': 'refused', 'id': pid, 'dry': dry, 'errors': ['not a place, or not a removed resource row: %s' % bad]}
    if not dry: w.keep(pid, nodes, rec.get('raw') or [], {})
    return {'kind': 'place', 'op': 'keep', 'status': 'updated', 'id': pid, 'dry': dry, 'kept': len(nodes)}


def _used(root):
    return {n.get('sp') for p in PL.Places(root).places.values() for n in p.get('nodes') or []}


def _unused_to_pilot(root, before):
    """A row that a place used before this run and no place uses after it (a hold, a drop of a genus row) moves to pilot (R10, owner 12 Dec, #1443); it comes back to main with the place that takes it again. A row that was already unused (a new row waiting for its place) is left alone."""
    import rows, species
    gone = before - _used(root)
    w = rows.Rows(root)
    for sid, r in sorted(species.table(root).items()):
        if r.get('sid') and sid in gone and r.get('stage') != 'pilot': w.update(sid, {'stage': 'pilot'})


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--changes'); ap.add_argument('--file'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    try: items = parse(open(a.file).read() if a.file else a.changes or '')
    except ValueError as ex: print('input error: %s' % ex); return 1
    res = run('.', items, a.dry)
    if any(r['status'] == 'updated' for r in res):   # a change that leaves a node picture for a concept no place shows takes it away, as a delete does (#1383, #1600)
        import deleteplaces; gone = deleteplaces.drop_orphan_node_pictures('.', a.dry)
        if gone: print(json.dumps({'kind': 'cleanup', 'node_pictures': gone, 'dry': a.dry}))
        if not a.dry:   # a hold takes nodes away: the job that changes a web writes its record, or the validator fails the pull request (#1617)
            import place_inputs; place_inputs.stamp('.')
    if not a.dry:   # an outline follows a point that moved and still lies inside it (#1862); one that no longer fits stays on the validator's list
        import outline_records; rec = outline_records.OutlineRecords('.'); fol = rec.follow_points()
        if fol: rec.commit(); print(json.dumps({'kind': 'outlines', 'followed_point': fol}))
    for r in res: print(json.dumps(r, ensure_ascii=False))
    n = {}; [n.__setitem__(r['status'], n.get(r['status'], 0) + 1) for r in res]
    print('summary: %s' % ', '.join('%d %s' % (v, k) for k, v in sorted(n.items())))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if n.get('refused', 0) == len(res) else 0


if __name__ == '__main__': sys.exit(main())
