#!/usr/bin/env python3
"""jobs/textfrom.py: record where the blurb, tip and notes of every place came from (#1941, #1662).
For each auto-built place with that text and no `textFrom`: rule `autogen-v1` (with today as the day the rule was checked) when the text is exactly what jobs/autogen.py writes (lib/placetext.matches_template), else `written` (a person or another job changed it; no day is known).
Writes `updateplaces` lines ([{"id", "set": {"textFrom": {...}}}]); writes no data itself and reads no network. Usage: textfrom.py --out lines.json [--max 2000]"""
import argparse, datetime, glob, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import placetext

def lines(root, today, limit=2000):
    out = []
    for f in sorted(glob.glob(os.path.join(root, 'data', 'places', '*.json'))):
        if os.path.basename(f) in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        p = json.load(open(f, encoding='utf-8'))
        if p.get('textFrom') or not any(p.get(k) for k in placetext.TEXT_FIELDS): continue   # a hand-written place too (#2117): `written`, with the day it was recorded, so the record is complete when the place is promoted (#2122)
        out.append({'id': p['id'], 'set': {'textFrom': {'rule': 'autogen-v1', 'at': today} if p.get('auto') and placetext.matches_template(p) else {'rule': 'written', 'at': today}}})
        if len(out) >= limit: break
    return out

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--out', required=True); a.add_argument('--max', type=int, default=2000); a = a.parse_args()
    ls = lines(ROOT, datetime.date.today().isoformat(), a.max); json.dump(ls, open(a.out, 'w'))
    print('%d auto-built places get a textFrom (%d autogen-v1, %d written)' % (len(ls), sum(1 for x in ls if x['set']['textFrom']['rule'] == 'autogen-v1'), sum(1 for x in ls if x['set']['textFrom']['rule'] == 'written')))
