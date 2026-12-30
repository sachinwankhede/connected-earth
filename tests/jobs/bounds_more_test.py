#!/usr/bin/env python3
"""#977: jobs/bounds_more.py writes the credit record of every outline it finds and a miss for every park it does not, and does not retry a miss before its delay is over."""
from unittest import mock
import datetime, json, os, sys, tempfile, unittest, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'jobs')); sys.path.insert(0, os.path.join(ROOT, 'lib'))
import bounds_more as bm, outline_records as orc, photo_registry as pr

NOW = datetime.datetime(2026, 11, 16, 12, 0, tzinfo=datetime.timezone.utc)
bm.known_area = lambda e: None   # no network in tests
bm.ecoregions._cache['r'] = {}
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
    def test_the_relation_on_the_wikidata_item_is_used_before_the_name_search(self):   # Kanha
        f = bm.from_pin
        try:
            def wd(e): bm.OSMREL[:] = ['R9']; return ('Q1', None)
            bm.wikidata = wd; bm.from_pin = lambda ref: ([RING], 'https://osm/' + ref)
            bm.from_osm = lambda e, q: (_ for _ in ()).throw(AssertionError('not asked'))
            self.assertEqual(bm.outline_for(self.E)[1:], ('osm', 'https://osm/R9'))
        finally: bm.from_pin = f; del bm.OSMREL[:]
    def test_a_pinned_object_is_used_before_any_search(self):   # #1617
        p, f = bm.pins, bm.from_pin
        try:
            bm.pins = lambda: {'xp': 'R1'}; bm.from_pin = lambda ref: ([RING], 'https://osm/R1')
            bm.wikidata = lambda e: (_ for _ in ()).throw(AssertionError('not asked'))
            self.assertEqual(bm.outline_for(self.E)[1:], ('osm', 'https://osm/R1'))
        finally: bm.pins, bm.from_pin = p, f

    def test_a_place_pinned_as_none_takes_no_outline(self):   # #1617
        old = bm.pins; bm.pins = lambda: {'xp': 'none'}; bm.wikidata = lambda e: (_ for _ in ()).throw(AssertionError('not asked'))
        try: self.assertEqual(bm.outline_for({'id': 'xp', 'name': 'X', 'lat': 1, 'lon': 1}), (None, None, None))
        finally: bm.pins = old

    def test_pinned_names_are_searched_with_the_place(self):   # #1617
        old = bm.pins; bm.pins = lambda: {'xp': 'name:Loc A|Loc B'}; bm.wikidata = lambda e: (None, None); seen = []
        bm.from_osm = lambda e, q: (seen.extend(bm.OTHER), (None, None))[1]
        try: bm.outline_for({'id': 'xp', 'name': 'X', 'lat': 1, 'lon': 1}); self.assertEqual(seen[:2], ['Loc A', 'Loc B'])
        finally: bm.pins = old; del bm.OTHER[:]

    def test_a_pinned_ecoregion_needs_the_point_inside(self):   # #1617
        p = bm.pins
        square = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
        try:
            bm.pins = lambda: {'xp': 'eco:Desert'}; bm.ecoregions._cache['r'] = {'Desert': [square]}; bm.wikidata = lambda e: (None, None); bm.from_osm = lambda e, q: (None, None)
            self.assertEqual(bm.outline_for(self.E)[1], 'resolve')
            self.assertEqual(bm.outline_for(dict(self.E, lat=5.0)), (None, None, None))
        finally: bm.pins = p; bm.ecoregions._cache['r'] = {}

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

    def test_a_named_site_moves_the_rough_point_into_its_outline(self):   # #1443
        put(self.root, 'data/places/os.json', {'id': 'os', 'name': 'OS National Park', 'lat': 0.05, 'lon': 0.18, 'park': True})
        import places as PL
        seen = []
        class W:
            def __init__(s, root): s.places = {'os': json.load(open(os.path.join(root, 'data/places/os.json')))}
            def update(s, pid, ch): seen.append(ch); s.places[pid].update({k: v for k, v in ch.items() if k != 'pinsrc'}); return {'status': 'updated'}
        with mock.patch.object(PL, 'Places', W): got, missing = bm.run(want=['os:move'], root=self.root, now=NOW)
        self.assertEqual((got, missing), (1, []))
        self.assertIn('osmid=9 (the point of this place lay', seen[0]['pinsrc'])
        r = orc.OutlineRecords(self.root); self.assertEqual(r.recs['os']['inputs']['lat'], seen[0]['lat'])
        self.assertTrue(os.path.exists(os.path.join(self.root, 'data/outlines/os.json')))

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


def poly(x0, y0, x1, y1):
    return {'type': 'Polygon', 'coordinates': [[[x0, y0], [x0, y1], [x1, y1], [x1, y0], [x0, y0]]]}


class OsmLookup(unittest.TestCase):
    """8 Dec 2026: 19 of 27 misses had 0 results for the full name; Defensores del Chaco and Fernando de Noronha were found and refused by the distance and name rules; Taman Negara matched parks in Borneo."""
    def setUp(self):
        self._g, self._w, self._s = bm.get, bm.wikidata, bm.time.sleep
        bm.time.sleep = lambda *_: None; bm.wikidata = lambda e: (None, None)

    def tearDown(self): bm.get, bm.wikidata, bm.time.sleep = self._g, self._w, self._s

    def _find(self, e, answers):
        import urllib.parse; urls = []
        def get(url, *a, **k):
            urls.append(url); q = urllib.parse.unquote(url.split('&q=')[1].split('&')[0])
            return json.dumps(answers.get(q, []))
        bm.get = get
        return bm.from_osm(e, None), urls

    def test_a_local_name_from_wikidata_is_searched_and_matched(self):   # #1617
        e = {'name': 'Iron Gates Natural Park', 'country': 'RO', 'lat': 44.6, 'lon': 22.3}
        bm.OTHER[:] = ['Parcul Natural Portile de Fier']
        try: self.assertIn(('Parcul Natural Portile de Fier', True), bm.osm_queries(e, bm.OTHER))
        finally: del bm.OTHER[:]
        ent = {'claims': {'P1705': [{'mainsnak': {'datavalue': {'value': {'text': 'Parcul Natural Portile de Fier'}}}}]}, 'aliases': {'en': [{'value': 'Djerdap'}]}}
        self.assertEqual(bm.other_names(ent), ['Parcul Natural Portile de Fier', 'Djerdap'])

    def test_the_short_name_is_tried_when_the_full_name_finds_nothing(self):
        e = {'id': 'x', 'name': 'Nyungwe Forest National Park', 'lat': -2.5, 'lon': 29.2, 'country': '646'}
        res, urls = self._find(e, {'Nyungwe, Rwanda': [{'name': 'Nyungwe National Park', 'lat': '-2.5', 'lon': '29.2', 'category': 'boundary', 'type': 'national_park', 'geojson': poly(29.0, -2.7, 29.4, -2.3)}]})
        self.assertTrue(res[0]); self.assertEqual(len(urls), 2); self.assertIn('Nyungwe%2C%20Rwanda', urls[1])

    def test_a_big_park_whose_centre_is_far_from_the_point_is_accepted_when_the_point_is_inside_it(self):
        e = {'id': 'x', 'name': 'Defensores del Chaco National Park', 'lat': -20.0, 'lon': -60.0, 'country': '600'}
        res, _ = self._find(e, {'Defensores del Chaco National Park, Paraguay': [{'name': 'Parque Nacional Defensores del Chaco', 'lat': '-20.9', 'lon': '-60.0', 'category': 'leisure', 'type': 'nature_reserve', 'geojson': poly(-61.0, -21.8, -59.0, -19.9)}]})
        self.assertTrue(res[0])

    def test_a_translated_name_is_accepted_only_when_two_words_agree_and_the_point_is_inside(self):
        e = {'id': 'x', 'name': 'Fernando de Noronha Archipelago', 'lat': -3.85, 'lon': -32.42, 'country': '076'}
        good = {'name': 'Parque Nacional Marinho de Fernando de Noronha', 'lat': '-3.85', 'lon': '-32.4', 'category': 'leisure', 'type': 'nature_reserve', 'geojson': poly(-32.5, -3.9, -32.3, -3.8)}
        self.assertTrue(self._find(e, {'Fernando de Noronha Archipelago, Brazil': [good]})[0][0])
        other = dict(good, name='Parque Marinho do Atol', geojson=poly(-32.5, -3.9, -32.3, -3.8))
        self.assertFalse(self._find(e, {'Fernando de Noronha Archipelago, Brazil': [other]})[0][0])

    def test_a_park_of_the_same_name_a_thousand_km_away_is_not_taken(self):
        e = {'id': 'x', 'name': 'Taman Negara National Park', 'lat': 4.7, 'lon': 102.4, 'country': '458'}
        far = {'name': 'Taman Negara Bako', 'lat': '1.7', 'lon': '110.4', 'category': 'boundary', 'type': 'national_park', 'geojson': poly(110.3, 1.6, 110.5, 1.8)}
        self.assertFalse(self._find(e, {'Taman Negara National Park, Malaysia': [far], 'Taman Negara': [far]})[0][0])

    def test_the_last_query_is_limited_to_a_box_around_the_point(self):
        e = {'id': 'x', 'name': 'Nyungwe Forest National Park', 'lat': -2.5, 'lon': 29.2, 'country': '646'}
        _, urls = self._find(e, {}); self.assertNotIn('bounded=1', urls[0]); self.assertNotIn('bounded=1', urls[1]); self.assertIn('bounded=1&viewbox=27.7000,-1.0000,30.7000,-4.0000', urls[2])


class SetAsideTests(unittest.TestCase):
    """#1617: a new outline whose place point lies more than 5 km outside it is not kept; the others are."""
    def setUp(self): self._p, self._o = bm.places, bm.outline_for
    def tearDown(self): bm.places, bm.outline_for = self._p, self._o
    def test_far_point_is_set_aside(self):
        ring = [c for xy in RING for c in xy]
        es = [{'id': 'xnear', 'name': 'Near', 'lat': 0.05, 'lon': 0.05}, {'id': 'xfar', 'name': 'Far', 'lat': 1.0, 'lon': 1.0}]
        with tempfile.TemporaryDirectory() as root:
            for e in es: put(root, 'data/places/%s.json' % e['id'], e)
            bm.places = lambda r=None: es; bm.outline_for = lambda e: ([ring], 'osm', None)
            got, missing = bm.run(root=root, now=NOW, area=lambda e: None)
            self.assertEqual((got, [e['id'] for e in missing]), (1, ['xfar']))
            self.assertTrue(os.path.exists(os.path.join(root, 'data/outlines/xnear.json')))
            self.assertFalse(os.path.exists(os.path.join(root, 'data/outlines/xfar.json')))
            self.assertTrue(orc.OutlineRecords(root).is_missing('xfar'))

    def test_a_piece_of_a_much_larger_place_is_set_aside(self):
        ring = [c for xy in RING for c in xy]   # about 124 km2
        es = [{'id': 'xsmall', 'name': 'S', 'lat': 0.05, 'lon': 0.05}]
        with tempfile.TemporaryDirectory() as root:
            put(root, 'data/places/xsmall.json', es[0])
            bm.places = lambda r=None: es; bm.outline_for = lambda e: ([ring], 'osm', None)
            got, missing = bm.run(root=root, now=NOW, area=lambda e: 5000.0)
            self.assertEqual((got, [e['id'] for e in missing]), (0, ['xsmall']))

    def test_a_tiny_outline_of_a_large_place_with_no_area_is_set_aside(self):
        ring = [c / 10 for xy in RING for c in xy]   # about 1 km2
        for level, kept in ((None, 0), ('local', 1)):
            e = {'id': 'xtiny', 'name': 'T', 'lat': 0.005, 'lon': 0.005, 'level': level}
            with tempfile.TemporaryDirectory() as root:
                put(root, 'data/places/xtiny.json', e)
                bm.places = lambda r=None: [e]; bm.outline_for = lambda x: ([ring], 'osm', None)
                self.assertEqual(bm.run(root=root, now=NOW, area=lambda x: None)[0], kept)


class PackTests(unittest.TestCase):
    def test_a_repeated_ring_is_stored_once(self):
        # #1845: one shape stored twice cancels itself in the inside test
        self.assertEqual(len(bm.pack([RING, list(RING), [(5.0, 5.0), (5.0, 5.1), (5.1, 5.1), (5.1, 5.0), (5.0, 5.0)]])), 2)


class WorldHeritageIdTests(unittest.TestCase):
    """#1873: a World Heritage site is found in OpenStreetMap by its UNESCO id (ref:whc) when the name search misses it."""
    def setUp(self): self._g, self._p, self._s = bm.get, bm.from_pin, bm.time.sleep; bm.time.sleep = lambda x: None
    def tearDown(self): bm.get, bm.from_pin, bm.time.sleep = self._g, self._p, self._s
    def test_every_polygon_found_joins_one_outline(self):
        seen = []
        bm.get = lambda u: (seen.append(u) or json.dumps({'elements': [{'type': 'relation', 'id': 11}, {'type': 'way', 'id': 22}]}))
        bm.from_pin = lambda ref: ([RING], 'https://nominatim.openstreetmap.org/ui/details.html?osmtype=%s&osmid=%s' % (ref[0], ref[1:]))
        rings, page = bm.from_whc(['1133'])
        self.assertEqual(len(rings), 2); self.assertIn('osmid=11', page); self.assertIn('overpass-api.de', seen[0]); self.assertIn('ref%3Awhc', seen[0])
    def test_a_site_with_no_object_has_no_outline(self):
        bm.get = lambda u: json.dumps({'elements': []}); self.assertEqual(bm.from_whc(['9']), (None, None))
    def test_a_failed_query_is_no_outline_not_a_crash(self):
        def boom(u): raise OSError('busy')
        bm.get = boom; del bm.WHY[:]; self.assertEqual(bm.from_whc(['9']), (None, None)); self.assertTrue(any('overpass 9' in w for w in bm.WHY))
    def test_the_unesco_id_is_read_from_the_wikidata_item(self):
        j = {'entities': {'Q1': {'claims': {'P757': [{'mainsnak': {'datavalue': {'value': '1133'}}}], 'P3896': []}, 'labels': {}, 'aliases': {}}}}
        bm.get = lambda u: json.dumps(j)
        q, shape = bm.wikidata({'sources': [{'url': 'https://en.wikipedia.org/wiki/Some_Site', 'title': 'Some Site'}]})
        self.assertEqual((q, shape, bm.WHC), ('Q1', None, ['1133']))


class Parts(unittest.TestCase):
    def hit(self, name, kind='boundary'):
        return {'name': name, 'category': kind, 'osm_type': 'relation', 'osm_id': 1, 'geojson': {'type': 'Polygon', 'coordinates': [[[0, 0], [1, 0], [1, 1], [0, 0]]]}}

    def run_(self, spec, found):
        def get(url): return json.dumps([x for n, x in found.items() if urllib.parse.quote(n) in url])
        del bm.WHY[:]
        with mock.patch.object(bm, 'get', get), mock.patch.object(bm.time, 'sleep', lambda s: None):
            return bm.from_parts({'id': 'xp'}, spec, country='')

    def test_all_parts_join(self):
        rings, page = self.run_('Alpha Park|Gone=Beta Park', {'Alpha Park': self.hit('Alpha Park'), 'Beta Park': self.hit('Beta Park')})
        self.assertEqual(len(rings), 2); self.assertTrue(page)

    def test_a_missing_part_or_an_office_gives_nothing(self):
        self.assertEqual(self.run_('Alpha Park|Beta Park', {'Alpha Park': self.hit('Alpha Park')}), (None, None))
        self.assertEqual(self.run_('Alpha Park', {'Alpha Park': self.hit('Alpha Park', 'office')}), (None, None))


if __name__ == '__main__': unittest.main()
