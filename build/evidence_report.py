#!/usr/bin/env python3
"""evidence_report.py: how well the feeding links of every place are backed, by evidence level (read only; #1326, owner decision pending on rules 2 and 4).

An evidence entry is [code, eater name, food name]: g = a GloBI record for exactly these species, gg = found at genus level, gf = family level, ga = added from a record, w = a Wikipedia sentence names the prey (#1342), a = no GloBI record
(general ecology); a link with no entry has none (jobs/research.py). This report only counts: it changes no rule and writes nothing.
Usage: python3 build/evidence_report.py [--weak gf,a] [--max 60] [--json]   (run from the repository root)
  --weak  the codes that count as weak (default gf,a: a family-level record, or no GloBI record; a link with no entry at all is always weak)   --max  the largest share of weak links a place may have, in percent (default 60)
Prints, for each class of place (main parks, main world places, pilot places): the places, their feeding links by level, the places that would pass a weak-share cap, how many links have names that do not match their two species, and the `ga` entries."""
import argparse, collections, glob, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, 'lib'), HERE]
import species, admission

CODES = ('g', 'gg', 'ga', 'w', 'cd', 'gf', 'a', 'none')


def classify(place):
    if place.get('stage') == 'pilot': return 'pilot'
    return 'main park' if place.get('level') in ('local', 'national') else 'main world'


def links_of(place):
    """(prey node, consumer node, evidence entry or None) for each feeding link of a joined place."""
    ev = place.get('ev') or {}
    for r in place.get('raw') or []:
        if len(r) >= 2 and r[0] not in admission.NOT_FEEDING and r[1] != 'decomp' and (len(r) == 2 or r[2] == 's'):
            yield r[0], r[1], ev.get('%s>%s' % (r[0], r[1]))


def level(entry): return (entry or ['none'])[0] if (entry or ['none'])[0] in CODES else 'none'


def names_mismatch(place, prey, eater, entry):
    """True when the entry names two species and they are not the two species of the link (an `a` entry names none)."""
    if not entry or len(entry) < 3 or entry[0] == 'w': return False   # a `w` entry names the article title and the matched name, not two GloBI species
    latin = {n['id']: n.get('latin') for n in place.get('nodes') or []}
    return (entry[1], entry[2]) != (latin.get(eater), latin.get(prey))


def report(root, weak=('gf', 'a'), cap=0.6, tab=None):
    tab = tab if tab is not None else species.table(root)
    out = collections.defaultdict(lambda: {'places': 0, 'links': 0, 'by': collections.Counter(), 'pass': 0, 'mismatch': 0, 'ga': [], 'skipped': 0})
    for f in sorted(glob.glob(os.path.join(root, 'data', 'places', '*.json'))):
        if os.path.basename(f) in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        p = json.load(open(f))
        try: full = species.join(p, tab)
        except SystemExit: out[classify(p)]['skipped'] += 1; continue
        c = out[classify(p)]; c['places'] += 1
        ls = list(links_of(full)); weak_n = 0
        for prey, eater, e in ls:
            lv = level(e); c['by'][lv] += 1; c['links'] += 1
            if lv in weak or lv == 'none': weak_n += 1
            if lv != 'none' and names_mismatch(full, prey, eater, e): c['mismatch'] += 1
            if lv == 'ga' and len(c['ga']) < 10: c['ga'].append((os.path.basename(f)[:-5], prey, eater, e))
        if not ls or weak_n / len(ls) <= cap: c['pass'] += 1
    return {k: out[k] for k in sorted(out)}


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--weak', default='gf,a'); ap.add_argument('--max', type=float, default=60); ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv); weak = tuple(x for x in a.weak.split(',') if x)
    r = report(ROOT, weak, a.max / 100)
    if a.json: print(json.dumps({k: {**v, 'by': dict(v['by'])} for k, v in r.items()}, ensure_ascii=False, indent=1)); return 0
    print('weak = %s, cap = %g%% of a place\'s feeding links' % (','.join(weak), a.max))
    for k, v in r.items():
        t = v['links'] or 1
        print('\n%s: %d places%s, %d feeding links' % (k, v['places'], ' (%d not read)' % v['skipped'] if v['skipped'] else '', v['links']))
        print('  by level: ' + ', '.join('%s %d (%.1f%%)' % (x, v['by'][x], 100 * v['by'][x] / t) for x in CODES))
        print('  places within the cap: %d of %d' % (v['pass'], v['places']))
        print('  links whose entry names two other species than the link: %d' % v['mismatch'])
    return 0


if __name__ == '__main__': sys.exit(main())
