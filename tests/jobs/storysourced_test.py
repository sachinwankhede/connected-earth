import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'lib'))
import admission


class Story(unittest.TestCase):
    def test_a_recorded_page_or_a_written_record_counts(self):
        self.assertTrue(admission.story_sourced({'from': {'src': 'https://en.wikipedia.org/wiki/X', 'at': '2026-12-21'}}))
        self.assertFalse(admission.story_sourced({'at': '2026-12-01'}))   # written with no page read (23 Dec)
        self.assertFalse(admission.story_sourced(None)); self.assertFalse(admission.story_sourced({'from': {}}))


if __name__ == '__main__': unittest.main()
