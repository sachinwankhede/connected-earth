#!/usr/bin/env python3
"""deletejourney.py: remove journeys through the journey writer (lib/journeys.py, #1080). A journey is removed together with its cover picture, its picture-list rows and its ledger row, so no file is left pointing at a journey that is gone.
Usage: deletejourney.py --journeys '[{"id": "x", "reason": "why"}]' | --file journeys.json  [--dry] [--out result.json]   (run from the repository root)
ALL OR NOTHING: every line is first checked as a dry run; if any line is refused nothing is removed and the exit is 1.
Exit 0 when every line is removed, or a dry run found no problem; exit 1 otherwise."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('jobs', 'build', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import journeys as J, creation_ledger   # lib/journeys.py (lib is first on the path; jobs/journeys.py is another module)
from journey_photos import JourneyPhotos, SMALL_DIR


def parse(text):
    items = json.loads(text)
    if not isinstance(items, list) or not items: raise ValueError('give a non-empty JSON list of {"id", "reason"}')
    for i in items:
        if not isinstance(i, dict) or not i.get('id'): raise ValueError('each line needs "id": %r' % (i,))
    return items


def drop_pictures(root, jid):
    """The journey's cover and every list row for it (small and large copy, missing and tried rows)."""
    w = JourneyPhotos(root)
    row = w.pics.pop(jid, None)
    if row: w._delete.append(w._path(SMALL_DIR, row.get('f') or jid + '.webp'))
    w._drop_large(jid); w.miss_.pop(jid, None); w.tried.pop(jid, None); w.commit()


def run(root, items, dry=False):
    w = J.Journeys(root)
    pre = [w.delete(i['id'], i.get('reason', ''), dry=True) for i in items]
    if any(r['status'] in ('refused', 'kept') for r in pre) or dry: return pre
    led = creation_ledger.Ledger('journey', root); out = []
    for i in items:
        r = w.delete(i['id'], i.get('reason', ''), ledger=led)
        if r['status'] == 'removed': drop_pictures(root, i['id'])
        out.append(r)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--journeys'); ap.add_argument('--file'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    try: items = parse(open(a.file).read() if a.file else a.journeys or '')
    except ValueError as ex: print('input error: %s' % ex); return 1
    res = run('.', items, a.dry)
    for r in res: print(json.dumps(r, ensure_ascii=False))
    bad = [r for r in res if r['status'] in ('refused', 'kept')]
    print('summary: %d line(s), %d problem(s)%s' % (len(res), len(bad), '; nothing was removed' if bad and not a.dry else ''))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
