#!/usr/bin/env python3
"""lib/creation_ledger.py (#2030): one file per refused candidate; the old combined file is read until the first commit moves it."""
import datetime, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'lib'))
import creation_ledger as cl

DAY = datetime.date(2026, 12, 21); STEPS = {'picture': {'result': 'missing', 'detail': 'none'}}


class PerCandidate(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp()

    def test_each_refusal_is_its_own_file_and_only_changed_ones_are_rewritten(self):
        w = cl.Ledger('species', self.d); w.record('Acropora abrotanoides', STEPS, 'picture', now=DAY); w.record('Canis latrans', STEPS, 'picture', now=DAY); w.commit()
        a = cl.entry_path(self.d, 'species', 'Acropora abrotanoides'); b = cl.entry_path(self.d, 'species', 'Canis latrans')
        self.assertTrue(os.path.exists(a) and os.path.exists(b)); self.assertNotEqual(a, b); self.assertEqual(json.load(open(a))['key'], 'Acropora abrotanoides')
        before = os.stat(b).st_mtime_ns; w2 = cl.Ledger('species', self.d); w2.record('Acropora abrotanoides', STEPS, 'picture', now=DAY); w2.commit()
        self.assertEqual(os.stat(b).st_mtime_ns, before); self.assertEqual(cl.Ledger('species', self.d).get('Acropora abrotanoides')['attempts'], 2)
        w3 = cl.Ledger('species', self.d); w3.clear('Canis latrans'); w3.commit()
        self.assertFalse(os.path.exists(b)); self.assertEqual(sorted(cl.Ledger('species', self.d).rows), ['Acropora abrotanoides'])

    def test_the_old_combined_file_is_read_and_the_first_commit_moves_it(self):
        os.makedirs(os.path.join(self.d, 'data', 'ledger')); old = {'Canis latrans': {'steps': STEPS, 'reason': 'picture', 'tried': '2026-12-01', 'hold_until': '2027-01-01', 'attempts': 1}}
        json.dump(old, open(os.path.join(self.d, 'data', 'ledger', 'species.json'), 'w'))
        w = cl.Ledger('species', self.d); self.assertEqual(w.rows, old); w.commit()
        self.assertFalse(os.path.exists(os.path.join(self.d, 'data', 'ledger', 'species.json'))); self.assertEqual(cl.read_all(self.d, 'species'), old)


if __name__ == '__main__': unittest.main()
