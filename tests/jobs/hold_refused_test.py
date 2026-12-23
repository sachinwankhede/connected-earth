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


if __name__ == '__main__': unittest.main()
