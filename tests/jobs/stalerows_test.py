import os, sys, unittest
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import updatespecies as U

DISK = {}


class Rows:
    """Like the real writer: it reads the rows once, when it is made."""
    def __init__(self, *a): self.tab = {k: dict(v) for k, v in DISK.items()}
    def update(self, sid, changes, dry=False):
        self.tab[sid] = {**self.tab[sid], **changes}; DISK[sid] = dict(self.tab[sid]); return {'status': 'updated', 'id': sid}


class T(unittest.TestCase):
    def test_a_line_after_a_retaxonomy_keeps_the_taxonomy(self):
        DISK.clear(); DISK['a'] = {'latin': 'X y'}
        def retax(root, sid, dry, src=None):
            Rows().update(sid, {'tax': {'key': 1}}); return {'status': 'updated', 'id': sid}
        with mock.patch.object(U.R, 'Rows', Rows), mock.patch.object(U, 'retaxonomy', retax), mock.patch.object(U.creation_ledger, 'Ledger', lambda *a: None):
            U.run('.', [{'sid': 'a', 'set': {'latin': 'X z'}}, {'sid': 'a', 'retaxonomy': True}, {'sid': 'a', 'set': {'name': 'N'}}])
        self.assertEqual(DISK['a'], {'latin': 'X z', 'tax': {'key': 1}, 'name': 'N'})


if __name__ == '__main__':
    unittest.main()
