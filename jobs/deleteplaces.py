#!/usr/bin/env python3
"""deleteplaces.py: remove places through the place writer (lib/places.py, #1214). A place a journey ends in is kept: change the journey first. A delete needs a reason; the place file, its picture, outline and list entries go together.
Usage: deleteplaces.py --rows '[{"id": "x", "reason": "why"}, ...]' | --file places.json  [--dry] [--out result.json]   (run from the repository root)
ALL OR NOTHING: every line is first checked as a dry run against the current places; if any line is refused or kept nothing is removed and the exit is 1. The lines then run in order.
Exit 0 when every line is removed or merged, or a dry run found no problem; exit 1 otherwise."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import places as PL

OK = ('removed',)


def parse(text):
    items = json.loads(text)
    if not isinstance(items, list) or not items: raise ValueError('give a non-empty JSON list of {"id", "reason"}')
    for i in items:
        if not isinstance(i, dict) or not i.get('id'): raise ValueError('each line needs "id": %r' % (i,))
    return items


def call(w, i, dry): return w.delete(i['id'], i.get('reason', ''), dry=dry)


def run(root, items, dry=False):
    w = PL.Places(root)
    pre = [call(w, i, True) for i in items]
    if any(r['status'] in ('refused', 'kept') for r in pre) or dry: return pre
    return [call(w, i, False) for i in items]


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--rows'); ap.add_argument('--file'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    try: items = parse(open(a.file).read() if a.file else a.rows or '')
    except ValueError as ex: print('input error: %s' % ex); return 1
    res = run('.', items, a.dry)
    for r in res: print(json.dumps(r, ensure_ascii=False))
    bad = [r for r in res if r['status'] in ('refused', 'kept')]
    print('summary: %d line(s), %d problem(s)%s' % (len(res), len(bad), '; nothing was removed' if bad and not a.dry else ''))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
