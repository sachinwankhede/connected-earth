"""World Heritage outlines from the Zenodo set (owner, 28 Dec 2026): matched by UNESCO id, or by name with the point inside."""
import json, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'jobs')); sys.path.insert(0, os.path.join(ROOT, 'lib'))
import bounds_more as bm, outline_records

def feature(props, x=0): return {'properties': props, 'geometry': {'type': 'Polygon', 'coordinates': [[[x, 0], [x + 1, 0], [x + 1, 1], [x, 1], [x, 0]]]}}

class Wh60(unittest.TestCase):
    def setUp(self):
        del bm._WH60[:]; bm._WH60.append([feature({'site_id': 7, 'name': 'Other Place'}, 10), feature({'site_id': 8, 'name': 'Laponian Area'})])
    def tearDown(self): del bm._WH60[:]; del bm.WHY[:]
    def test_by_id(self): self.assertEqual(bm.from_wh60({'name': 'x', 'lat': 0.5, 'lon': 10.5}, ['7'])[0][0][0], 10)
    def test_by_name_with_point_inside(self): self.assertTrue(bm.from_wh60({'name': 'Laponian Area', 'lat': 0.5, 'lon': 0.5}, []))
    def test_name_far_away_is_refused(self): self.assertIsNone(bm.from_wh60({'name': 'Laponian Area', 'lat': 40, 'lon': 40}, []))
    def test_licence_is_recorded(self): self.assertEqual(outline_records.SOURCES['wh60'][0], 'CC BY 4.0')

if __name__ == '__main__': unittest.main()
