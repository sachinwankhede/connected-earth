#!/usr/bin/env python3
"""jobs/updatespecies.py and jobs/deletespecies.py (#1214): many rows in one run, through the row writer. Update applies the lines that pass and reports the refused ones; delete is all or nothing."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib', 'tests/jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import rows_test as RT, updatespecies as U, deletespecies as D


class Base(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp(); RT.build(self.d)
    def exists(self, rel): return os.path.exists(os.path.join(self.d, rel))
    def read(self, rel): return json.load(open(os.path.join(self.d, rel)))


class Update(Base):
    def test_good_lines_apply_and_a_bad_line_is_reported_without_blocking_the_rest(self):
        res = U.run(self.d, [{'sid': 'canis-lupus', 'set': {'name': 'Grey wolf'}}, {'sid': 'canis-latrans', 'set': {'sid': 'other'}}, {'sid': 'nope', 'set': {'name': 'x'}}])
        self.assertEqual([r['status'] for r in res], ['updated', 'refused', 'refused'])
        self.assertEqual(self.read('data/species/rows/ca/canis-lupus.json')['name'], 'Grey wolf')
        self.assertEqual(self.read('data/species/rows/ca/canis-latrans.json')['sid'], 'canis-latrans')

    def test_dry_run_writes_nothing(self):
        U.run(self.d, [{'sid': 'canis-lupus', 'set': {'name': 'Grey wolf'}}], dry=True)
        self.assertEqual(self.read('data/species/rows/ca/canis-lupus.json')['name'], 'Gray wolf')

    def test_input_must_be_a_list_of_sid_and_set(self):
        for bad in ('{}', '[]', '[{"sid": "a"}]', '[{"sid": "a", "set": {}}]'):
            with self.assertRaises(ValueError): U.parse(bad)


class Delete(Base):
    def test_unused_rows_are_removed_and_a_merge_moves_the_nodes(self):
        res = D.run(self.d, [{'sid': 'canis-lupus', 'reason': 'not in any place'}, {'sid': 'canis-latrans', 'reason': 'same animal', 'replace_with': 'ss00-x'}])
        self.assertEqual([r['status'] for r in res], ['removed', 'merged'])
        self.assertFalse(self.exists('data/species/rows/ca/canis-lupus.json'))
        self.assertFalse(any(n['sp'] == 'canis-latrans' for n in self.read('data/places/p1.json')['nodes']))

    def test_all_or_nothing_one_refused_line_removes_nothing(self):
        res = D.run(self.d, [{'sid': 'canis-lupus', 'reason': 'unused'}, {'sid': 'canis-latrans', 'reason': 'still in a place'}])
        self.assertEqual([r['status'] for r in res], [res[0]['status'], 'refused'])
        self.assertTrue(self.exists('data/species/rows/ca/canis-lupus.json'))
        self.assertTrue(self.exists('data/species/rows/ca/canis-latrans.json'))

    def test_a_removal_needs_a_reason(self):
        self.assertEqual(D.run(self.d, [{'sid': 'canis-lupus'}])[0]['status'], 'refused')
        self.assertTrue(self.exists('data/species/rows/ca/canis-lupus.json'))

    def test_main_exit_codes(self):
        cwd = os.getcwd(); os.chdir(self.d)
        try:
            self.assertEqual(D.main(['--rows', '[{"sid": "canis-latrans", "reason": "x"}]']), 1)
            self.assertEqual(D.main(['--rows', '[{"sid": "canis-lupus", "reason": "x"}]', '--dry']), 0)
            self.assertEqual(U.main(['--changes', '[{"sid": "canis-lupus", "set": {"name": "Z"}}]']), 0)
            self.assertEqual(U.main(['--changes', 'not json']), 1)
        finally: os.chdir(cwd)


if __name__ == '__main__': unittest.main()
