import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'jobs', 'build')]
import sameplace as sp
import identity

PARK = {'lat': 41.45, 'lon': -71.35, 'stage': 'pilot'}
def answer(url):
    return {'query': {'redirects': [{'from': "Fisherman's", 'to': 'Marconi, California'}],
                      'pages': [{'title': 'Marconi, California', 'coordinates': [{'lat': 38.14, 'lon': -122.88}]}, {'title': 'Near Park', 'coordinates': [{'lat': 41.5, 'lon': -71.4}]},
                                {'title': 'Gone', 'missing': True}, {'title': 'Plain'}]}}

class SamePlace(unittest.TestCase):
    def test_a_name_alone_does_not_show_it(self):
        info = sp.pages(["Fisherman's", 'Near Park', 'Gone', 'Plain'], answer)
        self.assertIn('km away', sp.why_not(PARK, info["Fisherman's"]))
        self.assertEqual(sp.why_not(PARK, info['Near Park']), '')
        self.assertEqual(sp.why_not(PARK, info['Gone']), 'no such page')
        self.assertEqual(sp.why_not(PARK, info['Plain']), 'the article has no map point')

    def test_inside_a_large_outline_is_near(self):
        self.assertEqual(sp.km_from((60, 100), {'lat': 50, 'lon': 80}, {'r': [[70, 45, 120, 45, 120, 70, 70, 70]]}), 0)

    def test_report_lists_only_failures(self):
        use = {"Fisherman's": 'source and picture', 'Near Park': 'source'}
        out = identity.decide_places({'ri': (PARK, None, use)}, answer)
        self.assertEqual([b[0] for b in out['ri']], ["Fisherman's"])

    def test_title_of(self):
        self.assertEqual(sp.title_of('https://en.wikipedia.org/wiki/Fisherman%27s#x'), "Fisherman's")
        self.assertEqual(sp.title_of('https://www.gbif.org/'), '')

if __name__ == '__main__': unittest.main()
