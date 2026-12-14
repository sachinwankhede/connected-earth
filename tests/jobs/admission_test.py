#!/usr/bin/env python3
"""lib/admission.py (DATA-RULES P7, docs/PROMOTION.md): the floors and the record behind every link, in one function with no files."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'lib'))
import admission, contracts


def web(species=12, plants=5, links=15, fam=0, notes=''):
    nodes = [{'id': 'n%d' % i, 'tl': 1 if i < plants else 2} for i in range(species)] + [{'id': 'sun', 'tl': 0}]
    raw = [['n%d' % (i % species), 'n%d' % ((i + 1) % species)] for i in range(links)] + [['sun', 'n0', 'r']]
    ev = {'%s>%s' % (r[0], r[1]): ['gf' if i < fam else 'gs'] for i, r in enumerate(raw[:links])}
    return {'nodes': nodes, 'raw': raw, 'ev': ev, 'notes': notes}


TL = lambda n: n['tl']


class Sources(unittest.TestCase):
    def test_a_link_with_code_a_or_no_entry_is_unsourced_and_w_is_a_source(self):
        p = web(); keys = list(p['ev'])
        p['ev'][keys[3]] = ['a']; del p['ev'][keys[4]]; p['ev'][keys[5]] = ['w', 'Title', 'Prey']
        self.assertIn('2 links without evidence', admission.problems(p, TL))
        p['ev'][keys[3]] = ['g']; p['ev'][keys[4]] = ['g']
        self.assertEqual(admission.problems(p, TL), [])


class Rules(unittest.TestCase):
    def test_the_floors_come_from_the_contract(self):
        self.assertEqual(contracts.PLACE_FLOORS, {'official': (8, 3, 10), 'other': (12, 3, 15)})

    def test_a_place_on_the_floors_has_no_problems(self): self.assertEqual(admission.problems(web(), TL), [])

    def test_one_below_each_floor_is_a_problem(self):
        self.assertEqual(admission.problems(web(species=11), TL), ['species 11<12'])
        self.assertEqual(admission.problems(web(plants=2), TL), ['plants 2<3'])
        self.assertEqual(admission.problems(web(links=14), TL), ['links 14<15'])

    def test_an_official_checklist_lowers_the_floors(self):
        self.assertEqual(admission.problems(web(species=8, plants=3, links=10, notes='Species from the official NPS checklist.'), TL), [])
        self.assertTrue(admission.problems(web(species=8, plants=3, links=10), TL))

    def test_family_level_links_are_not_a_problem(self):   # owner 6 Dec 2026: Rule 4 removed; the evidence code gf stays on the link
        self.assertEqual(admission.problems(web(species=24, links=20, fam=20), TL), [])

    def test_resource_links_are_not_feeding_links_and_need_no_record(self):
        self.assertEqual(admission.counts(web(), TL)[2], 15)

    def test_a_link_with_no_record_is_a_problem(self):
        w = web(species=16); del w['ev']['n0>n1']; self.assertEqual(admission.problems(w, TL), ['1 links without evidence'])



class Kinds(unittest.TestCase):
    def test_bad_and_missing_are_separate_and_pilot_only_needs_no_bad_data(self):
        w = web(species=5, plants=3); self.assertEqual(admission.missing(w, TL), ['species 5<12']); self.assertEqual(admission.bad(w, TL), [])
        self.assertEqual(admission.problems(w, TL, pilot=True), [])   # missing data is allowed in pilot
        w['ev'].clear(); self.assertEqual(admission.problems(w, TL, pilot=True), ['15 links without evidence'])   # bad data never



class Picture(unittest.TestCase):
    def test_a_stored_picture_is_a_floor_for_main_only(self):
        w = web()
        self.assertEqual(admission.problems(w, TL), [])   # the caller does not know: no check
        self.assertEqual(admission.problems(w, TL, has_picture=True), [])
        self.assertEqual(admission.problems(w, TL, has_picture=False), ['no stored picture'])
        self.assertEqual(admission.problems(w, TL, pilot=True, has_picture=False), [])   # missing data is allowed in pilot

    def test_pictured_reads_the_list_by_id_or_by_article(self):
        import json, tempfile
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'photos', 'places'))
        self.assertFalse(admission.pictured({'id': 'a'}, d))   # no list: no picture
        json.dump({'a': {}, 'Title': {}}, open(os.path.join(d, 'photos', 'places', 'places.json'), 'w'))
        self.assertTrue(admission.pictured({'id': 'a'}, d)); self.assertTrue(admission.pictured({'id': 'b', 'imgwiki': 'Title'}, d))
        self.assertFalse(admission.pictured({'id': 'b', 'imgwiki': 'Other'}, d)); self.assertFalse(admission.pictured({'id': 'b'}, d))


class Implausible(unittest.TestCase):
    def test_a_cetacean_does_not_eat_a_plant(self):
        self.assertIsNotNone(admission.implausible_link({'kingdom': 'Plantae', 'class': 'Magnoliopsida'}, {'order': 'Cetacea'}))
        self.assertIsNotNone(admission.implausible_link({'kingdom': 'Plantae'}, {'order': 'Odonata'}))
        self.assertIsNone(admission.implausible_link({'kingdom': 'Animalia'}, {'order': 'Odonata'}))
        self.assertIsNone(admission.implausible_link({'kingdom': 'Plantae'}, {'order': 'Sirenia'}))   # a dugong grazes seagrass
        self.assertIsNone(admission.implausible_link({'kingdom': 'Animalia'}, {'order': 'Cetacea'}))
        self.assertIsNone(admission.implausible_link(None, None))



if __name__ == '__main__': unittest.main()