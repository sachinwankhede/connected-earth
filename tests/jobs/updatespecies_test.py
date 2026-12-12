#!/usr/bin/env python3
"""jobs/updatespecies.py: a species set to stage pilot with remove_nodes leaves every main place through the place writer (owner 12 Dec, #1443)."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib', 'tests/jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import updatespecies as U, places as P, rows_test as RT
import places_test as PT


class ToPilot(PT.Base):
    def setUp(self):
        super().setUp()
        RT.w(self.d, 'data/places/p5.json', PT.place('p5', imgwiki='Fifth Article', nodes=PT.nodes(14, ['ss%02d-x' % i for i in range(5)] * 3), raw=[], ev={}))
        RT.w(self.d, 'photos/places/places.json', {'p5': {'f': 'p5.jpg'}, 'p1': {'f': 'p1.jpg'}})

    def test_a_species_set_to_pilot_leaves_the_main_places_and_the_row_is_marked(self):
        res = U.run(self.d, [{'sid': 'ss00-x', 'set': {'stage': 'pilot'}, 'remove_nodes': True}], dry=False)
        self.assertNotEqual(res[0]['status'], 'refused', res[0])
        pl = P.Places(self.d)
        for pid in ('p1', 'p5'): self.assertFalse([n for n in pl.places[pid]['nodes'] if n['sp'] == 'ss00-x'], pid)
        self.assertEqual(json.load(open(os.path.join(self.d, 'data/species/rows/ss/ss00-x.json')))['stage'], 'pilot')

    def test_a_dry_run_writes_nothing(self):
        before = json.dumps(P.Places(self.d).places, sort_keys=True)
        res = U.run(self.d, [{'sid': 'ss00-x', 'set': {'stage': 'pilot'}, 'remove_nodes': True}], dry=True)
        self.assertEqual(json.dumps(P.Places(self.d).places, sort_keys=True), before)
        self.assertFalse('stage' in json.load(open(os.path.join(self.d, 'data/species/rows/ss/ss00-x.json'))))

    def test_without_remove_nodes_only_the_row_changes(self):
        U.run(self.d, [{'sid': 'ss00-x', 'set': {'stage': 'pilot'}}], dry=False)
        self.assertTrue([n for n in P.Places(self.d).places['p5']['nodes'] if n['sp'] == 'ss00-x'])   # the gate, not this job, reports a main place that still uses it


if __name__ == '__main__': unittest.main()
