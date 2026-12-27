"""The boundary picture trial (owner, 28 Dec 2026): only photos inside the outline, and never a live run."""
import contextlib, io, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'jobs')); sys.path.insert(0, os.path.join(ROOT, 'lib'))
import place_sources as ps, placepictures as pj

SQUARE = [[0, 0, 1, 0, 1, 1, 0, 1, 0, 0]]

class Trial(unittest.TestCase):
    def test_only_files_inside_the_outline(self):
        old = ps.wm.get
        ps.wm.get = lambda url, **k: {'query': {'geosearch': [{'title': 'File:In a.jpg', 'lat': 0.5, 'lon': 0.5}, {'title': 'File:Out.jpg', 'lat': 2, 'lon': 2}]}}
        try: self.assertEqual([f for f, _ in ps.inside_files(0.5, 0.5, SQUARE)], ['In_a.jpg'])
        finally: ps.wm.get = old

    def test_centres_stay_inside(self):
        c = ps.boundary_centres(0.5, 0.5, SQUARE)
        self.assertEqual(len(c), ps.BOUNDARY_CENTRES)
        self.assertTrue(all(0 <= la <= 1 and 0 <= lo <= 1 for la, lo in c))

    def test_refuses_a_live_run(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): self.assertEqual(pj.main(['--strategy', 'boundary']), 1)
        self.assertIn('only with --dry', out.getvalue())

    def test_not_part_of_a_normal_run(self):
        self.assertNotIn('boundary', [s[0] for s in pj.STRATEGIES])

if __name__ == '__main__': unittest.main()
