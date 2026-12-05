#!/usr/bin/env python3
"""evidenceupgrade.py: repair the stored `a` evidence entries (#1326, #1342; a one-off job, removed in the pull request that finishes it). Three passes: (1) recode `gg` to `g` where both nodes are above species level;
(2) re-ask GloBI for the `a` entries nobody asked; (3) for the ones GloBI had nothing for, look in the consumer's Wikipedia article (lib/wikidiet.py): a sentence naming the exact prey makes the entry `w`
([w, article title, matched name], src `wikipedia`; no Wikipedia text is kept), otherwise it stays `a` with src `wiki-asked`. Pass 2 in detail:

An `a` entry means no GloBI record was found when the link was made. This job asks GloBI again for "eater eats food": a record at species level makes the entry `g`, a record at genus level makes it `gg`
([code, eater name, food name], src `globi-recheck`, at today). An entry GloBI has nothing for stays `a` and gets `src: globi-asked` and today's date, so a later run skips it and the table shows it was asked.
Entries are changed only through build/diets.set_entries. Usage: evidenceupgrade.py [--limit 1000] [--delay 1.0] [--dry] [--out result.json]   (from the repository root; run again until `left` is 0)
Stops early after 8 failed requests in a row; what was done so far is kept."""
import argparse, datetime, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, 'lib'), os.path.join(ROOT, 'build'), HERE]
import species, diets, evidencesample as E, wikidiet


def todo(root):
    """[(eater sid, prey sid)] of `a` entries nobody has re-asked yet, in a fixed order."""
    return sorted((eater, prey) for (prey, eater), e in diets.table(root).items() if (e.get('ev') or ['?'])[0] == 'a' and not str(e.get('src', '')).startswith(('globi-', 'wiki')))   # an entry Wikipedia was asked about is not sent back to GloBI (it would reset the mark and be asked twice)


def todo_wiki(root):
    """[(eater sid, prey sid)] of `a` entries GloBI had nothing for and Wikipedia has not been asked about yet, grouped by consumer (one article serves all its prey)."""
    return sorted((eater, prey) for (prey, eater), e in diets.table(root).items() if (e.get('ev') or ['?'])[0] == 'a' and e.get('src') == 'globi-asked')


def recode(root, today):
    """gg -> g for an entry this job upgraded when both nodes are above species level (a genus, family or class node): the record then names the nodes exactly, so it is an exact match. -> {(prey, eater): entry}."""
    tab = species.table(root); out = {}
    for (prey, eater), e in diets.table(root).items():
        if (e.get('ev') or ['?'])[0] != 'gg' or e.get('src') != 'globi-recheck': continue
        if E.species_name((tab.get(eater) or {}).get('latin')) or E.species_name((tab.get(prey) or {}).get('latin')): continue
        out[(prey, eater)] = dict(e, ev=['g'] + list(e['ev'][1:]))
    return out


def entry_for(kind, old, le, lp, today):
    """The new table entry: an upgrade for 'species'/'genus', a marker (still `a`) for 'none'; None when the answer says nothing (unnamed)."""
    e = dict(old)
    if kind == 'species': e |= {'ev': ['g', E.species_name(le), E.species_name(lp)], 'src': 'globi-recheck', 'at': today}
    elif kind == 'genus': e |= {'ev': ['gg', E.genus(le), E.genus(lp)], 'src': 'globi-recheck', 'at': today}
    elif kind == 'none': e |= {'src': 'globi-asked', 'at': today}
    else: return None
    return e


def run(root, limit=1000, query=None, dry=False, today=None, get=None, max_requests=1500):
    """Three passes, in order: recode (no request), GloBI re-ask of the `a` entries nobody asked, Wikipedia for the ones GloBI had nothing for. `limit` counts the entries asked in the two passes together; `get` is the Wikipedia fetch (None skips that pass)."""
    today = today or datetime.date.today().isoformat(); tab = species.table(root); t = diets.table(root)
    changes = dict(recode(root, today)); recoded = len(changes)
    rows = todo(root); total = len(rows); fails = [0]; res = {'species': 0, 'genus': 0, 'none': 0, 'unnamed': 0, 'error': 0}; stopped = ''

    def q(a, b):
        try: r = (query or E.globi_query)(a, b); fails[0] = 0; return r
        except Exception: fails[0] += 1; raise
    asked = 0
    for eater, prey in rows[:limit]:
        le, lp = (tab.get(eater) or {}).get('latin'), (tab.get(prey) or {}).get('latin')
        try: kind, _n = E.check(le, lp, q)
        except Exception:
            res['error'] += 1
            if fails[0] >= 8: stopped = 'stopped after 8 failed requests in a row'; break
            continue
        res[kind] += 1; asked += 1; e = entry_for(kind, t[(prey, eater)], le, lp, today)
        if e: changes[(prey, eater)] = e
    wiki = {'asked': 0, 'match': 0, 'no match': 0, 'no article': 0, 'unnamed': 0, 'error': 0, 'sentences': []}; wiki_total = len(todo_wiki(root))
    if get is not None and not stopped:
        cache = {}; count = [0]; wf = [0]

        def g(u):
            if count[0] >= max_requests: raise StopIteration
            count[0] += 1
            try: r = get(u); wf[0] = 0; return r
            except Exception: wf[0] += 1; raise
        for eater, prey in todo_wiki(root)[:max(0, limit - asked)]:
            le, lp = tab.get(eater) or {}, tab.get(prey) or {}; old = t[(prey, eater)]
            if not le.get('latin') or not wikidiet.names_of(lp): wiki['unnamed'] += 1; continue
            try: title, txt = wikidiet.article(le['latin'], cache, g)
            except StopIteration: stopped = 'stopped at the request limit (%d)' % max_requests; break
            except Exception:
                wiki['error'] += 1
                if wf[0] >= 8: stopped = 'stopped after 8 failed requests in a row'; break
                continue
            wiki['asked'] += 1
            if not txt: wiki['no article'] += 1; changes[(prey, eater)] = dict(old, src='wiki-asked', at=today); continue
            sent = wikidiet.match(txt, wikidiet.names_of(lp))
            if sent:
                wiki['match'] += 1; wiki['sentences'].append('%s eats %s (%s): %s' % (le['latin'], lp.get('latin') or lp.get('name'), title, sent))
                changes[(prey, eater)] = dict(old, ev=['w', title, lp.get('latin') or lp.get('name')], src='wikipedia', at=today)
            else: wiki['no match'] += 1; changes[(prey, eater)] = dict(old, src='wiki-asked', at=today)
    written = 0 if dry else diets.set_entries(root, changes) if changes else 0
    return {'total_a': total, 'asked': sum(res.values()), 'results': res, 'recoded': recoded, 'wiki': wiki, 'wiki_total': wiki_total, 'written': written, 'left': total - res['species'] - res['genus'] - res['none'] if not dry else total, 'stopped': stopped, 'dry': dry}


def render(r):
    x = r['results']; w = r['wiki']
    L = ['GloBI re-ask of `a` entries%s: %d of %d asked%s' % (' (dry run, nothing written)' if r['dry'] else '', r['asked'], r['total_a'], '; ' + r['stopped'] if r['stopped'] else ''),
         '- recoded gg to g (both nodes above species level): %d' % r['recoded'],
         '- upgraded to g (species-level record): %d' % x['species'], '- upgraded to gg (genus-level record): %d' % x['genus'], '- no record, kept as a and marked asked: %d' % x['none'],
         '- no name to ask with, left alone: %d' % x['unnamed'], '- failed requests, left alone: %d' % x['error'], '- GloBI `a` entries still to ask: %d' % r['left'],
         '', 'Wikipedia check of the entries GloBI had nothing for: %d looked at (of %d)' % (w['asked'], r['wiki_total']),
         '- matched, written as w (article title and matched name; no text kept): %d' % w['match'], '- no match, kept as a and marked asked: %d' % w['no match'], '- no article, marked asked: %d' % w['no article'],
         '- no name to look for, left alone: %d' % w['unnamed'], '- failed requests, left alone: %d' % w['error'], '', '- entries written: %d' % r['written']]
    if w['sentences']: L += ['', 'Matched sentences (Wikipedia, CC BY-SA 4.0; read every one against "this consumer eats this prey"):'] + ['- ' + y for y in w['sentences']]
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--limit', type=int, default=1000); ap.add_argument('--delay', type=float, default=1.0); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    import wm
    r = run(ROOT, a.limit, lambda e, f: E.globi_query(e, f, a.delay), a.dry, get=wm.get)
    print(render(r))
    if a.out: json.dump(r, open(a.out, 'w'), indent=1)
    return 0


if __name__ == '__main__': sys.exit(main())
