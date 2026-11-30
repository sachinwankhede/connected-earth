#!/usr/bin/env python3
"""jobs/updateplaces.py and jobs/deleteplaces.py (#1214): many places in one run. Update applies the lines that pass and reports the refused ones; delete is all or nothing."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib', 'tests/jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import updateplaces as U, deleteplaces as D, rows_test as RT, places_test as PT


class Batch(PT.Base):
    def setUp(self):
        super().setUp(); RT.w(self.d, 'data/places/p2.json', PT.place('p2', imgwiki='Second Article')); self.pl = PT.P.Places(self.d)

    def test_update_applies_the_good_lines_and_reports_the_refused(self):
        res = U.run(self.d, [{'id': 'p1', 'set': {'blurb': 'b1'}}, {'id': 'p2', 'set': {'imgwiki': 'Park One Image'}}, {'id': 'ghost', 'set': {'blurb': 'x'}}])
        self.assertEqual([r['status'] for r in res], ['updated', 'refused', 'refused']); self.assertEqual(json.load(open(self.pl.path('p1')))['blurb'], 'b1')

    def test_update_input_must_be_a_list_of_id_and_set(self):
        for bad in ('{}', '[]', '[{"id": "p1"}]', '[{"set": {"a": 1}}]'):
            with self.assertRaises(ValueError): U.parse(bad)

    def test_delete_is_all_or_nothing(self):
        RT.w(self.d, 'data/journeys/j2.json', {'id': 'j2', 'ends': [{'eco': 'p2', 'node': 'n0'}]})
        res = D.run(self.d, [{'id': 'p1', 'reason': 'dup'}, {'id': 'p2', 'reason': 'dup'}])
        self.assertEqual([r['status'] for r in res], ['removed', 'kept']); self.assertTrue(self.exists('data/places/p1.json')); self.assertTrue(self.exists('data/places/p2.json'))   # the dry preflight only

    def test_delete_removes_every_line_when_all_pass(self):
        res = D.run(self.d, [{'id': 'p1', 'reason': 'dup'}, {'id': 'p2', 'reason': 'dup'}])
        self.assertEqual([r['status'] for r in res], ['removed', 'removed']); self.assertFalse(self.exists('data/places/p1.json')); self.assertFalse(self.exists('data/places/p2.json'))


if __name__ == '__main__': unittest.main()
