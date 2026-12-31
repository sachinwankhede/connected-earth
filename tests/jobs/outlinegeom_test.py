#!/usr/bin/env python3
"""lib/outlinegeom.py and jobs/draft.py search_area (rule 1, #1326): the outline widened by the margin, and the circle when there is no usable outline.
The widening needs the shapely package; without it those tests are skipped and the fallback test still runs (the job-scripts check does not install it)."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import outlinegeom as G

SQUARE = [[-100.0, 40.0, -99.99, 40.0, -99.99, 40.01, -100.0, 40.01, -100.0, 40.0]]   # about 0.85 km by 1.1 km


def bbox(w):
    nums = [float(x) for pair in w[w.index('(') :].replace('(', ' ').replace(')', ' ').split(',') for x in pair.split()]
    xs, ys = nums[0::2], nums[1::2]; return min(xs), min(ys), max(xs), max(ys)


@unittest.skipIf(G.Polygon is None, 'shapely is not installed')
class Widen(unittest.TestCase):
    def test_the_margin_widens_the_outline_by_about_that_many_km(self):
        x0, y0, x1, y1 = bbox(G.search_wkt(SQUARE, 0))
        X0, Y0, X1, Y1 = bbox(G.search_wkt(SQUARE, 2.0))
        self.assertAlmostEqual((y0 - Y0) * 110.57, 2.0, delta=0.15)
        self.assertGreater(X1 - X0, x1 - x0)

    def test_no_ring_or_a_ring_too_short_is_none(self):
        self.assertIsNone(G.search_wkt([])); self.assertIsNone(G.search_wkt(None)); self.assertIsNone(G.search_wkt([[1, 2, 3, 4]]))

    def test_a_result_too_long_for_a_request_is_none(self):
        self.assertIsNone(G.search_wkt(SQUARE, 2.0, max_chars=20))

    def test_the_request_url_stays_under_the_gbif_limit_for_a_detailed_outline(self):
        import math, random, urllib.parse
        random.seed(1); r = []
        for i in range(4000):
            a = 2 * math.pi * i / 4000; d = 0.4 + random.uniform(-0.03, 0.03); r += [-123.7 + d * math.cos(a), 47.8 + d * math.sin(a)]
        r += r[:2]; w = G.search_wkt([r], 2.0)
        self.assertTrue(w); url = 'https://api.gbif.org/v1/occurrence/search?limit=0&hasCoordinate=true&occurrenceStatus=PRESENT&taxonKey=359&geometry=%s&facet=speciesKey&facetLimit=20' % urllib.parse.quote(w)
        self.assertLess(len(url), 3600)   # GBIF answers 400 to a URL over about 3,700 characters (measured 7 Dec; Olympic National Park returned no species)

    def test_too_many_parts_to_send_searches_the_largest_ones_not_a_circle(self):
        def square(x, size): return [x, 40.0, x + size, 40.0, x + size, 40.0 + size, x, 40.0 + size, x, 40.0]
        rings = [square(-100.0, 0.5)] + [square(-98.0 + i * 0.1, 0.01) for i in range(60)]
        w = G.search_wkt(rings, 0.1, max_chars=600)
        self.assertTrue(w)
        x0, _, _, _ = bbox(w); self.assertAlmostEqual(x0, -100.0, delta=0.05)   # the big part is in

    def test_a_ring_that_crosses_itself_is_repaired_not_refused(self):
        bow = [[-100.0, 40.0, -99.99, 40.01, -99.99, 40.0, -100.0, 40.01, -100.0, 40.0]]
        self.assertTrue((G.search_wkt(bow, 2.0) or '').startswith(('POLYGON', 'MULTIPOLYGON')))

    def test_a_sliver_ring_that_rounds_to_too_few_points_is_dropped(self):   # GBIF answers 400 "too few distinct points" to it (Buffalo Gap, 11 Dec)
        w = 'MULTIPOLYGON (((-100.0 40.0, -99.99 40.0, -99.99 40.01, -100.0 40.0)), ((-99.0 40.0, -99.0 40.0, -99.0 40.0, -99.0 40.0)))'
        c = G._clean(w)
        self.assertEqual(c.count('('), c.count(')')); self.assertTrue(c.startswith('POLYGON'))
        self.assertIsNone(G._clean('POLYGON ((-99.0 40.0, -99.0 40.0, -99.0 40.0, -99.0 40.0))'))


class Fallback(unittest.TestCase):
    def test_a_park_with_no_outline_uses_the_circle(self):
        import draft
        self.assertEqual(draft.search_area({'id': 'x', 'lat': 40, 'lon': -100, 'radius': 6}), (None, 'circle'))
        self.assertEqual(draft.search_area({'id': 'x', 'outline': [], 'radius': 6}), (None, 'circle'))

    @unittest.skipIf(G.Polygon is None, 'shapely is not installed')
    def test_a_park_with_an_outline_uses_it(self):
        import draft
        w, how = draft.search_area({'id': 'x', 'outline': SQUARE, 'radius': 6})
        self.assertEqual(how, 'outline'); self.assertTrue(w.startswith('POLYGON'))


class LargeRegion(unittest.TestCase):
    def test_a_very_large_region_still_gets_an_outline_search(self):   # the Amazon (23 Dec) fell back to a 6 km circle
        import math, outlinegeom
        if outlinegeom.Polygon is None: self.skipTest('no shapely')
        ring = []
        for k in range(1500):
            a = 2 * math.pi * k / 1500; r = 10 + 0.4 * math.sin(a * 60)   # a ragged edge about 2,000 km across
            ring += [-60 + r * math.cos(a), -5 + r * math.sin(a)]
        ring += ring[:2]
        w = outlinegeom.search_wkt([ring])
        self.assertIsNotNone(w); self.assertLessEqual(len(outlinegeom._quote(w)), 3200)


@unittest.skipIf(G.Polygon is None, 'shapely is not installed')
class DateLine(unittest.TestCase):   # Wrangel, 30 Dec: GBIF refuses a shape that passes 180 degrees
    def test_the_margin_is_cut_at_180(self):
        rings = [[179.9, 70.8, 180.0, 70.8, 180.0, 71.0, 179.9, 71.0, 179.9, 70.8], [-180.0, 70.8, -179.9, 70.8, -179.9, 71.0, -180.0, 71.0, -180.0, 70.8]]
        x0, _, x1, _ = bbox(G.search_wkt(rings, 2.0))
        self.assertGreaterEqual(x0, -180.0); self.assertLessEqual(x1, 180.0)


if __name__ == '__main__': unittest.main()
