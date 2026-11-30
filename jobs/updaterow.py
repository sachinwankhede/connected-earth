#!/usr/bin/env python3
"""updaterow.py: change fields of one existing row through the row writer (lib/rows.py, #1214). Every data rule is checked at that one door; a refused change writes nothing and is recorded in data/ledger/rows.json.
Usage: updaterow.py --sid ID --set '{"name": "Gray wolf"}' [--dry] [--out result.json]   (run from the repository root)
Only the fields in rows.EDITABLE can change (not `sid`, R12). Exit 0 when updated, unchanged or a dry run; exit 1 when refused."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import rows as R, creation_ledger


def run(root, sid, changes, dry=False):
    return R.Rows(root, creation_ledger.Ledger('rows', root)).update(sid, changes, dry=dry)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--sid', required=True); ap.add_argument('--set', required=True, dest='changes')
    ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    try: changes = json.loads(a.changes)
    except ValueError as ex: print('--set is not JSON: %s' % ex); return 1
    if not isinstance(changes, dict) or not changes: print('--set must be a non-empty JSON object'); return 1
    res = run('.', a.sid, changes, a.dry)
    print(json.dumps(res, ensure_ascii=False))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if res['status'] == 'refused' else 0


if __name__ == '__main__': sys.exit(main())
