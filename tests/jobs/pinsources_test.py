#!/usr/bin/env python3
"""jobs/pinsources.py: a map point gets a source only when one can be verified; the rest is `unknown`."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import pinsources as P, rowtitles as RT

assert abs(P.km(0, 0, 0, 1) - 111.2) < 0.5 and P.km(10, 20, 10, 20) == 0
d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'outlines'))
json.dump({'n': 'A', 'r': [[0, 0, 0, 2, 2, 2, 2, 0, 0, 0]]}, open(os.path.join(d, 'data', 'outlines', 'a.json'), 'w'))
rec = {'a': {'source': 'padus'}}
assert P.outline_source(d, 'a', {'lat': 1, 'lon': 1}, rec) == 'inside its padus outline (data/outline_records.json)'
assert P.outline_source(d, 'a', {'lat': 5, 'lon': 5}, rec) is None and P.outline_source(d, 'nope', {'lat': 1, 'lon': 1}, rec) is None
os.makedirs(os.path.join(d, 'jobs', 'reports'))
json.dump([{'id': 'a', 'name': 'Alpha Park', 'lat': 1.0, 'lon': 1.0}], open(os.path.join(d, 'jobs', 'reports', 'us-parks.json'), 'w'))
r = P.report_sources(d)['a']; assert (r[0], r[1]) == (1.0, 1.0) and 'us-parks.json' in r[2] and 'Alpha' in r[2]
old = RT.titles_of
RT.titles_of = lambda pages, get: {t: (t, 'Q1' if t == 'Near' else 'Q2') for t in pages}
def get(url):
    return {'entities': {'Q1': {'claims': {'P625': [{'mainsnak': {'datavalue': {'value': {'latitude': 1.0, 'longitude': 1.01}}}}]}}, 'Q2': {'claims': {'P625': [{'mainsnak': {'datavalue': {'value': {'latitude': 9.0, 'longitude': 9.0}}}}]}}}}
try: w = P.wikidata_sources([('n', {'lat': 1.0, 'lon': 1.0, 'imgwiki': 'Near'}), ('f', {'lat': 1.0, 'lon': 1.0, 'imgwiki': 'Far'}), ('x', {'lat': 1.0, 'lon': 1.0})], get)
finally: RT.titles_of = old
assert list(w) == ['n'] and w['n'].startswith('https://en.wikipedia.org/wiki/Near ('), w
print('pinsources ok')
