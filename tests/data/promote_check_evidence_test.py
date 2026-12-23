#!/usr/bin/env python3
"""promote_check counts species with no area record on the stored place: a loaded place has no species row ids (23 Dec)."""
import glob, json, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import admission, promote_check, species


class Test(unittest.TestCase):
    def test_loaded_place_reports_the_same_as_the_stored_one(self):
        tab = promote_check._tab()
        for f in sorted(glob.glob(os.path.join(ROOT, 'data', 'places', '*.json'))):
            with open(f, encoding='utf-8') as h: raw = json.load(h)
            if raw.get('stage') != 'pilot' or not admission.unevidenced(raw, ROOT, tab): continue
            why = promote_check.check(species.load(f, species.table(ROOT)))['why']
            self.assertTrue(any('area evidence' in w for w in why), (raw['id'], why))
            return


if __name__ == '__main__': unittest.main()
