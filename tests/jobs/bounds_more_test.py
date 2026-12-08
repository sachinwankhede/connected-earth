#!/usr/bin/env python3
"""#977: jobs/bounds_more.py writes the credit record of every outline it finds and a miss for every park it does not, and does not retry a miss before its delay is over."""
import datetime, json, os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'jobs')); sys.path.insert(0, os.path.join(ROOT, 'lib'))
import bounds_more as bm, outline_records as orc, photo_registry as pr

NOW = datetime.datetime(2026, 11, 16, 12, 0, tzinfo=datetime.timezone.utc)
RING = [(0.0, 0.0), (0.0, 0.1), (0.1, 0.1), (0.1, 0.0), (0.0, 0.0)]


def put(root, rel, obj):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f: json.dump(obj, f)


class OutlineForTests(unittest.TestCase):
    """#1286: outline_for gives one place's outline (Wikidata first, then OpenStreetMap), for data-addplaces outside the US."""
    def setUp(self):
        self._w, self._c, self._o = bm.wikidata, bm.from_commons, bm.from_osm
        bm.from_commons = lambda f: [RING]
    def tearDown(self): bm.wikidata, bm.from_commons, bm.from_osm = self._w, self._c, self._o
    E = {'id': 'xp', 'name': 'P National Park', 'lat': 0.05, 'lon': 0.05}
    def test_wikidata_first(self):
        bm.wikidata = lambda e: ('Q1', 'File.map'); bm.from_osm = lambda e, q: (_ for _ in ()).throw(AssertionError('not asked'))
        packed, src, page = bm.outline_for(self.E)
        self.assertTrue(packed); self.assertEqual(src, 'wikidata'); self.assertEqual(page, 'https://www.wikidata.org/wiki/Q1')
    def test_osm_when_wikidata_has_none_and_nothing_when_neither(self):
        bm.wikidata = lambda e: (None, None); bm.from_osm = lambda e, q: ([RING], 'https://osm/x')
        self.assertEqual(bm.outline_for(self.E)[1:], ('osm', 'https://osm/x'))
        bm.from_osm = lambda e, q: (None, None)
        self.assertEqual(bm.outline_for(self.E), (None, None, None))
    def test_an_outline_far_from_the_place_is_dropped(self):
        bm.wikidata = lambda e: ('Q1', 'File.map')
        self.assertEqual(bm.outline_for(dict(self.E, lat=50.0, lon=50.0)), (None, None, None))


class AcquireTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(); self.calls = []
        for pid, park in (('wd', True), ('os', True), ('no', True), ('city', False)):
            put(self.root, 'data/places/%s.json' % pid, {'id': pid, 'name': pid.upper() + ' National Park', 'lat': 0.05, 'lon': 0.05, 'park': park})
        self._w, self._c, self._o = bm.wikidata, bm.from_commons, bm.from_osm
        bm.wikidata = lambda e: ('Q1', 'File.map') if e['id'] == 'wd' else (None, None)
        bm.from_commons = lambda f: [RING]
        bm.from_osm = lambda e, qid: ([RING], 'https://nominatim.openstreetmap.org/ui/details.html?osmtype=R&osmid=9') if e['id'] == 'os' else (None, None)
        bm.time.sleep = lambda s: None

    def tearDown(self): bm.wikidata, bm.from_commons, bm.from_osm = self._w, self._c, self._o

    def test_found_outlines_get_a_record_and_the_rest_a_miss(self):
        got, missing = bm.run(root=self.root, now=NOW)
        self.assertEqual(got, 2); self.assertEqual([e['id'] for e in missing], ['no'])
        r = orc.OutlineRecords(self.root)
        self.assertEqual({k: v['source'] for k, v in r.recs.items()}, {'wd': 'wikidata', 'os': 'osm'})
        self.assertEqual(r.recs['wd']['page'], 'https://www.wikidata.org/wiki/Q1'); self.assertIn('osmtype=R', r.recs['os']['page'])
        self.assertEqual(r.miss_['no']['status'], 'none'); self.assertEqual(r.miss_['no']['attempts'], 1)
        self.assertEqual(r.check(), []); self.assertNotIn('city', r.miss_)   # not a park: not looked for

    def test_a_miss_is_not_retried_before_its_delay_and_is_afterwards(self):
        bm.run(root=self.root, now=NOW)
        asked = []; bm.wikidata = lambda e: (asked.append(e['id']), (None, None))[1]
        bm.run(root=self.root, now=NOW + datetime.timedelta(minutes=30)); self.assertEqual(asked, [])
        bm.run(root=self.root, now=NOW + datetime.timedelta(days=8)); self.assertEqual(asked, ['no'])
        self.assertEqual(orc.OutlineRecords(self.root).miss_['no']['attempts'], 2)

    def test_a_found_outline_leaves_the_missing_list(self):
        bm.run(root=self.root, now=NOW); bm.from_osm = lambda e, qid: ([RING], None)
        bm.run(root=self.root, now=NOW + datetime.timedelta(days=8))
        r = orc.OutlineRecords(self.root); self.assertIn('no', r.recs); self.assertNotIn('no', r.miss_); self.assertEqual(r.check(), [])

    def test_a_file_from_the_pad_us_step_gets_its_record(self):
        put(self.root, 'data/outlines/wd.json', {'n': 'x', 'r': [[0, 0, 0, 1, 1, 1, 0, 0]]})   # no `s`: PAD-US
        bm.run(root=self.root, now=NOW); self.assertEqual(orc.OutlineRecords(self.root).recs['wd']['source'], 'padus')


class MissReason(unittest.TestCase):
    """8 Dec 2026: 27 places came back "none" with nothing in the log saying why; a miss now prints what each source returned."""
    E = {'id': 'xnyu', 'name': 'Nyungwe Forest National Park', 'lat': -2.5, 'lon': 29.2, 'country': '646', 'sources': [{'url': 'https://en.wikipedia.org/wiki/Nyungwe_Forest', 'title': 'Wikipedia: Nyungwe'}]}

    def setUp(self):
        self._g, self._w, self._s = bm.get, bm.wikidata, bm.time.sleep
        bm.time.sleep = lambda *_: None

    def tearDown(self): bm.get, bm.wikidata, bm.time.sleep = self._g, self._w, self._s

    def _miss(self, osm):
        import io, contextlib
        bm.wikidata = lambda e: ('Q42', None); bm.get = lambda url, *a, **k: json.dumps(osm)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): r = bm.outline_for(self.E)
        self.assertEqual(r, (None, None, None)); return buf.getvalue()

    def test_a_miss_names_each_source_and_each_candidate(self):
        out = self._miss([{'name': 'Nyungwe', 'lat': '-2.5', 'lon': '29.2', 'category': 'place', 'type': 'locality', 'geojson': {'type': 'Point'}},
                          {'name': 'Nyungwe National Park', 'lat': '-2.5', 'lon': '29.3', 'category': 'boundary', 'type': 'national_park', 'geojson': {'type': 'Polygon', 'coordinates': []}}])
        self.assertIn('no outline why xnyu', out); self.assertIn('item Q42, map boundary no', out); self.assertIn('2 result(s)', out)
        self.assertIn('Nyungwe: Point, not a polygon', out); self.assertIn('boundary/national_park', out)

    def test_no_results_is_said(self):
        self.assertIn('0 result(s)', self._miss([]))


if __name__ == '__main__': unittest.main()
