#!/usr/bin/env python3
"""outlineids.py: trial for #1794 (read only). Asks the open sources again about a sample of stored outlines and reports whether the exact source record can be found.

PAD-US (source `padus`): the stored unit name `n` is asked as a query (lib/outline_records.padus_page); the report counts the rows it returns (0 = the link would show nothing).
OpenStreetMap and Wikidata: the same lookup the outline job uses (bounds_more.outline_for) is run for the place; the report says whether it finds an outline, whether it is the stored one (same points count), and the page it gives.
Writes nothing in the repository. Usage: outlineids.py [--n-padus 40] [--n-other 40] [--seed 1] [--out result.json]   (from the repository root). Requests go through lib/fetch.py."""
import argparse, json, os, random, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, 'lib'), os.path.join(ROOT, 'build'), HERE]
import fetch, outline_records as orc, bounds_more as bm

UA = 'ConnectedEarth/1.0 (https://connected-earth-5ps.pages.dev/; data job)'


def padus_rows(unit):
    """How many PAD-US rows carry this unit name (None when the service did not answer)."""
    q = {'where': "Unit_Nm='%s'" % (unit or '').replace("'", "''"), 'returnCountOnly': 'true', 'f': 'json'}
    try:
        r = json.loads(fetch.urlopen(urllib.request.Request(orc.PADUS_QUERY + '?' + urllib.parse.urlencode(q), headers={'User-Agent': UA}), timeout=60).read().decode('utf-8'))
        return r.get('count')
    except Exception:
        return None


def npoints(rings): return sum(len(r) // 2 for r in rings) if rings else 0


def run(root, n_padus, n_other, seed, delay=1.2):
    recs = json.load(open(os.path.join(root, 'data', 'outline_records.json')))
    pools = {'padus': [], 'other': []}
    for pid, e in sorted(recs.items()):
        if isinstance(e, dict) and e.get('source') and not e.get('page') and e['source'] != 'resolve': pools['padus' if e['source'] == 'padus' else 'other'].append(pid)
    rng = random.Random(seed); out = {'padus': [], 'other': []}
    for pid in rng.sample(pools['padus'], min(n_padus, len(pools['padus']))):
        o = json.load(open(os.path.join(root, 'data', 'outlines', pid + '.json'))); out['padus'].append({'id': pid, 'unit': o.get('n'), 'rows': padus_rows(o.get('n'))}); time.sleep(0.3)
    places = {e['id']: e for e in bm.places(root, want=tuple(pools['other']))}
    for pid in rng.sample(pools['other'], min(n_other, len(pools['other']))):
        e = places.get(pid)
        if not e: out['other'].append({'id': pid, 'found': 'no place file'}); continue
        packed, src, page = bm.outline_for(e); stored = json.load(open(os.path.join(root, 'data', 'outlines', pid + '.json')))
        out['other'].append({'id': pid, 'stored': recs[pid]['source'], 'found': src, 'page': page, 'same_size': bool(packed) and npoints(packed) == npoints(stored.get('r'))}); time.sleep(delay)
    return out


def report(out):
    p, o = out['padus'], out['other']
    lines = ['PAD-US: %d asked, %d with 1 or more rows, %d with none, %d no answer' % (len(p), sum(1 for x in p if x['rows']), sum(1 for x in p if x['rows'] == 0), sum(1 for x in p if x['rows'] is None))]
    lines += ['  none/no answer: %s (%s)' % (x['id'], x['unit']) for x in p if not x['rows']]
    lines.append('OSM/Wikidata: %d asked, %d found an outline with a page, %d the same size as stored, %d found nothing' % (len(o), sum(1 for x in o if x.get('page')), sum(1 for x in o if x.get('same_size')), sum(1 for x in o if not x.get('page'))))
    lines += ['  %s: stored %s, found %s, same size %s, %s' % (x['id'], x.get('stored'), x.get('found'), x.get('same_size'), x.get('page')) for x in o]
    return '\n'.join(lines)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--n-padus', type=int, default=40); ap.add_argument('--n-other', type=int, default=40); ap.add_argument('--seed', type=int, default=1); ap.add_argument('--out')
    a = ap.parse_args(); res = run(ROOT, a.n_padus, a.n_other, a.seed); print(report(res))
    if a.out: json.dump(res, open(a.out, 'w'), indent=1)
