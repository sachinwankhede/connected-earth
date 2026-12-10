import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'jobs'))
import carnidiet_look as C

CSV = 'Predator_species,Prey_species,Prey_type\nCanis lupus,Cervus elaphus,mammal\nCanis lupus,,mammal\nVulpes vulpes,Lepus europaeus,mammal\n'


class Look(unittest.TestCase):
    def test_it_counts_records_prey_and_the_overlap_with_our_species(self):
        s = C.summarise(CSV, {'canis lupus', 'lepus europaeus'})
        self.assertEqual((s['records'], s['records_naming_prey'], s['consumers'], s['consumers_in_ours'], s['prey_species'], s['prey_in_ours']), (3, 2, 2, 1, 2, 1))
        self.assertEqual(s['prey_columns'], ['Prey_species']); self.assertEqual(s['consumer_columns'], ['Predator_species'])

    def test_a_file_with_only_categories_names_no_prey(self):
        s = C.summarise('Predator_species,Share_small_mammals\nCanis lupus,0.4\n', {'canis lupus'})
        self.assertEqual((s['records_naming_prey'], s['prey_species']), (0, 0))


if __name__ == '__main__': unittest.main()
