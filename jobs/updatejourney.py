#!/usr/bin/env python3
"""updatejourney.py: change fields of existing journeys through the journey writer (lib/journeys.py, #1080). Every rule is checked at that one door; a refused change writes nothing.
Usage: updatejourney.py --changes '[{"id": "osprey", "set": {"when": "..."}}]' | --file changes.json  [--dry] [--out result.json]   (run from the repository root)
Only the fields in journeys.EDITABLE can change (not `id`, not `pos`); `stops` and `legs` change together. The lines that pass are applied and the refused ones reported with the reason.
Exit 0 when at least one line was applied or nothing needed changing, or a dry run; exit 1 when every line was refused or the input is wrong."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('jobs', 'build', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import journeys as J


def parse(text):
    items = json.loads(text)
    if not isinstance(items, list) or not items: raise ValueError('give a non-empty JSON list of {"id", "set"}')
    for i in items:
        if not isinstance(i, dict) or not i.get('id') or not isinstance(i.get('set'), dict) or not i['set']: raise ValueError('each line needs "id" and a non-empty "set" object: %r' % (i,))
    return items


def run(root, items, dry=False):
    w = J.Journeys(root)
    return [w.update(i['id'], i['set'], dry=dry) for i in items]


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
