import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'jobs'))
import regenerate as T

TAB = {'deer': {'latin': 'Cervus elaphus', 'tl': 2}, 'wolf': {'latin': 'Canis lupus', 'tl': 3}, 'oak': {'latin': 'Quercus robur', 'tl': 1}, 'fox': {'latin': 'Vulpes vulpes', 'tl': 3}}
PLACE = {'nodes': [{'id': 'deer', 'sp': 'deer'}, {'id': 'wolf', 'sp': 'wolf'}, {'id': 'oak', 'sp': 'oak'}, {'id': 'fox', 'sp': 'fox'}], 'raw': [['oak', 'deer']]}


class CD(unittest.TestCase):
    def test_a_carnidiet_pair_between_two_nodes_the_place_has_becomes_a_cd_link(self):
        raw, ev = T.cd_links(PLACE, TAB, {'canis lupus': {'cervus elaphus'}})
        self.assertEqual(raw, [['deer', 'wolf']]); self.assertEqual(ev, {'deer>wolf': ['cd', 'Canis lupus', 'Cervus elaphus']})

    def test_a_link_the_place_has_a_prey_it_lacks_and_a_level_that_does_not_fit_add_nothing(self):
        p = dict(PLACE, raw=PLACE['raw'] + [['deer', 'wolf']])
        self.assertEqual(T.cd_links(p, TAB, {'canis lupus': {'cervus elaphus', 'lepus europaeus'}}), ([], {}))
        self.assertEqual(T.cd_links(PLACE, TAB, {'cervus elaphus': {'canis lupus'}}), ([], {}))   # a deer does not eat a wolf: the prey is above it
        self.assertEqual(T.cd_links(PLACE, TAB, {'canis lupus': {'vulpes vulpes'}}), ([], {}))   # same level: no link


if __name__ == '__main__': unittest.main()
