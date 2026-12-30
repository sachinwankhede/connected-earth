#!/usr/bin/env python3
"""A refused hold does not fail the job: the outline run keeps what it found (the Amazon, 23 Dec)."""
import os, sys, unittest
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import updateplaces


class T(unittest.TestCase):
    def test_exit_code(self):
        res = lambda op: [{'kind': 'place', 'op': op, 'status': 'refused', 'id': 'x'}]
        for op, code in (('hold', 0), ('update', 1)):
            with mock.patch.object(updateplaces, 'run', return_value=res(op)):
                self.assertEqual(updateplaces.main(['--changes', '[{"id": "x", "hold": "unsupported"}]', '--dry']), code, op)


class Failed(unittest.TestCase):   # #2476
    def test_only_an_answered_empty_search_shows_a_species_absent(self):
        import regenerate, species, place_inputs
        tax = {s: {'rank': 'SPECIES', 'key': k} for k, s in enumerate(('failed', 'found', 'empty'), 1)}
        answers = {1: None, 2: {'count': 3, 'results': [{'key': 9}]}, 3: {'count': 0, 'results': []}}
        with mock.patch.object(species, 'table', return_value={}), mock.patch.object(species, 'taxonomy_of', return_value=tax), mock.patch.object(place_inputs, 'PlaceInputs') as pi, \
             mock.patch.object(place_inputs, 'species_of', return_value=['failed', 'found', 'empty', 'genus']), mock.patch.object(regenerate, '_sp_rows'), mock.patch.object(regenerate, 'search_shape', return_value=('W', 'outline')):
            pi.return_value.recs = {}
            got = regenerate.not_shown_absent({'id': 'p'}, [[]], '.', lambda u: answers[int(u.split('taxonKey=')[1].split('&')[0])])
        self.assertEqual(got, {'failed', 'found'})


if __name__ == '__main__': unittest.main()
