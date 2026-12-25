#!/usr/bin/env python3
"""jobs/researchlist.py: with no place to research the run still leaves the `research/` folder and `research.ids`, so the story workflow's save step does not fail (21 Dec 2026)."""
import os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'jobs'))
import researchlist as RL


class Empty(unittest.TestCase):
    def test_no_places_still_makes_the_folder_and_the_ids_file(self):
        d = tempfile.mkdtemp(); self.assertEqual(RL.main('next:25', root=d, do=[]), [])
        self.assertTrue(os.path.isdir(os.path.join(d, 'research'))); self.assertEqual(open(os.path.join(d, 'research.ids')).read(), '')

    def test_read_at_is_zero_for_a_file_that_is_not_there(self):
        self.assertEqual(RL.read_at('no-such-place'), 0)


class Pilot(unittest.TestCase):
    def test_pilot_places_are_researched_after_main_ones(self):   # #1478
        import json
        from unittest import mock
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'places'))
        for i in ('m1', 'p1'): json.dump({}, open(os.path.join(d, 'data', 'places', i + '.json'), 'w'))
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'build'))
        import journeydata
        with mock.patch.object(RL, 'ROOT', d), mock.patch.object(RL, 'have', set), mock.patch.object(RL, 'stale', list), mock.patch.object(journeydata, 'order', lambda root=None: (['m1'], ['p1'])):
            self.assertEqual(RL.pick('next:5'), ['m1', 'p1'])


if __name__ == '__main__': unittest.main()
