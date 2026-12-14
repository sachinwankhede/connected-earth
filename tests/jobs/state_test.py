#!/usr/bin/env python3
"""build/state.py (docs/ADD-PLACE.md): the park list of a state as candidates for the place writer. It creates nothing; it drops what the writer would call an existing place or a duplicate."""
import json, os, sys, unittest
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib', 'tests/jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import state as S, places_test as PT


def park(name, lat, lon): return dict(id='x', name=name, short=name[:20], states=['Illinois'], kind='Forest', lat=lat, lon=lon, radius=4.0)


class Candidates(PT.Base):
    def run_c(self, parks, top):
        with mock.patch.object(S, 'seed', return_value=parks): return S.candidates('IL', top, self.d)

    def test_an_existing_park_is_left_out_and_the_list_is_cut_to_top(self):
        parks = [park('Park One Trail', 41.01, -90.0), park('Alpha Bend State Park', 10.0, 10.0), park('Beta Ridge State Park', 20.0, 20.0), park('Gamma Hollow State Park', 30.0, 30.0)]
        out = self.run_c(parks, 2)
        self.assertEqual([c['name'] for c in out], ['Alpha Bend State Park', 'Beta Ridge State Park'])   # Park One Trail is p1's place (same distinctive name within 8 km)
        self.assertEqual(set(out[0]), {'name', 'state', 'lat', 'lon', 'kind', 'radius', 'pinsrc'}); self.assertEqual(out[0]['state'], 'IL')

    def test_nothing_is_written(self):
        before = sorted(os.listdir(os.path.join(self.d, 'data', 'places')))
        self.run_c([park('Alpha Bend State Park', 10.0, 10.0)], 5)
        self.assertEqual(sorted(os.listdir(os.path.join(self.d, 'data', 'places'))), before)

    def test_an_unknown_state_stops_main(self):
        with self.assertRaises(SystemExit): S.main(['ZZ'])


class Query(unittest.TestCase):
    def test_a_pad_us_error_answer_is_asked_again_not_read_as_empty(self):
        import io
        answers = [{'error': {'code': 429, 'message': 'Too many requests'}}, {'features': [1]}]
        with mock.patch.object(S.fetch, 'urlopen', side_effect=lambda *a, **k: io.StringIO(json.dumps(answers.pop(0)))), mock.patch('time.sleep'):
            self.assertEqual(S.get({'where': 'x'}), {'features': [1]})

    def test_a_query_that_keeps_failing_raises(self):
        with mock.patch.object(S.fetch, 'urlopen', side_effect=OSError('down')), mock.patch('time.sleep'):
            with self.assertRaises(OSError): S.get({'where': 'x'})

    def test_a_state_with_no_rows_is_a_failure(self):
        with mock.patch.object(S, 'get', return_value={'features': []}):
            with self.assertRaises(RuntimeError): S.seed('IL', 5)


if __name__ == '__main__': unittest.main()
