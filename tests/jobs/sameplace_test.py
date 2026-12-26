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
        self.assertIn('km away', sp.why_not(dict(PARK, name="Fisherman's"), info["Fisherman's"], asked="Fisherman's"))
        self.assertEqual(sp.why_not(dict(PARK, name='Pine Park'), info["Fisherman's"], asked='Marconi, California'), '')   # an article that is not taken for the place
        self.assertEqual(sp.why_not(PARK, info['Near Park']), '')
        self.assertEqual(sp.why_not(PARK, info['Gone']), 'no such page')
        self.assertEqual(sp.why_not(PARK, info['Plain']), '')

    def test_inside_a_large_outline_is_near(self):
        self.assertEqual(sp.km_from((60, 100), {'lat': 50, 'lon': 80}, {'r': [[70, 45, 120, 45, 120, 70, 70, 70]]}), 0)

    def test_report_lists_only_failures(self):
        use = {"Fisherman's": 'source and picture', 'Near Park': 'source'}
        out = identity.decide_places({'ri': (dict(PARK, name="Fisherman's"), None, use)}, answer)
        self.assertEqual([b[0] for b in out['ri']], ["Fisherman's"])

    def test_the_picture_job_keeps_title_sources_off_a_wrong_page(self):
        import placepictures as pj, tempfile
        unit = {'id': 'ri', 'title': "Fisherman's", 'name': "Fisherman's", 'lat': 41.45, 'lon': -71.35}
        with tempfile.TemporaryDirectory() as d:
            refused = pj.not_this_place(d, [unit], answer)
        self.assertIn('ri', refused)
        yes = lambda w, u: True
        s = {n: a for n, f, a, days in pj.only_this_place([('commons', None, yes, 1), ('nearby', None, yes, 1)], refused)}
        self.assertFalse(s['commons'](None, unit)); self.assertTrue(s['nearby'](None, unit))

    def test_title_of(self):
        self.assertEqual(sp.title_of('https://en.wikipedia.org/wiki/Fisherman%27s#x'), "Fisherman's")
        self.assertEqual(sp.title_of('https://www.gbif.org/'), '')


class UpdateRefusesAnotherPlacesArticle(unittest.TestCase):   # #2380
    def test_only_newly_attached_pages_are_judged(self):
        import updateplaces as U
        class W: places = {'p': {'id': 'p', 'name': 'Honey Creek State Park', 'lat': 40.9, 'lon': -92.9, 'sources': []}}
        get = lambda url: {'query': {'pages': [{'title': 'Honey Creek State Park', 'coordinates': [{'lat': 36.6, 'lon': -94.8}]}]}}
        items = [{'id': 'p', 'set': {'sources': [{'url': 'https://en.wikipedia.org/wiki/Honey_Creek_State_Park'}]}}]
        self.assertIn('km away', U.wrong_pages('.', W, items, get)['p'])
        self.assertEqual(U.wrong_pages('.', W, [{'id': 'p', 'set': {'blurb': 'x'}}], get), {})


if __name__ == '__main__': unittest.main()
