#!/usr/bin/env python3
"""CarniDIET links (#1439): lib/carnidiet.py reads the pairs and jobs/autogen.py builds a `cd` link only for a prey named as a full species, after GloBI (`g`) and before genus or family level."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import autogen as A, carnidiet as C
sys.path.insert(0, os.path.join(ROOT, 'tests', 'jobs')); import autogen_wiki_test as W

CSV = ('scientificNameCarni,scientificNamePrey\nCanis_lupus,Cervus_elaphus\nCanis_lupus,NA\nCanis_lupus,Cervus\nVulpes_vulpes,Lepus europaeus\nCanis_lupus,Cervus_elaphus\n')


class Pairs(unittest.TestCase):
    def test_only_full_species_names_count_and_repeats_collapse(self):
        self.assertEqual(C.pairs(CSV), {'canis lupus': {'cervus elaphus'}, 'vulpes vulpes': {'lepus europaeus'}})

    def test_eats_returns_only_known_consumers(self):
        C._cache['p'] = C.pairs(CSV)
        try: self.assertEqual(C.eats(['Canis lupus', 'Ursus arctos']), {'Canis lupus': ['cervus elaphus']})
        finally: C._cache.clear()

    def test_the_pairs_are_read_from_the_temporary_file_when_it_exists(self):
        import json, tempfile
        f = os.path.join(tempfile.mkdtemp(), 'c.json'); json.dump({'canis lupus': ['cervus elaphus']}, open(f, 'w'))
        os.environ['CARNIDIET_CACHE'] = f; C._cache.clear()
        try: self.assertEqual(C.load(), {'canis lupus': {'cervus elaphus'}})   # no download: the host is not reachable in a test
        finally: os.environ.pop('CARNIDIET_CACHE'); C._cache.clear()


class Links(unittest.TestCase):
    def test_a_carnidiet_record_makes_a_cd_link_and_globi_wins(self):
        d = W.park(); d['eats_cd'] = {'Mammalus eater': ['plantus a1', 'plantus a2']}; d['eats']['Mammalus eater'] = ['Plantus a1']
        _, sel, E = A.build(d)
        self.assertEqual(E.get(('Plantus a1', 'Mammalus eater')), 'g')
        self.assertEqual(E.get(('Plantus a2', 'Mammalus eater')), 'cd')

    def test_no_carnidiet_data_changes_nothing(self):
        _, sel, E = A.build(W.park()); self.assertEqual(E, {})

    def test_a_cetacean_does_not_eat_a_plant_even_with_a_glob_record(self):
        d = W.park(); d['groups']['Mammals'] = [dict(W.row('Phocoena phocoena', 'Phocoena', 'Phocoenidae', 'Mammals', 50, order='Artiodactyla'))]
        d['eats'] = {'Phocoena phocoena': ['Plantus a1']}
        _, sel, E = A.build(d)
        self.assertEqual([k for k in E if k[1] == 'Phocoena phocoena'], [])


if __name__ == '__main__': unittest.main()
