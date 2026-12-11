import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'jobs'))
import carnidiet_look as C

CSV = 'scientificNameCarni,scientificNamePrey,speciesPrey\nCanis_lupus,Cervus_elaphus,elaphus\nCanis_lupus,NA,NA\nVulpes_vulpes,Lepus europaeus,europaeus\n'


class Look(unittest.TestCase):
    def test_it_counts_records_prey_and_the_overlap_with_our_species(self):
        s = C.summarise(CSV, {'canis lupus', 'lepus europaeus'})
        self.assertEqual((s['records'], s['records_naming_prey'], s['consumers'], s['consumers_in_ours'], s['prey_species'], s['prey_in_ours']), (3, 2, 2, 1, 2, 1))
        self.assertEqual(s['prey_columns'], ['scientificNamePrey']); self.assertEqual(s['consumer_columns'], ['scientificNameCarni'])

    def test_a_file_with_only_categories_names_no_prey(self):
        s = C.summarise('scientificNameCarni,Share_small_mammals\nCanis lupus,0.4\n', {'canis lupus'})
        self.assertEqual((s['records_naming_prey'], s['prey_species']), (0, 0))

    def test_it_counts_pairs_where_both_species_are_ours_and_not_yet_held(self):
        sid = {'canis lupus': 'canis-lupus', 'cervus elaphus': 'cervus-elaphus', 'lepus europaeus': 'lepus-europaeus'}
        s = C.summarise(CSV, set(sid), sid, {('cervus-elaphus', 'canis-lupus')})
        self.assertEqual((s['pairs_both_ours'], s['pairs_new']), (1, 0))
        s = C.summarise(CSV, set(sid), sid, set())
        self.assertEqual((s['pairs_both_ours'], s['pairs_new']), (1, 1))


if __name__ == '__main__': unittest.main()
