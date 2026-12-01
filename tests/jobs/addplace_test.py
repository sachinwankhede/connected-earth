#!/usr/bin/env python3
"""jobs/addplace.py (#1214, docs/ADD-PLACE.md): the parts that need no web. The steps that download (draft, autogen, names, wikinames, bounds, the picture sources) are the existing jobs' own tests; here:
the input, resolving nodes to rows (a node with no row is left out), the unknown-state refusal, a duplicate stopping the candidate before any download, and a place whose article another place holds."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib', 'tests/jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import addplace as A, places_test as PT, rows_test as RT, contracts, species


class Input(unittest.TestCase):
    def test_a_candidate_needs_a_name_a_state_and_a_point(self):
        for bad in ('{}', '[]', '[{"name": "x", "state": "IL"}]', '[{"name": "x", "lat": 1, "lon": 1}]', '[{"state": "IL", "lat": 1, "lon": 1}]'):
            with self.assertRaises(ValueError): A.parse(bad)
        self.assertEqual(len(A.parse('[{"name": "x", "state": "IL", "lat": 1, "lon": 1}]')), 1)


class Nodes(PT.Base):
    def test_a_node_with_no_row_is_left_out_with_its_links(self):
        tab = species.table(self.d)
        place = {'nodes': [{'id': 'a', 'name': 'Species 0', 'latin': 'Specius n0', 'xh': 0.1, 'desc': 'd'}, {'id': 'b', 'name': 'Ghost', 'latin': 'Nonexistent x', 'xh': 0.2}, {'id': 'c', 'name': 'Sunlight', 'latin': '', 'xh': 0.3}],
                 'raw': [['a', 'b'], ['b', 'c'], ['c', 'a', 'r']], 'ev': {'a>b': ['g', 'x', 'y'], 'c>a': ['g', 'x', 'y']}}
        nodes, raw, ev, out = A.resolve_nodes(place, tab)
        self.assertEqual([n['id'] for n in nodes], ['a', 'c']); self.assertEqual(nodes[0]['sp'], 'ss00-x'); self.assertEqual(out, ['Nonexistent x'])
        self.assertEqual(raw, [['c', 'a', 'r']]); self.assertEqual(list(ev), ['c>a'])
        self.assertNotIn('name', nodes[0]); self.assertNotIn('wiki', nodes[0])   # a node is its row

    def test_an_unknown_state_is_a_missing_step_not_a_crash(self):
        steps, place, commit = A.gather_for(self.d)({'name': 'X Park', 'state': 'ZZ', 'lat': 1, 'lon': 1}, 'zzx')
        self.assertEqual(steps['web']['result'], 'missing'); self.assertIsNone(place)
        self.assertTrue(all(steps[s]['result'] == 'skipped' for s in ('species', 'article', 'outline', 'picture')))


class Run(PT.Base):
    def boom(self, cand, pid): raise AssertionError('nothing is downloaded for a duplicate')

    def test_a_duplicate_is_refused_before_any_download(self):
        res = A.run_all(self.d, [{'name': 'Park One Trail', 'state': 'IL', 'lat': 41.01, 'lon': -90.0, 'wiki': 'Trail'}], gather=self.boom)
        self.assertEqual((res[0]['status'], res[0]['reason']), ('refused', 'duplicate'))

    def test_the_article_found_by_the_gather_is_checked_against_every_place(self):
        def g(cand, pid):
            steps = {s: {'result': 'found', 'detail': 'ok'} for s in contracts.PLACE_REQUIRED}
            return steps, PT.place(pid, imgwiki='Park One Image', name='Elsewhere Place', short='Elsewhere'), (lambda: self.fail('commit must not run'))
        res = A.run_all(self.d, [{'name': 'Far Away Park', 'state': 'IL', 'lat': 10.0, 'lon': 10.0}], gather=g)
        self.assertEqual((res[0]['status'], res[0]['reason']), ('refused', 'duplicate')); self.assertIn('p1', res[0]['steps']['identity']['detail'])

    def test_the_state_prefix_makes_the_id(self):
        def g(cand, pid):
            steps = {s: {'result': 'found', 'detail': 'ok'} for s in contracts.PLACE_REQUIRED}
            return steps, PT.place(pid, imgwiki='Brand New Article'), (lambda: None)
        res = A.run_all(self.d, [{'name': 'Brand New State Park', 'state': 'IL', 'lat': 10.0, 'lon': 10.0}], dry=True, gather=g)
        self.assertEqual((res[0]['status'], res[0]['id']), ('added', 'ilbrandnew'))


if __name__ == '__main__': unittest.main()
