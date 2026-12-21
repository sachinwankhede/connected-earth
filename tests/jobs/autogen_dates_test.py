#!/usr/bin/env python3
"""jobs/autogen.py (#1959, #1662): every source entry it writes for a new auto-built place carries its day (`at`): GBIF and GloBI the day built, the guessed Wikipedia link `unknown`."""
import os, re, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

class AutogenDates(unittest.TestCase):
    def test_every_entry_has_a_day(self):
        src = open(os.path.join(ROOT, 'jobs', 'autogen.py'), encoding='utf-8').read()
        block = re.search(r"sources=\[(.*?)\],\s*\n", src, re.S).group(1)
        entries = re.findall(r"dict\(title=.*?\)(?=,dict\(|$)", block.strip(), re.S)
        self.assertEqual(len(entries), 3)
        for e in entries: self.assertIn('at=', e)

if __name__ == '__main__': unittest.main()
