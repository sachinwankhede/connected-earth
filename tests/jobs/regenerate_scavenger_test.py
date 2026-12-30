#!/usr/bin/env python3
"""An obligate scavenger's links are written as scavenged (D6)."""
import os, sys, unittest
from unittest import mock
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', d))
import regenerate as T, contracts


class Scavenged(unittest.TestCase):
    def test_only_eating_links_of_the_scavenger_are_marked(self):
        nodes = [{'id': 'buffalo', 'sp': 'b'}, {'id': 'lion', 'sp': 'l'}, {'id': 'vulture', 'sp': 'v'}]
        raw = [['buffalo', 'vulture'], ['buffalo', 'lion'], ['vulture', 'lion', 'd']]
        with mock.patch.object(contracts, 'obligate_scavenger', side_effect=lambda t: t == 'vulture'):
            got = T.scavenged(raw, nodes, {'v': 'vulture', 'l': 'lion'})
        self.assertEqual(got, [['buffalo', 'vulture', 's'], ['buffalo', 'lion'], ['vulture', 'lion', 'd']])


if __name__ == '__main__': unittest.main()
