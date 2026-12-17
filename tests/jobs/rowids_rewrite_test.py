#!/usr/bin/env python3
"""jobs/rowids_rewrite.py (#1706): species rows get uids, resource rows keep their ids, a node's own id is not touched even when it equals a row id, files move to the new folder, the old id is kept in `was`, and the checks pass."""
import json, os, sys, tempfile, re
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import rowids_rewrite as W, place_inputs
def w(r, rel, o, **kw):
    p = os.path.join(r, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(json.dumps(o, **kw) + '\n')
def j(r, rel): return json.load(open(os.path.join(r, rel)))
with tempfile.TemporaryDirectory() as r:
    w(r, 'data/species/rows/mi/miconia.json', {'sid': 'miconia', 'name': 'Miconia', 'latin': 'Miconia', 'sk': 'group'}, indent=1)
    w(r, 'data/species/rows/ac/acer-rubrum.json', {'sid': 'acer-rubrum', 'name': 'Red maple', 'latin': 'Acer rubrum', 'sk': 'taxon'}, indent=1)
    w(r, 'data/nodes/rows/su/sunlight.json', {'sid': 'sunlight', 'name': 'Sunlight', 'latin': '', 'sk': 'resource', 'cat': 'abiotic'}, indent=1)
    w(r, 'data/diets/ac/acer-rubrum.json', {'sid': 'acer-rubrum', 'prey': {'miconia': {'ev': 'x'}}}, sort_keys=True)
    place = {'id': 'p1', 'nodes': [{'id': 'miconia', 'sp': 'acer-rubrum'}, {'id': 'sun', 'sp': 'sunlight'}, {'id': 'm2', 'sp': 'miconia'}], 'raw': [['sun', 'miconia'], ['miconia', 'm2']], 'ev': {'sun>miconia': ['a']}, 'tip': {'id': 'miconia'}}
    w(r, 'data/places/p1.json', place, sort_keys=True)
    w(r, 'data/place_inputs/p1.json', {'area': {'acer-rubrum': 'https://en.wikipedia.org/wiki/A', 'miconia': 'https://en.wikipedia.org/wiki/M'}, 'species': ['acer-rubrum', 'miconia'], 'web': place_inputs.web_inputs(place)}, sort_keys=True)
    w(r, 'data/journeys/j1.json', {'id': 'j1', 'species': 'acer-rubrum'}, sort_keys=True)
    w(r, 'data/species/taxonomy.json', {'acer-rubrum': {'class': 'x'}, 'miconia': {'class': 'y'}}, sort_keys=True)
    w(r, 'data/species/conservation_asked.json', ['acer-rubrum', 'sunlight'])
    w(r, 'data/audit/strictrows.json', {'asOf': 'x', 'kept': {}, 'places': {}, 'removed': {'old-row': ['a']}}, sort_keys=True)
    m = W.plan(r); assert sorted(m) == ['acer-rubrum', 'miconia'], m   # the resource row is not in the plan
    assert all(re.fullmatch(r'[bcdfghjkmnpqrstvwxz2-9]{8}', v) for v in m.values()) and len(set(m.values())) == 2
    before = W.totals(r); c = W.run(r, m); after = W.totals(r)
    assert before == after and W.leftovers(r, m) == [], (before, after, W.leftovers(r, m))
    a, mi = m['acer-rubrum'], m['miconia']
    row = j(r, 'data/species/rows/%s/%s.json' % (a[:2], a)); assert row['sid'] == a and row['was'] == 'acer-rubrum'
    assert not os.path.exists(os.path.join(r, 'data/species/rows/ac/acer-rubrum.json')) and os.path.exists(os.path.join(r, 'data/nodes/rows/su/sunlight.json'))
    p = j(r, 'data/places/p1.json'); assert [n['sp'] for n in p['nodes']] == [a, 'sunlight', mi]
    assert [n['id'] for n in p['nodes']] == ['miconia', 'sun', 'm2'] and p['raw'][0] == ['sun', 'miconia'] and p['tip']['id'] == 'miconia', p   # node ids, links and the tip stay
    pi = j(r, 'data/place_inputs/p1.json'); assert set(pi['area']) == {a, mi} and pi['species'] == [a, mi] and pi['web'] == place_inputs.web_inputs(p)
    d = j(r, 'data/diets/%s/%s.json' % (a[:2], a)); assert d['sid'] == a and list(d['prey']) == [mi]
    assert j(r, 'data/journeys/j1.json')['species'] == a and set(j(r, 'data/species/taxonomy.json')) == {a, mi} and j(r, 'data/species/conservation_asked.json') == [a, 'sunlight']
    assert j(r, 'data/audit/strictrows.json')['removed'] == {'old-row': ['a']}
print('ok')
