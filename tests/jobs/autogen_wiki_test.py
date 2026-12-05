#!/usr/bin/env python3
"""jobs/autogen.py with the Wikipedia source (#1342): a link GloBI has no record for is kept as w only when the consumer's article names the prey node; with no source nothing changes."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import autogen as A


def row(latin, genus, family, tl_g, rec, **kw):
    return dict(latin=latin, genus=genus, family=family, common=kw.get('common'), records=rec, order=kw.get('order'))


def park():
    plants = [row('Plantus a%d' % i, 'Plantus', 'Fam%d' % i, 'Plants', 100 - i) for i in range(4)]
    mam = [row('Mammalus eater', 'Mammalus', 'Mf', 'Mammals', 50, order='Carnivora')]
    return {'park': {'id': 'p', 'name': 'P', 'short': 'P', 'kind': 'Forest', 'lat': 1, 'lon': 1, 'states': ['IL']},
            'groups': {'Plants': plants, 'Mammals': mam}, 'eats': {'Mammalus eater': []}, 'npscommon': {}}


class Wiki(unittest.TestCase):
    def test_no_source_no_link(self):
        _, sel, E = A.build(park())
        self.assertEqual(E, {})

    def test_an_article_naming_the_prey_makes_a_w_link_and_a_silent_one_does_not(self):
        d = park()
        art = lambda latin: ('Eater', 'The Mammalus eater feeds on Plantus a1 in summer.') if latin == 'Mammalus eater' else None
        _, sel, E = A.build(d, art)
        self.assertEqual(E.get(('Plantus a1', 'Mammalus eater')), 'w')
        self.assertNotIn(('Plantus a2', 'Mammalus eater'), E)

    def test_a_globi_record_wins_over_the_article(self):
        d = park(); d['eats']['Mammalus eater'] = ['Plantus a1']
        art = lambda latin: ('Eater', 'It feeds on Plantus a1.')
        _, sel, E = A.build(d, art)
        self.assertEqual(E.get(('Plantus a1', 'Mammalus eater')), 'g')


if __name__ == '__main__': unittest.main()
