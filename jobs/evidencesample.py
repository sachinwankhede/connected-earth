#!/usr/bin/env python3
"""evidencesample.py: re-ask GloBI about a sample of stored evidence entries and report how the stored code compares with what GloBI says now (read only; #1326).

An entry in data/diets is [code, eater name, food name]: g exact species, gg genus, gf family, ga added from a record, a no GloBI record (jobs/research.py). The `a` entries carry no names and no date, so
nothing shows whether GloBI was asked and found nothing, or never asked. This job asks: for a sample of `a` entries (and a few of each other code, as a control), it queries GloBI for "eater eats food" at
species level, then at genus level, and counts the answers. It writes nothing in the repository; the result is printed (and `--out` writes it as JSON for the workflow summary).
Usage: evidencesample.py [--n-a 200] [--n-other 20] [--seed 1] [--delay 1.0] [--max-calls 1500] [--out result.json]   (run from the repository root)
All requests go through lib/fetch.py (host api.globalbioticinteractions.org, listed in lib/allowed_sources.json). Stops early after 8 failed requests in a row."""
import argparse, json, os, random, sys, time, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, 'lib'), os.path.join(ROOT, 'build'), HERE]
import fetch, species, diets

UA = 'ConnectedEarth/1.0 (https://connected-earth-5ps.pages.dev/; data job)'
CODES = ('a', 'g', 'gg', 'cd', 'gf', 'ga')


def species_name(latin):
    """The species of a name that may carry a subspecies: the first two words; None when it is a genus or empty."""
    w = (latin or '').split()
    return ' '.join(w[:2]) if len(w) >= 2 else None


def genus(latin):
    w = (latin or '').split()
    return w[0] if w else None


def pairs(root):
    """[(code, eater sid, prey sid)] for every entry of the evidence table."""
    out = []
    for (prey, eater), e in diets.table(root).items(): out.append(((e.get('ev') or ['?'])[0], eater, prey))
    return out


def sample(rows, n_a, n_other, seed):
    rng = random.Random(seed); out = []
    for code in CODES:
        pool = sorted(r for r in rows if r[0] == code)
        out += rng.sample(pool, min(n_a if code == 'a' else n_other, len(pool)))
    return out


def globi_query(eater, food, delay=0.0):
    """Number of records (at most 5) GloBI returns for 'eater eats food'; raises on a failed request."""
    u = 'https://api.globalbioticinteractions.org/interaction?sourceTaxon=%s&targetTaxon=%s&interactionType=eats&type=json.v2&limit=5' % (urllib.parse.quote(eater), urllib.parse.quote(food))
    if delay: time.sleep(delay)
    d = fetch.fetch_json(u, headers={'User-Agent': UA}, timeout=60)
    if not isinstance(d, list): raise ValueError('unexpected answer')
    return len(d)


def check(eater_latin, food_latin, query):
    """('species'|'genus'|'none'|'unnamed', records): the finest level at which GloBI has a record. `unnamed` when a node has no species-level name to ask with and no genus either."""
    se, sf = species_name(eater_latin), species_name(food_latin)
    if se and sf:
        n = query(se, sf)
        if n: return 'species', n
    ge, gf = genus(eater_latin), genus(food_latin)
    if not ge or not gf: return 'unnamed', 0
    if (ge, gf) != (se, sf):
        n = query(ge, gf)
        if n: return 'genus', n
    return 'none', 0


def run(root, n_a=200, n_other=20, seed=1, query=None, max_calls=1500):
    tab = species.table(root); rows = sample(pairs(root), n_a, n_other, seed)
    calls = [0]; fails = [0]

    def q(a, b):
        if calls[0] >= max_calls: raise StopIteration
        calls[0] += 1
        try: r = (query or globi_query)(a, b); fails[0] = 0; return r
        except StopIteration: raise
        except Exception: fails[0] += 1; raise
    res = {c: {'asked': 0, 'species': 0, 'genus': 0, 'none': 0, 'unnamed': 0, 'error': 0, 'genus_node': 0} for c in CODES}; examples = {'none': [], 'genus': []}
    stopped = ''
    for code, eater, prey in rows:
        le, lp = (tab.get(eater) or {}).get('latin'), (tab.get(prey) or {}).get('latin')
        r = res[code]; r['asked'] += 1
        if not species_name(le) or not species_name(lp): r['genus_node'] += 1
        try: kind, _n = check(le, lp, q)
        except StopIteration: stopped = 'stopped at the call limit (%d)' % max_calls; r['asked'] -= 1; break
        except Exception:
            r['error'] += 1
            if fails[0] >= 8: stopped = 'stopped after 8 failed requests in a row'; break
            continue
        r[kind] += 1
        if kind in examples and code == 'a' and len(examples[kind]) < 8: examples[kind].append('%s eats %s' % (le, lp))
    return {'seed': seed, 'calls': calls[0], 'stopped': stopped, 'by_stored_code': res, 'examples': examples}


def render(r):
    out = ['GloBI re-ask, seed %s, %d requests%s' % (r['seed'], r['calls'], '; ' + r['stopped'] if r['stopped'] else ''), '', '| stored code | asked | record at species level | at genus level only | no record | no name to ask with | failed | of which a node is genus-only |', '|---|---:|---:|---:|---:|---:|---:|---:|']
    for c in CODES:
        v = r['by_stored_code'][c]; t = v['asked'] or 1
        out.append('| %s | %d | %d (%d%%) | %d | %d (%d%%) | %d | %d | %d |' % (c, v['asked'], v['species'], 100 * v['species'] / t, v['genus'], v['none'], 100 * v['none'] / t, v['unnamed'], v['error'], v['genus_node']))
    for k, lab in (('genus', 'Stored `a`, GloBI has a genus-level record'), ('none', 'Stored `a`, GloBI has nothing')):
        if r['examples'][k]: out += ['', lab + ' (examples):'] + ['- ' + x for x in r['examples'][k]]
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--n-a', type=int, default=200); ap.add_argument('--n-other', type=int, default=20); ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--delay', type=float, default=1.0); ap.add_argument('--max-calls', type=int, default=1500); ap.add_argument('--out')
    a = ap.parse_args(argv)
    query = lambda e, f: globi_query(e, f, a.delay)
    r = run(ROOT, a.n_a, a.n_other, a.seed, query, a.max_calls)
    print(render(r))
    if a.out: json.dump(r, open(a.out, 'w'), ensure_ascii=False, indent=1)
    return 0


if __name__ == '__main__': sys.exit(main())
