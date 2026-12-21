"""jobs/summaries.py clean(): a place summary cut mid-sentence (the Wikipedia extract stops at "(est.") is dropped, a whole sentence is kept."""
import ast, os, re, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import species

def load_clean():
    sys.path[:0] = [os.path.join(ROOT, 'lib'), os.path.join(ROOT, 'jobs')]
    import summaries
    return summaries.clean

class T(unittest.TestCase):
    def test_a_sentence_cut_at_an_abbreviation_is_dropped(self):   # #1969: nine parks were cut at "St."
        self.assertEqual(load_clean()('Fontainebleau State Park is a state park located in St.'), '')
        self.assertNotEqual(load_clean()('Fontainebleau State Park is a state park located in St. Tammany Parish, Louisiana.'), '')

    def test_a_list_page_is_dropped_and_bracket_leftovers_are_tidied(self):   # #1969: 51 Missouri places pointed at the list of Missouri state parks
        c = load_clean()
        self.assertEqual(c('This is a list of state parks and state historic sites in Missouri.'), '')
        self.assertEqual(c('Sleeping Giant (x), (y), is a rugged traprock mountain with a high point of 739 feet in Connecticut.'), 'Sleeping Giant is a rugged traprock mountain with a high point of 739 feet in Connecticut.')

    def test_cut_extract_dropped(self):
        c = load_clean()
        self.assertEqual(c('Unicoi State Park & Lodge is a 1,050-acre state park (est.'), '')

    def test_whole_sentence_kept_and_brackets_removed(self):
        c = load_clean()
        self.assertEqual(c('Mount Rainier National Park (pronounced x) is a large park in Washington state, United States.'), 'Mount Rainier National Park is a large park in Washington state, United States.')

    def test_no_final_stop_dropped(self):
        self.assertEqual(load_clean()('A long enough text that stops without any final stop'), '')

if __name__ == '__main__': unittest.main()
