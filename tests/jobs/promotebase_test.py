import os, sys, unittest
from unittest import mock
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', d))
import regenerate


class Base(unittest.TestCase):
    def run_one(self, out):
        w = mock.Mock(tab={})
        with mock.patch.object(regenerate, '_promoted', return_value=out), mock.patch.object(regenerate, 'base_nodes', return_value=([{'id': 'soil'}], [['soil', 'oak']])):
            return regenerate.promote(w, {'nodes': [{'id': 'oak'}], 'raw': []}, {})

    def test_a_place_moving_to_main_gets_the_base_nodes(self):
        got = self.run_one({'stage': 'main'})
        self.assertEqual([n['id'] for n in got['nodes']], ['oak', 'soil']); self.assertEqual(got['raw'], [['soil', 'oak']])

    def test_a_place_staying_in_pilot_does_not(self):
        self.assertEqual(self.run_one({}), {})


if __name__ == '__main__': unittest.main()
