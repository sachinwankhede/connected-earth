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
got = P.outline_source(d, 'a', {'lat': 1, 'lon': 1}, rec); assert got.startswith('http') and 'padus' in got and 'boundary recorded there' in got, got   # a link we can follow back (#1793)
assert P.outline_source(d, 'a', {'lat': 1, 'lon': 1}, {'a': {'source': 'resolve'}}) is None   # a boundary with no link is a check, not a source
assert P.outline_source(d, 'a', {'lat': 5, 'lon': 5}, rec) is None and P.outline_source(d, 'nope', {'lat': 1, 'lon': 1}, rec) is None
os.makedirs(os.path.join(d, 'jobs', 'reports'))
json.dump([{'id': 'a', 'name': 'Alpha Park', 'lat': 1.0, 'lon': 1.0}], open(os.path.join(d, 'jobs', 'reports', 'us-parks.json'), 'w'))
# a point outside the boundary moves to the Wikidata coordinate inside it (#1845, owner 19 Dec)
seen1 = ('Alpha Park', 'Q7', (1.5, 1.5), 90.0)
mv = P.moved_source(d, 'a', {'lat': 5, 'lon': 5}, seen1, rec)
assert mv and (mv['lat'], mv['lon']) == (1.5, 1.5) and mv['pinsrc'].startswith('https://en.wikipedia.org/wiki/Alpha_Park (') and 'Q7' in mv['pinsrc'] and 'http' in mv['pinsrc'].split('boundary at ')[1], mv
assert P.moved_source(d, 'a', {'lat': 1, 'lon': 1}, seen1, rec) is None   # our point is inside: it is already confirmed, not moved
assert P.moved_source(d, 'a', {'lat': 5, 'lon': 5}, ('Alpha Park', 'Q7', (9, 9), 9.0), rec) is None   # the coordinate is outside the boundary too: nothing agrees
assert P.moved_source(d, 'a', {'lat': 5, 'lon': 5}, ('Alpha Park', 'Q7', None, None), rec) is None and P.moved_source(d, 'a', {'lat': 5, 'lon': 5}, None, rec) is None
assert P.moved_source(d, 'a', {'lat': 5, 'lon': 5}, seen1, {'a': {'source': 'resolve'}}) is None   # a boundary with no link is not a source

# a point just outside a recorded boundary moves to the nearest point inside it; the source is the boundary's link (#1845)
sn = P.snap_source(d, 'a', {'lat': 1.0, 'lon': 2.01}, rec)
assert sn and 1.99 < sn['lon'] <= 2.0 and abs(sn['lat'] - 1.0) < 0.01 and sn['pinsrc'].startswith('http') and 'old point 1.0000,2.0100' in sn['pinsrc'] and 'nearest point inside' in sn['pinsrc'], sn
assert P.snap_source(d, 'a', {'lat': 1, 'lon': 1}, rec) is None   # already inside
assert P.snap_source(d, 'a', {'lat': 1.0, 'lon': 2.2}, rec) is None   # 22 km away: too far to be the same place's point
assert P.snap_source(d, 'a', {'lat': 1.0, 'lon': 2.01}, {'a': {'source': 'resolve'}}) is None   # a boundary with no link is a check, not a source

r = P.report_sources(d)['a']; assert (r[0], r[1]) == (1.0, 1.0) and 'us-parks.json' in r[2] and 'Alpha' in r[2]
old = RT.titles_of
RT.titles_of = lambda pages, get: {t: (t, 'Q1' if t == 'Near' else 'Q2') for t in pages}
def get(url):
    return {'entities': {'Q1': {'claims': {'P625': [{'mainsnak': {'datavalue': {'value': {'latitude': 1.0, 'longitude': 1.01}}}}]}}, 'Q2': {'claims': {'P625': [{'mainsnak': {'datavalue': {'value': {'latitude': 9.0, 'longitude': 9.0}}}}]}}}}
seen = {}
try: w = P.wikidata_sources([('n', {'lat': 1.0, 'lon': 1.0, 'imgwiki': 'Near'}), ('f', {'lat': 1.0, 'lon': 1.0, 'imgwiki': 'Far'}), ('x', {'lat': 1.0, 'lon': 1.0})], get, seen=seen)
finally: RT.titles_of = old
assert list(w) == ['n'] and w['n'].startswith('https://en.wikipedia.org/wiki/Near ('), w
assert seen['f'][1] == 'Q2' and seen['f'][3] > 1000 and seen['x'] == (None, None, None, None), seen   # the trial report sees a far coordinate and a place with no article (#1845)
pin = {'r': {'src': 'region'}, 'a': {'src': 'inside its padus outline (data/outline_records.json)'}, 'b': {'src': 'https://x.org/y (a link)'}, 'c': {'src': 'unknown'}}
import place_inputs
class Fake:
    def __init__(s, root): s.recs = {k: {'pin': v} for k, v in pin.items()}
old_pi = place_inputs.PlaceInputs, place_inputs.places
place_inputs.PlaceInputs = Fake; place_inputs.places = lambda root: [('r', {'lat': 8, 'lon': 8}), ('c', {'lat': 9, 'lon': 9}), ('b', {'lat': 1, 'lon': 1}), ('a', {'lat': 1, 'lon': 1}), ('n', {'lat': 3, 'lon': 3})]
try: lines, counts = P.decide(d, None)
finally: place_inputs.PlaceInputs, place_inputs.places = old_pi
assert [l['id'] for l in lines] == ['a', 'n', 'c'], lines   # b has a link and r is a region: both left alone, never reset to unknown; `unknown` goes last
assert lines[0]['set']['pinsrc'].startswith('http') and lines[2]['set']['pinsrc'] == 'unknown'

# the OpenStreetMap name search (#1845): a result near the point, or whose box holds it, is the source; one far away is not
res = [{'lat': '10.01', 'lon': '20.0', 'osm_type': 'relation', 'osm_id': 77, 'boundingbox': ['9.9', '10.1', '19.9', '20.1']}]
got = P.osm_sources([('p', {'lat': 10.0, 'lon': 20.0, 'name': 'Some Park'})], lambda u: json.dumps(res), pause=0)
assert got['p'].startswith('https://nominatim.openstreetmap.org/ui/details.html?osmtype=R&osmid=77'), got
far = [{'lat': '30', 'lon': '40', 'osm_type': 'node', 'osm_id': 5, 'boundingbox': ['29.9', '30.1', '39.9', '40.1']}]
assert P.osm_sources([('p', {'lat': 10.0, 'lon': 20.0, 'name': 'Some Park'})], lambda u: json.dumps(far), pause=0) == {}
assert P.osm_sources([('p', {'lat': 10.0, 'lon': 20.0, 'name': 'Some Park'})], lambda u: 1 / 0, pause=0) == {}   # a failed lookup is no source
print('pinsources ok')
