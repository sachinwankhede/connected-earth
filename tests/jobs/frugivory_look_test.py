import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'jobs'))
import frugivory_look as F


class Look(unittest.TestCase):
    def test_a_row_naming_two_of_our_species_is_a_pair(self):
        rows = [['net1', 'Turdus_merula', 'Ficus carica', '3'], ['net1', 'Turdus merula', 'Unknown plant', '1']]
        self.assertEqual(F.pairs_in(rows, {'turdus merula', 'ficus carica'}), {('turdus merula', 'ficus carica')})

    def test_only_unlinked_pairs_of_species_in_the_park_count(self):
        place = {'nodes': [{'id': 'a', 'sp': '1'}, {'id': 'b', 'sp': '2'}, {'id': 'c', 'sp': '3'}], 'raw': [['b', 'a']]}
        latin = {'1': 'x a', '2': 'x b', '3': 'x c'}
        self.assertEqual(F.park_new(place, latin, {('x a', 'x b'), ('x a', 'x c'), ('x a', 'x z')}), [('x a', 'x c')])

    def test_a_csv_is_read_whatever_its_separator(self):
        self.assertEqual(F.tables('a.csv', b'bird;plant\nA b;C d\n'), [('a.csv', ['bird', 'plant'], [['A b', 'C d']])])


if __name__ == '__main__': unittest.main()
