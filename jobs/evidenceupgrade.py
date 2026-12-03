#!/usr/bin/env python3
"""evidenceupgrade.py: re-ask GloBI about the stored `a` evidence entries and upgrade the ones it has a record for (#1326, stage 1; a one-off job, removed in the pull request that finishes it).

An `a` entry means no GloBI record was found when the link was made. This job asks GloBI again for "eater eats food": a record at species level makes the entry `g`, a record at genus level makes it `gg`
([code, eater name, food name], src `globi-recheck`, at today). An entry GloBI has nothing for stays `a` and gets `src: globi-asked` and today's date, so a later run skips it and the table shows it was asked.
Entries are changed only through build/diets.set_entries. Usage: evidenceupgrade.py [--limit 1000] [--delay 1.0] [--dry] [--out result.json]   (from the repository root; run again until `left` is 0)
Stops early after 8 failed requests in a row; what was done so far is kept."""
import argparse, datetime, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, 'lib'), os.path.join(ROOT, 'build'), HERE]
import species, diets, evidencesample as E


def todo(root):
    """[(eater sid, prey sid)] of `a` entries nobody has re-asked yet, in a fixed order."""
    return sorted((eater, prey) for (prey, eater), e in diets.table(root).items() if (e.get('ev') or ['?'])[0] == 'a' and not str(e.get('src', '')).startswith('globi-'))


def entry_for(kind, old, le, lp, today):
    """The new table entry: an upgrade for 'species'/'genus', a marker (still `a`) for 'none'; None when the answer says nothing (unnamed)."""
    e = dict(old)
    if kind == 'species': e |= {'ev': ['g', E.species_name(le), E.species_name(lp)], 'src': 'globi-recheck', 'at': today}
    elif kind == 'genus': e |= {'ev': ['gg', E.genus(le), E.genus(lp)], 'src': 'globi-recheck', 'at': today}
    elif kind == 'none': e |= {'src': 'globi-asked', 'at': today}
    else: return None
    return e


def run(root, limit=1000, query=None, dry=False, today=None):
    today = today or datetime.date.today().isoformat(); tab = species.table(root); t = diets.table(root)
    rows = todo(root); total = len(rows); fails = [0]; res = {'species': 0, 'genus': 0, 'none': 0, 'unnamed': 0, 'error': 0}; changes = {}; stopped = ''

    def q(a, b):
        try: r = (query or E.globi_query)(a, b); fails[0] = 0; return r
        except Exception: fails[0] += 1; raise
    for eater, prey in rows[:limit]:
        le, lp = (tab.get(eater) or {}).get('latin'), (tab.get(prey) or {}).get('latin')
        try: kind, _n = E.check(le, lp, q)
        except Exception:
            res['error'] += 1
            if fails[0] >= 8: stopped = 'stopped after 8 failed requests in a row'; break
            continue
        res[kind] += 1; e = entry_for(kind, t[(prey, eater)], le, lp, today)
        if e: changes[(prey, eater)] = e
    written = 0 if dry else diets.set_entries(root, changes) if changes else 0
    return {'total_a': total, 'asked': sum(res.values()), 'results': res, 'written': written, 'left': total - len(changes) if not dry else total, 'stopped': stopped, 'dry': dry}


def render(r):
    x = r['results']
    return '\n'.join(['GloBI re-ask of `a` entries%s: %d of %d asked%s' % (' (dry run, nothing written)' if r['dry'] else '', r['asked'], r['total_a'], '; ' + r['stopped'] if r['stopped'] else ''),
                      '- upgraded to g (species-level record): %d' % x['species'], '- upgraded to gg (genus-level record): %d' % x['genus'], '- no record, kept as a and marked asked: %d' % x['none'],
                      '- no name to ask with, left alone: %d' % x['unnamed'], '- failed requests, left alone: %d' % x['error'], '- entries written: %d' % r['written'], '- `a` entries still to ask: %d' % r['left']])


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--limit', type=int, default=1000); ap.add_argument('--delay', type=float, default=1.0); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    r = run(ROOT, a.limit, lambda e, f: E.globi_query(e, f, a.delay), a.dry)
    print(render(r))
    if a.out: json.dump(r, open(a.out, 'w'), indent=1)
    return 0


if __name__ == '__main__': sys.exit(main())
