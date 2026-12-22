import os, sys, tempfile, unittest
sys.path[:0] = [os.path.join(os.path.dirname(__file__), '..', '..', d) for d in ('jobs', 'lib', 'build')]
import outlineids as oi, outline_records as orc


class Report(unittest.TestCase):
    def test_report_counts(self):
        out = {'padus': [{'id': 'a', 'unit': 'A', 'rows': 2}, {'id': 'b', 'unit': 'B', 'rows': 0}, {'id': 'c', 'unit': 'C', 'rows': None}],
               'other': [{'id': 'd', 'stored': 'osm', 'found': 'osm', 'page': 'https://x', 'same_size': True}, {'id': 'e', 'stored': 'osm', 'found': None, 'page': None, 'same_size': False}]}
        r = oi.report(out)
        self.assertIn('3 asked, 1 with 1 or more rows, 1 with none, 1 no answer', r)
        self.assertIn('2 asked, 1 found an outline with a page, 1 the same size as stored, 1 found nothing', r)

    def test_npoints(self):
        self.assertEqual(oi.npoints([[0, 0, 1, 1], [2, 2]]), 3); self.assertEqual(oi.npoints(None), 0)


class Backfill(unittest.TestCase):
    def tree(self):
        import json, tempfile
        d = tempfile.mkdtemp()
        for p in ('data/outlines', 'data/places'): os.makedirs(os.path.join(d, p))
        recs = {}
        for pid, src in (('aa', 'osm'), ('bb', 'osm'), ('cc', 'wikidata')):
            json.dump({'n': pid, 'r': [[0, 0, 1, 1, 2, 2]], 's': src}, open(os.path.join(d, 'data/outlines', pid + '.json'), 'w'))
            json.dump({'id': pid, 'name': pid.upper(), 'lat': 1.0, 'lon': 2.0, 'park': True}, open(os.path.join(d, 'data/places', pid + '.json'), 'w'))
            recs[pid] = {'source': src, 'licence': 'x', 'built': '2026-01-01', 'checkedAt': '2026-01-01'}
        for pid, r in recs.items():
            os.makedirs(os.path.join(d, 'data/outline-records', pid[:2]), exist_ok=True); json.dump(r, open(os.path.join(d, 'data/outline-records', pid[:2], pid + '.json'), 'w'))
        return d

    def test_stores_same_and_lists_different(self):
        import json
        d = self.tree()
        def finder(pl):
            if pl['id'] == 'aa': return [[0, 0, 1, 1, 2, 2]], 'osm', 'https://nominatim.openstreetmap.org/ui/details.html?osmtype=R&osmid=77'
            if pl['id'] == 'bb': return [[0, 0, 1, 1]], 'osm', 'https://nominatim.openstreetmap.org/ui/details.html?osmtype=W&osmid=5'
            return None, None, None
        st, di, no = oi.backfill(d, finder, '2026-12-18', dry=False)
        self.assertEqual((st, [x['id'] for x in di], no), (['aa'], ['bb'], ['cc']))
        recs = orc.read_all(d)
        self.assertEqual(recs['aa']['oid'], 'R77'); self.assertNotIn('oid', recs['bb'])
        self.assertIn('bb', json.load(open(os.path.join(d, 'data/audit/outline_recheck.json'))))

    def test_refetch_clears_only_listed(self):
        import json
        d = self.tree(); os.makedirs(os.path.join(d, 'data/audit')); json.dump({'aa': {'id': 'aa'}}, open(os.path.join(d, 'data/audit/outline_recheck.json'), 'w'))
        self.assertEqual(oi.refetch(d, ['aa', 'bb']), ['aa'])
        self.assertFalse(os.path.exists(os.path.join(d, 'data/outlines/aa.json'))); self.assertTrue(os.path.exists(os.path.join(d, 'data/outlines/bb.json')))
        recs = orc.read_all(d); self.assertNotIn('aa', recs); self.assertIn('bb', recs)
        self.assertFalse(os.path.exists(os.path.join(d, 'data/audit/outline_recheck.json')))

    def test_a_ring_stored_twice_is_removed_and_the_point_is_inside_again(self):
        # #1845: PAD-US returned one unit as several rows with the same shape; two identical rings cancelled in the old even-odd inside test
        import json, outline_check
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data/outlines'))
        sq = [0, 0, 0, 2, 2, 2, 2, 0, 0, 0]; hole = [0.5, 0.5, 0.5, 1, 1, 1, 1, 0.5, 0.5, 0.5]
        json.dump({'n': 'A', 'r': [sq, sq, hole]}, open(os.path.join(d, 'data/outlines/a.json'), 'w')); json.dump({'n': 'B', 'r': [sq]}, open(os.path.join(d, 'data/outlines/b.json'), 'w'))
        self.assertTrue(outline_check.inside(1.5, 1.5, [sq, sq]))   # since #1911 a repeated ring no longer cancels
        self.assertEqual(oi.dedupe(d, dry=True), {'a': 1}); self.assertEqual(len(json.load(open(os.path.join(d, 'data/outlines/a.json')))['r']), 3)   # a dry run changes nothing
        self.assertEqual(oi.dedupe(d, dry=False), {'a': 1})
        r = json.load(open(os.path.join(d, 'data/outlines/a.json')))['r']; self.assertEqual(r, [sq, hole])   # the hole (a different ring) stays
        self.assertTrue(outline_check.inside(1.5, 1.5, r)); self.assertEqual(oi.dedupe(d, dry=False), {})

    def test_oid_of(self):
        self.assertEqual(oi.oid_of('https://www.wikidata.org/wiki/Q9648'), 'Q9648'); self.assertIsNone(oi.oid_of('https://example.com'))


if __name__ == '__main__': unittest.main()
