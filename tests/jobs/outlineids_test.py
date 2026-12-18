import os, sys, unittest
sys.path[:0] = [os.path.join(os.path.dirname(__file__), '..', '..', d) for d in ('jobs', 'lib', 'build')]
import outlineids as oi


class Report(unittest.TestCase):
    def test_report_counts(self):
        out = {'padus': [{'id': 'a', 'unit': 'A', 'rows': 2}, {'id': 'b', 'unit': 'B', 'rows': 0}, {'id': 'c', 'unit': 'C', 'rows': None}],
               'other': [{'id': 'd', 'stored': 'osm', 'found': 'osm', 'page': 'https://x', 'same_size': True}, {'id': 'e', 'stored': 'osm', 'found': None, 'page': None, 'same_size': False}]}
        r = oi.report(out)
        self.assertIn('3 asked, 1 with 1 or more rows, 1 with none, 1 no answer', r)
        self.assertIn('2 asked, 1 found an outline with a page, 1 the same size as stored, 1 found nothing', r)

    def test_npoints(self):
        self.assertEqual(oi.npoints([[0, 0, 1, 1], [2, 2]]), 3); self.assertEqual(oi.npoints(None), 0)


if __name__ == '__main__': unittest.main()
