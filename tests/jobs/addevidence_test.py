import os, sys, unittest
from unittest import mock
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', d))
import updateplaces as U, place_inputs

PAGE = 'https://en.wikipedia.org/wiki/Yellowstone_cutthroat_trout'


class Evidence(unittest.TestCase):
    def run_one(self, ev):
        w = mock.Mock(places={'a': {}}, tab={}); pi = mock.Mock()
        with mock.patch.object(place_inputs, 'species_of', return_value=['x']), mock.patch.object(place_inputs, 'PlaceInputs', return_value=pi): r = U.add_evidence('.', w, 'a', ev)
        return r, pi

    def test_a_page_for_a_species_in_the_place_is_recorded(self):
        r, pi = self.run_one({'x': PAGE}); self.assertEqual(r['status'], 'updated'); pi.add_area.assert_called_once_with('a', {'x': PAGE}); pi.commit.assert_called_once()

    def test_another_species_or_address_is_refused(self):
        for ev in ({'y': PAGE}, {'x': 'https://example.org/trout'}, {'x': 'search'}):
            r, pi = self.run_one(ev); self.assertEqual(r['status'], 'refused'); pi.add_area.assert_not_called()

    def test_the_line_is_accepted(self):
        self.assertTrue(U.parse('[{"id": "a", "evidence": {"x": "%s"}}]' % PAGE))


if __name__ == '__main__': unittest.main()
