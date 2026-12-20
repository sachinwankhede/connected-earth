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


def oid_of(page):
    """The exact id inside a source page: `R9450443` from a Nominatim details link, `Q9648` from a Wikidata link; None for anything else."""
    import re
    m = re.search(r'osmtype=([NWR])&osmid=(\d+)', page or '')
    if m: return m.group(1) + m.group(2)
    m = re.search(r'wikidata\.org/wiki/(Q\d+)$', page or '')
    return m.group(1) if m else None


def backfill(root, finder, today, dry=True, limit=200):
    """Stores `oid` on every OpenStreetMap or Wikidata outline record that has no page or id, when the source gives back the stored outline (same number of points). One that differs is listed in
    data/audit/outline_recheck.json for a person and never changed (an official or changed source is a decision, #1662). `finder(place)` is bounds_more.outline_for. Returns (stored, differs, none)."""
    recs = orc.OutlineRecords(root); places = {e['id']: e for e in bm.places(root, want=tuple(recs.recs))}; stored = []; differs = []; none = []
    for pid, e in sorted(recs.recs.items()):
        if e.get('source') not in ('osm', 'wikidata') or e.get('page') or e.get('oid'): continue
        if len(stored) + len(differs) + len(none) >= limit: break
        pl = places.get(pid)
        packed, src, page = finder(pl) if pl else (None, None, None); oid = oid_of(page)
        o = json.load(open(os.path.join(root, 'data', 'outlines', pid + '.json')))
        if not packed or not oid or src != e['source']: none.append(pid); continue
        if npoints(packed) != npoints(o.get('r')): differs.append({'id': pid, 'stored_points': npoints(o.get('r')), 'found_points': npoints(packed), 'oid': oid}); continue
        e['oid'] = oid; e['checkedAt'] = today; stored.append(pid); time.sleep(0 if dry else 1.2)
    if not dry:
        recs.commit()
        if differs:
            f = os.path.join(root, 'data', 'audit', 'outline_recheck.json'); os.makedirs(os.path.dirname(f), exist_ok=True)
            old = json.load(open(f)) if os.path.exists(f) else {}
            for d in differs: old[d['id']] = d
            json.dump(old, open(f, 'w'), indent=1, sort_keys=True)
    return stored, differs, none


def refetch(root, ids):
    """Clears the outline file and record of outlines listed in data/audit/outline_recheck.json so the outline job fetches them again (new shape and exact id together). Only ids from that list; returns the ids cleared."""
    audit = os.path.join(root, 'data', 'audit', 'outline_recheck.json'); listed = json.load(open(audit)) if os.path.exists(audit) else {}
    recs = orc.OutlineRecords(root); done = []
    for pid in ids:
        if pid not in listed: print('  not in the recheck list, skipped:', pid); continue
        f = os.path.join(root, 'data', 'outlines', pid + '.json')
        if os.path.exists(f): os.remove(f)
        recs.recs.pop(pid, None); listed.pop(pid); done.append(pid)
    recs.commit()
    if listed: json.dump(listed, open(audit, 'w'), indent=1, sort_keys=True)
    elif os.path.exists(audit): os.remove(audit)
    return done


def dedupe(root, dry=True):
    """Removes a ring that an outline stores twice (PAD-US returned one unit as several rows with the same shape; #1845). The shape is the same, but the inside test counts a point in two identical rings as outside. No network, no change to the record. Returns {place id: rings removed}."""
    od = os.path.join(root, 'data', 'outlines'); out = {}
    for f in sorted(os.listdir(od)) if os.path.isdir(od) else []:
        if not f.endswith('.json'): continue
        o = json.load(open(os.path.join(od, f), encoding='utf-8')); rings = o.get('r') or []; keep = []
        for r in rings:
            if r not in keep: keep.append(r)
        if len(keep) < len(rings):
            out[f[:-5]] = len(rings) - len(keep)
            if not dry: o['r'] = keep; json.dump(o, open(os.path.join(od, f), 'w'), separators=(',', ':'), ensure_ascii=False)
    return out


if __name__ == '__main__' and sys.argv[1:2] == ['refetch']:
    print('cleared for a new fetch:', ' '.join(refetch(ROOT, sys.argv[2:])))
elif __name__ == '__main__' and sys.argv[1:2] == ['dedupe']:
    d = dedupe(ROOT, '--dry' in sys.argv); print('%d outlines had a ring stored twice (%d rings removed)%s' % (len(d), sum(d.values()), ' (dry run)' if '--dry' in sys.argv else '')); [print('  ', k, v) for k, v in d.items()]
elif __name__ == '__main__' and sys.argv[1:2] == ['backfill']:
    import datetime
    ap = argparse.ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--max', type=int, default=200)
    a = ap.parse_args(); st, di, no = backfill(ROOT, bm.outline_for, datetime.date.today().isoformat(), a.dry, a.max)
    print('outline ids: %d stored, %d differ (listed), %d not found' % (len(st), len(di), len(no))); [print('  differs:', d['id']) for d in di]; [print('  none:', p) for p in no]
elif __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--n-padus', type=int, default=40); ap.add_argument('--n-other', type=int, default=40); ap.add_argument('--seed', type=int, default=1); ap.add_argument('--out')
    a = ap.parse_args(); res = run(ROOT, a.n_padus, a.n_other, a.seed); print(report(res))
    if a.out: json.dump(res, open(a.out, 'w'), indent=1)
