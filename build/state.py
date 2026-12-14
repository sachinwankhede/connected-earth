#!/usr/bin/env python3
"""state.py: the park list of one US state, as candidates for the place writer (docs/ADD-PLACE.md). It creates nothing.

  python3 build/state.py IL --top 25 [--out candidates.json]    the largest state parks of Illinois that are not already places, as a JSON list for data-addplaces

Reads PAD-US (largest state parks first, clubs and federal refuges dropped, near-duplicates dropped) and removes every park the place writer would call an existing place or a duplicate
(lib/places.py identify), so the list is parks that can be new. Adding them is jobs/addplace.py (workflow data-addplaces: its `state` and `top` inputs call this). Until 1 Dec 2026 this file also
built and wrote the places itself (workflows data-state and data-states); that path had no identity check, no required picture, outline, article or story, and is gone."""
import json, os, re, sys, urllib.parse, urllib.request
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'lib')); import fetch   # every download goes through the allowed-sources guard (lib/fetch.py)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build')); sys.path.insert(0, os.path.join(ROOT, 'jobs'))
B = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Fee_Managers_PADUS/FeatureServer/0/query"
STATES = dict(AL='Alabama', AK='Alaska', AZ='Arizona', AR='Arkansas', CA='California', CO='Colorado', CT='Connecticut', DE='Delaware', FL='Florida', GA='Georgia', HI='Hawaii', ID='Idaho', IL='Illinois', IN='Indiana', IA='Iowa', KS='Kansas', KY='Kentucky', LA='Louisiana', ME='Maine', MD='Maryland', MA='Massachusetts', MI='Michigan', MN='Minnesota', MS='Mississippi', MO='Missouri', MT='Montana', NE='Nebraska', NV='Nevada', NH='New Hampshire', NJ='New Jersey', NM='New Mexico', NY='New York', NC='North Carolina', ND='North Dakota', OH='Ohio', OK='Oklahoma', OR='Oregon', PA='Pennsylvania', RI='Rhode Island', SC='South Carolina', SD='South Dakota', TN='Tennessee', TX='Texas', UT='Utah', VT='Vermont', VA='Virginia', WA='Washington', WV='West Virginia', WI='Wisconsin', WY='Wyoming')

def get(p):
    """One PAD-US query. An answer with an `error` (the service limits calls per minute: 429, 'Retry after 60 sec') is waited out and asked again, never read as an empty list."""
    import time
    err = RuntimeError('PAD-US gave no answer')
    for t in range(5):
        try:
            j = json.load(fetch.urlopen(B + '?' + urllib.parse.urlencode(dict(p, f='json')), timeout=180))
            if not (isinstance(j, dict) and 'error' in j): return j
            err = RuntimeError('PAD-US error: %s' % str(j['error'])[:200]); time.sleep(65)
        except Exception as e: err = e; time.sleep(5)
    raise err

def slug(name): return re.sub(r'[^a-z0-9]', '', re.sub(r' (State )?(Park|Recreation Area|Historic Site|Natural Area)$', '', name, flags=re.I).lower())[:16]
def kind(name):
    n = name.lower()
    if re.search(r'lake|reservoir|river|spring|bay|falls|creek|marsh|swamp|wetland|island', n): return 'Lakes & wetlands'
    if re.search(r'prairie|grassland|savanna|plain', n): return 'Grassland'
    return 'Forest'

def seed(st, top):
    rows = {}; off = 0
    while True:
        d = get(dict(where="State_Nm='%s' AND Des_Tp='SP' AND Mang_Type IN ('STAT','UNK')" % st, outFields='Unit_Nm,GIS_Acres,Mang_Name', returnGeometry='false', resultOffset=off, resultRecordCount=1000))
        for f in d.get('features', []):
            a = f['attributes']; r = rows.setdefault(a['Unit_Nm'], dict(acres=0, mgr=a['Mang_Name'])); r['acres'] += a['GIS_Acres'] or 0
        if not d.get('exceededTransferLimit'): break
        off += 1000
    if not rows: raise RuntimeError('PAD-US lists no state parks for %s' % st)   # an empty state is a failed query here, not a state with no parks
    NOT_PARKS = re.compile(r'golf|country club|tennis|racquet|wildlife refuge|\bNWR\b|cemetery|speedway|fairground', re.I)   # PAD-US lists some clubs and federal refuges as state parks
    for n in [n for n in rows if NOT_PARKS.search(n)]: print('skipped (not a state park):', n); del rows[n]
    names = sorted(rows, key=lambda n: -rows[n]['acres'])[:top + 6]      # a few extra: duplicates are dropped below, then the list is cut to `top`
    import points
    out = []
    for n in names:
        acres = rows[n]['acres']; k = 1 if acres < 3000 else 3 if acres < 20000 else 5
        try: pts = points.pick(n, k)
        except Exception as ex: print('skipped', n, '-', ex); continue
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        radius = round(max(1.5, min(12, (acres * 0.004047) ** 0.5 / 2)), 1)
        i = st.lower() + slug(n)
        out.append(dict(id=i, name=n, short=re.sub(r' (State )?(Park|Recreation Area)$', '', n)[:20], states=[STATES[st]], kind=kind(n), lat=round(sum(ys) / len(ys), 4), lon=round(sum(xs) / len(xs), 4),
                        radius=radius, points=pts if k > 1 else None, acres=round(acres), des='SP', mgr=rows[n]['mgr']))
    import dupes
    kept, dropped = dupes.dedupe(out)
    for a, b in dropped: print('dropped duplicate', a, '(same place as %s)' % b)
    return kept[:top]

def candidates(st, top, root=ROOT):
    """The `top` largest parks of state `st` that the place writer would not refuse as existing or duplicate, as addplace candidates {name, state, lat, lon, kind, radius}."""
    sys.path.insert(0, os.path.join(root, 'lib')); import places
    import outline_records
    w = places.Places(root); out = []
    for p in seed(st, top * 3):   # an existing park is taken out below, so look further down the list than `top`
        c = dict(name=p['name'], state=st, lat=p['lat'], lon=p['lon'], kind=p['kind'], radius=p['radius'], pinsrc=outline_records.padus_page(p['name']))
        ident = w.identify(c, False)
        if ident['status'] != 'new': print('skipped (%s): %s' % (ident['status'], p['name'])); continue
        out.append(c)
        if len(out) >= top: break
    return out

def main(argv):
    if not argv or argv[0].upper() not in STATES: sys.exit('usage: state.py <two-letter state> [--top N] [--out file]; unknown state %r' % (argv[0] if argv else ''))
    st = argv[0].upper(); top = int(argv[argv.index('--top') + 1]) if '--top' in argv else 25
    cs = candidates(st, top)
    if '--out' in argv: json.dump(cs, open(argv[argv.index('--out') + 1], 'w'), ensure_ascii=False)
    print('%d candidate parks for %s' % (len(cs), st)); return 0 if cs else 1

if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
