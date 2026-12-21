#!/usr/bin/env python3
"""#977: the credit records of park outlines (lib/outline_records.py)."""
import json, os, sys, tempfile, unittest, datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'lib'))
import outline_records as orc

NOW = datetime.datetime(2026, 11, 16, 12, 0, tzinfo=datetime.timezone.utc)

INP = {'lat': 1.0, 'lon': 2.0, 'name': 'x'}


def outline(root, pid, **extra):
    os.makedirs(os.path.join(root, 'data', 'outlines'), exist_ok=True)
    with open(os.path.join(root, 'data', 'outlines', pid + '.json'), 'w') as f: json.dump(dict({'n': pid, 'r': [[0, 0, 1, 1]]}, **extra), f)


class RecordTests(unittest.TestCase):
    def setUp(self): self.root = tempfile.mkdtemp()

    def test_a_record_has_the_shared_shape_and_no_author_or_expiry(self):
        outline(self.root, 'akchilkat'); w = orc.OutlineRecords(self.root); w.record('akchilkat', 'padus', now=NOW, inputs=INP); w.commit()
        e = orc.OutlineRecords(self.root).recs['akchilkat']
        self.assertEqual(set(e), {'source', 'licence', 'licence link', 'built', 'checkedAt', 'inputs'})
        self.assertEqual((e['built'], e['checkedAt']), (NOW.isoformat(), NOW.isoformat())); self.assertEqual(orc.OutlineRecords(self.root).check(), [])

    def test_replacing_a_record_keeps_built_and_moves_checkedAt(self):
        outline(self.root, 'a1', s='osm'); w = orc.OutlineRecords(self.root); w.record('a1', 'osm', page='https://www.openstreetmap.org/relation/1', now=NOW); w.commit()
        later = NOW + datetime.timedelta(days=30); w = orc.OutlineRecords(self.root); w.record('a1', 'osm', now=later); e = w.recs['a1']
        self.assertEqual((e['built'], e['checkedAt']), (NOW.isoformat(), later.isoformat()))

    def test_drop_removes_file_and_record_and_lists_the_place_as_missing(self):   # #1004
        outline(self.root, 'bad1'); w = orc.OutlineRecords(self.root); w.record('bad1', 'padus', now=NOW); w.commit()
        w = orc.OutlineRecords(self.root); w.drop('bad1', now=NOW); w.commit()
        r = orc.OutlineRecords(self.root); self.assertFalse(r.has('bad1')); self.assertTrue(r.is_missing('bad1')); self.assertFalse(os.path.exists(os.path.join(self.root, 'data', 'outlines', 'bad1.json'))); self.assertEqual(r.check(), [])

    def test_an_outline_follows_a_point_that_moved_and_still_lies_inside_it(self):   # #1862
        os.makedirs(os.path.join(self.root, 'data', 'places'), exist_ok=True)
        def place(pid, lat, lon): json.dump({'id': pid, 'name': pid, 'lat': lat, 'lon': lon}, open(os.path.join(self.root, 'data', 'places', pid + '.json'), 'w'))
        for pid in ('in1', 'out1'): os.makedirs(os.path.join(self.root, 'data', 'outlines'), exist_ok=True); json.dump({'n': pid, 'r': [[0, 0, 4, 0, 4, 4, 0, 4, 0, 0]]}, open(os.path.join(self.root, 'data', 'outlines', pid + '.json'), 'w'))
        place('in1', 1.0, 1.0); place('out1', 1.0, 1.0)
        w = orc.OutlineRecords(self.root)
        for pid in ('in1', 'out1'): w.record(pid, 'padus', now=NOW, inputs={'lat': 1.0, 'lon': 1.0, 'name': pid})
        w.commit(); place('in1', 2.0, 2.0); place('out1', 9.0, 9.0)   # both moved: one still inside its outline, one now outside
        w = orc.OutlineRecords(self.root); self.assertEqual(sorted(p for p, _ in w.stale()), ['in1', 'out1'])
        self.assertEqual(w.follow_points(), ['in1']); w.commit()
        r = orc.OutlineRecords(self.root); self.assertEqual([p for p, _ in r.stale()], ['out1']); self.assertEqual(r.recs['in1']['inputs']['lat'], 2.0)

    def test_source_of_a_file_is_its_s_or_padus(self):
        self.assertEqual(orc.source_of({'n': 'x'}), 'padus'); self.assertEqual(orc.source_of({'s': 'wikidata'}), 'wikidata')

    def test_unknown_source_and_bad_id_are_refused(self):
        w = orc.OutlineRecords(self.root)
        with self.assertRaises(ValueError): w.record('a1', 'bing')
        with self.assertRaises(ValueError): w.record('Not An Id', 'osm')

    def test_a_place_with_a_record_cannot_be_missing_and_recording_clears_missing(self):
        w = orc.OutlineRecords(self.root); w.miss('p1', 'notyet'); self.assertTrue(w.is_missing('p1'))
        w.record('p1', 'padus', now=NOW); self.assertFalse(w.is_missing('p1'))
        with self.assertRaises(ValueError): w.miss('p1', 'notyet')

    def test_check_finds_each_kind_of_disagreement(self):
        outline(self.root, 'nofile_rec_missing'); outline(self.root, 'wrongsrc', s='osm'); outline(self.root, 'badlic')
        w = orc.OutlineRecords(self.root); w.record('ghost', 'padus', now=NOW); w.record('wrongsrc', 'padus', now=NOW); w.record('badlic', 'padus', now=NOW)
        w.recs['badlic']['licence'] = 'CC BY'; w.commit()
        errs = '\n'.join(orc.OutlineRecords(self.root).check())
        self.assertIn('ghost: has an outline record but', errs); self.assertIn('wrongsrc: record says padus but the file says osm', errs)
        self.assertIn('badlic: licence is not the one', errs); self.assertIn('nofile_rec_missing.json has no record', errs)

    def test_nothing_is_checked_before_the_record_file_exists(self):
        outline(self.root, 'a1'); self.assertEqual(orc.OutlineRecords(self.root).check(), [])


class Schema(unittest.TestCase):
    def test_every_source_with_a_licence_is_allowed_by_the_outline_schema(self):   # a RESOLVE outline failed validation in the job (14 Dec)
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'build', 'schemas', 'outline.schema.json')
        allowed = json.load(open(path))['properties']['s']['enum']
        self.assertEqual(sorted(set(orc.SOURCES) - {'padus'}), sorted(allowed))

class PerPlaceRecords(unittest.TestCase):   # #2026: one credit file per place, outside data/outlines (the app fetches those)
    def setUp(self): self.root = tempfile.mkdtemp()

    def test_a_commit_writes_one_file_per_place_and_only_the_changed_ones_again(self):
        for p in ('akchilkat', 'wyother'): outline(self.root, p)
        w = orc.OutlineRecords(self.root); w.record('akchilkat', 'padus', now=NOW, inputs=INP); w.record('wyother', 'padus', now=NOW, inputs=INP); w.commit()
        a = os.path.join(self.root, 'data', 'outline-records', 'ak', 'akchilkat.json'); b = os.path.join(self.root, 'data', 'outline-records', 'wy', 'wyother.json')
        self.assertTrue(os.path.exists(a) and os.path.exists(b)); self.assertFalse(os.path.exists(os.path.join(self.root, 'data', 'outline_records.json')))
        before = os.stat(b).st_mtime_ns; w2 = orc.OutlineRecords(self.root); w2.recs['akchilkat']['checkedAt'] = '2026-12-21T00:00:00+00:00'; w2.commit()
        self.assertEqual(os.stat(b).st_mtime_ns, before); self.assertEqual(orc.OutlineRecords(self.root).recs['akchilkat']['checkedAt'], '2026-12-21T00:00:00+00:00')
        w3 = orc.OutlineRecords(self.root); w3.drop('wyother'); w3.commit(); self.assertFalse(os.path.exists(b)); self.assertEqual(w3.check(), [])

    def test_the_old_combined_file_is_read_until_the_first_commit_moves_it(self):
        import json
        outline(self.root, 'akchilkat'); w = orc.OutlineRecords(self.root); w.record('akchilkat', 'padus', now=NOW, inputs=INP)
        os.makedirs(os.path.join(self.root, 'data'), exist_ok=True); json.dump(w.recs, open(os.path.join(self.root, 'data', 'outline_records.json'), 'w'))
        old = orc.read_all(self.root); self.assertEqual(list(old), ['akchilkat']); self.assertEqual(orc.OutlineRecords(self.root).check(), [])
        m = orc.OutlineRecords(self.root); m.commit()
        self.assertFalse(os.path.exists(os.path.join(self.root, 'data', 'outline_records.json'))); self.assertEqual(orc.read_all(self.root), old)


class Links(unittest.TestCase):
    def test_a_new_record_without_a_link_fails_and_an_old_one_does_not(self):   # owner 14 Dec, #1662
        root = tempfile.mkdtemp(); os.makedirs(os.path.join(root, 'data', 'outlines'))
        outline(root, 'a1', s='osm'); inp = {'lat': 1, 'lon': 2, 'name': 'A'}
        for day, bad in ((14, False), (15, True)):
            w = orc.OutlineRecords(root); w.recs = {}; w.record('a1', 'osm', now=datetime.datetime(2026, 12, day, tzinfo=datetime.timezone.utc), inputs=inp); w.commit()
            self.assertEqual(any('must link' in e for e in orc.OutlineRecords(root).check()), bad)

    def test_the_padus_link_names_the_unit(self):
        self.assertIn('Unit_Nm%3D%27O%27%27Brien+Forest%27', orc.padus_page("O'Brien Forest"))

if __name__ == '__main__': unittest.main()
