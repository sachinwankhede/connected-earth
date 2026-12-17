#!/usr/bin/env python3
"""species.NOT_ABOUT (#1600, 17 Dec): the filter that keeps a disambiguation page, a person, a place or a work from becoming a species summary. It rejected two good pages:
"is a band-winged species" (the word band followed by a hyphen) and a genus page that says "can refer to any one, or all seven, of the species"."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import species


class NotAbout(unittest.TestCase):
    def test_a_real_species_text_passes(self):
        for t in ('Dissosteira carolina, the Carolina grasshopper, is a band-winged species of grasshopper which ranges widely in North America.',
                  'Musk deer can refer to any one, or all seven, of the species that make up Moschus, the only extant genus of the family Moschidae.',
                  'Einkorn can refer to either a wild species of wheat or its domesticated form.'):
            self.assertIsNone(species.NOT_ABOUT.search(t), t)

    def test_a_disambiguation_page_a_person_a_place_or_a_work_is_still_refused(self):
        for t in ('Mercury may refer to the following things.', 'Mercury can refer to:', 'The Beatles is a band from Liverpool, England.', 'Davilla is an unincorporated community in Milam County.',
                  'Springfield is a town in the state.', 'Silver fir is a common name that may be used for several trees.', 'Pale is a surname.'):
            self.assertIsNotNone(species.NOT_ABOUT.search(t), t)


if __name__ == '__main__': unittest.main()
