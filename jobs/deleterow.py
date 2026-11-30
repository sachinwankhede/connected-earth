#!/usr/bin/env python3
"""deleterow.py: remove one row through the row writer (lib/rows.py, #1214). No place is left pointing at a row that is gone: a row still used needs --replace-with (a merge) or --remove-nodes; the reason is recorded in data/audit/strictrows.json (D4).
Usage: deleterow.py --sid ID --reason TEXT [--replace-with ID | --remove-nodes] [--dry] [--out result.json]   (run from the repository root)
Exit 0 when removed, merged or a dry run; exit 1 when refused or kept."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import rows as R, creation_ledger


def run(root, sid, reason, replace_with=None, remove_nodes=False, dry=False):
    return R.Rows(root, creation_ledger.Ledger('rows', root)).delete(sid, reason, replace_with=replace_with, remove_nodes=remove_nodes, dry=dry)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--sid', required=True); ap.add_argument('--reason', default='')
    ap.add_argument('--replace-with', dest='rw'); ap.add_argument('--remove-nodes', action='store_true'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    if a.rw and a.remove_nodes: print('give --replace-with or --remove-nodes, not both'); return 1
    res = run('.', a.sid, a.reason, a.rw or None, a.remove_nodes, a.dry)
    print(json.dumps(res, ensure_ascii=False))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if res['status'] in ('refused', 'kept') else 0


if __name__ == '__main__': sys.exit(main())
