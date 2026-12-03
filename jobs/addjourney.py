#!/usr/bin/env python3
"""addjourney.py: add journeys through the journey writer (lib/journeys.py, #1080, docs/ADD-JOURNEY.md). Every rule is checked at that one door; a refused draft writes nothing and is recorded in data/ledger/journey.json.
Usage: addjourney.py --drafts '[{"id": "x", "type": "species", "species": "sid", "title": "...", "stops": [{"eco": "a", "node": "n"}, ...], "legs": [{"a": 0, "b": 1, "dir": "both", "when": "..."}], "text": "...", "sources": [{"t": "...", "u": "an https address"}], ...}]' | --file drafts.json  [--dry] [--out result.json]   (run from the repository root)
`pos` is assigned by the writer and never typed. A draft that overlaps a journey of the same species is added and reported (`overlaps <id>`) for a person to decide. The lines that pass are written and the refused ones reported with the reason (one bad line does not block the others).
Exit 0 when at least one draft was added or already existed, or a dry run; exit 1 when every draft was refused or the input is wrong."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('jobs', 'build', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import journeys as J, creation_ledger   # lib/journeys.py (lib is first on the path; jobs/journeys.py is another module)


def parse(text):
    items = json.loads(text)
    if not isinstance(items, list) or not items: raise ValueError('give a non-empty JSON list of journey drafts')
    for i in items:
        if not isinstance(i, dict) or not i.get('id'): raise ValueError('each draft needs an "id": %r' % (i,))
    return items


def run(root, items, dry=False, now=None):
    w = J.Journeys(root); led = creation_ledger.Ledger('journey', root)
    return [w.add(i, ledger=led, now=now, dry=dry) for i in items]


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--drafts'); ap.add_argument('--file'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    try: items = parse(open(a.file).read() if a.file else a.drafts or '')
    except ValueError as ex: print('input error: %s' % ex); return 1
    res = run('.', items, a.dry)
    for r in res: print(json.dumps(r, ensure_ascii=False))
    n = {}; [n.__setitem__(r['status'], n.get(r['status'], 0) + 1) for r in res]
    print('summary: %s' % ', '.join('%d %s' % (v, k) for k, v in sorted(n.items())))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if n.get('refused', 0) == len(res) else 0


if __name__ == '__main__': sys.exit(main())
