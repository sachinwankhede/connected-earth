"""The dashboard says how many places are in pilot and what each still lacks for main (owner 9 Dec)."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build')); sys.path.insert(0, os.path.join(ROOT, 'lib'))
import status_page as S

class PilotMissing(unittest.TestCase):
    def test_counts_are_consistent_and_match_the_place_rule_counts(self):
        pm = S.pilot_missing(ROOT); pc = S.place_rule_counts(ROOT)
        self.assertEqual(pm['pilot'] + pm['main'], pc['places']); self.assertEqual(pm['pilot'], pc['pilot'])
        self.assertLessEqual(pm['ready'], pm['pilot'])
        for k in ('species', 'plants', 'links', 'photo'): self.assertLessEqual(pm[k], pm['pilot'])
        self.assertLessEqual(pm['ready'] + max(pm['species'], pm['plants'], pm['links'], pm['photo']), pm['pilot'] + pm['ready'])

if __name__ == '__main__': unittest.main()
