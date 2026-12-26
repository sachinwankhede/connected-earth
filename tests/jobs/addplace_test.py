#!/usr/bin/env python3
"""jobs/addplace.py (#1214, docs/ADD-PLACE.md): the parts that need no web. The steps that download (draft, autogen, names, wikinames, bounds, the picture sources) are the existing jobs' own tests; here:
the input, resolving nodes to rows (a node with no row is left out), the unknown-state refusal, a duplicate stopping the candidate before any download, and a place whose article another place holds."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib', 'tests/jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import addplace as A, places_test as PT, rows_test as RT, contracts, species


RT = '## 4. Wikipedia text\n### Park\nIt is a park.\n'

class Level(unittest.TestCase):
    def test_level_follows_what_is_on_file(self):
        self.assertIsNone(A.level_for('Dry Tortugas National Park', True))
        self.assertIsNone(A.level_for('Wrangell-St. Elias National Park and Preserve', True))
        self.assertIsNone(A.level_for('Lag Badana National Park', False))
        self.assertIsNone(A.level_for('Some Forest Reserve', False))
        self.assertEqual(A.level_for('Shawnee National Forest', True), 'national')
        self.assertEqual(A.level_for('Okefenokee National Wildlife Refuge', True), 'national')
        self.assertEqual(A.level_for('Moraine Hills State Park', True), 'local')


class Input(unittest.TestCase):
    def test_a_candidate_needs_a_name_a_state_and_a_point(self):
        for bad in ('{}', '[]', '[{"name": "x", "state": "IL"}]', '[{"name": "x", "lat": 1, "lon": 1}]', '[{"state": "IL", "lat": 1, "lon": 1}]'):
            with self.assertRaises(ValueError): A.parse(bad)
        self.assertEqual(len(A.parse('[{"name": "x", "state": "IL", "lat": 1, "lon": 1, "pinsrc": "Wikipedia: x"}]')), 1)
        with self.assertRaises(ValueError): A.parse('[{"name": "x", "state": "IL", "lat": 1, "lon": 1}]')   # no source for the point (#1662)

    def test_a_candidate_outside_the_us_takes_a_country_instead_of_a_state(self):
        self.assertEqual(len(A.parse('[{"name": "Indio Maiz Biological Reserve", "country": "Nicaragua", "lat": 11.08, "lon": -84.1, "pinsrc": "Wikipedia: Indio Maiz"}]')), 1)
        with self.assertRaises(ValueError): A.parse('[{"name": "x", "lat": 1, "lon": 1}]')

    def test_where_of_names_a_state_or_a_country_and_none_when_unknown(self):
        self.assertEqual(A.where_of({'state': 'IL'}), 'Illinois')
        self.assertEqual(A.where_of({'country': 'Nicaragua'}), 'Nicaragua')
        self.assertIsNone(A.where_of({'country': 'Atlantis'})); self.assertIsNone(A.where_of({'state': 'ZZ'}))


class ExplicitArticle(unittest.TestCase):   # #1380: a title given by the candidate
    def setUp(self):
        import wikinames; self.W = wikinames; self.old = wikinames._pages
    def tearDown(self): self.W._pages = self.old
    def test_a_given_title_skips_the_park_word_rule_but_must_name_the_country_and_be_near(self):
        pg = dict(title='Lake Baikal', extract='Lake Baikal is a rift lake in Russia.', coords=[53.5, 108.0])
        self.W._pages = lambda q, r=False: [pg]
        self.assertEqual(self.W.explicit('Lake Baikal', 'Russia', 53.5, 108.0)[0]['title'], 'Lake Baikal')
        self.assertIn('does not name', self.W.explicit('Lake Baikal', 'Suriname', 53.5, 108.0)[1])
        self.assertIn('km from the point', self.W.explicit('Lake Baikal', 'Russia', 3.7, -56.2)[1])
        self.W._pages = lambda q, r=False: []
        self.assertIn('does not exist', self.W.explicit('Nope', 'Russia', 0, 0)[1])
    def test_article_step_uses_the_given_title_and_searches_otherwise(self):
        self.W._pages = lambda q, r=False: [dict(title='Central Suriname Nature Reserve', extract='In Suriname.', coords=None)]
        pl = dict(name='x', lat=3.7, lon=-56.2)
        self.assertEqual(A.article_step(pl, 'Suriname', 'Central Suriname Nature Reserve')[0]['title'], 'Central Suriname Nature Reserve')


class Nodes(PT.Base):
    def test_a_node_with_no_row_is_left_out_with_its_links(self):
        tab = species.table(self.d)
        place = {'nodes': [{'id': 'a', 'name': 'Species 0', 'latin': 'Specius n0', 'xh': 0.1, 'desc': 'd'}, {'id': 'b', 'name': 'Ghost', 'latin': 'Nonexistent x', 'xh': 0.2}, {'id': 'c', 'name': 'Sunlight', 'latin': '', 'xh': 0.3}],
                 'raw': [['a', 'b'], ['b', 'c'], ['c', 'a', 'r']], 'ev': {'a>b': ['g', 'x', 'y'], 'c>a': ['g', 'x', 'y']}}
        nodes, raw, ev, out = A.resolve_nodes(place, tab)
        self.assertEqual([n['id'] for n in nodes], ['a', 'c']); self.assertEqual(nodes[0]['sp'], 'ss00-x'); self.assertEqual(out, ['Nonexistent x'])
        self.assertEqual(raw, [['c', 'a', 'r']]); self.assertEqual(list(ev), ['c>a'])
        self.assertNotIn('name', nodes[0]); self.assertNotIn('wiki', nodes[0])   # a node is its row

    def test_a_node_left_with_no_link_is_left_out_too(self):
        tab = {'ss00-s': {'sid': 'ss00-s', 'latin': '', 'name': 'Sunlight'}, 'ss00-a': {'sid': 'ss00-a', 'latin': 'Aa bb', 'name': 'A'}, 'ss00-d': {'sid': 'ss00-d', 'latin': '', 'name': 'Fungi'}}
        place = {'nodes': [{'id': 's', 'name': 'Sunlight', 'latin': '', 'xh': 0.1}, {'id': 'p', 'name': 'P', 'latin': 'No row', 'xh': 0.2}, {'id': 'a', 'name': 'A', 'latin': 'Aa bb', 'xh': 0.3}, {'id': 'd', 'name': 'Fungi', 'latin': '', 'xh': 0.4}],
                 'raw': [['s', 'p', 'r'], ['a', 'd', 'd']], 'ev': {}}
        nodes, raw, ev, out = A.resolve_nodes(place, tab)
        self.assertEqual([n['id'] for n in nodes], ['a', 'd']); self.assertEqual(raw, [['a', 'd', 'd']]); self.assertEqual(out, ['No row'])

    def test_an_unknown_state_is_a_missing_step_not_a_crash(self):
        steps, place, commit = A.gather_for(self.d)({'name': 'X Park', 'state': 'ZZ', 'lat': 1, 'lon': 1}, 'zzx')
        self.assertEqual(steps['web']['result'], 'missing'); self.assertIsNone(place)
        self.assertTrue(all(steps[s]['result'] == 'skipped' for s in ('species', 'article', 'outline', 'picture')))

    def test_an_unknown_country_is_a_missing_step_not_a_crash(self):
        steps, place, commit = A.gather_for(self.d)({'name': 'X Park', 'country': 'Atlantis', 'lat': 1, 'lon': 1}, 'xxpark')
        self.assertEqual(steps['web']['result'], 'missing'); self.assertIn('unknown country', steps['web']['detail']); self.assertIsNone(place)


class Run(PT.Base):
    def boom(self, cand, pid): raise AssertionError('nothing is downloaded for a duplicate')

    def test_a_duplicate_is_refused_before_any_download(self):
        res = A.run_all(self.d, [{'name': 'Park One Trail', 'state': 'IL', 'lat': 41.01, 'lon': -90.0, 'wiki': 'Trail', 'pinsrc': 'https://example.org/x'}], gather=self.boom)
        self.assertEqual((res[0]['status'], res[0]['reason']), ('refused', 'duplicate'))

    def test_the_article_found_by_the_gather_is_checked_against_every_place(self):
        def g(cand, pid):
            steps = {s: {'result': 'found', 'detail': 'ok'} for s in tuple(contracts.PLACE_REQUIRED) + ('picture',)}
            return steps, PT.place(pid, imgwiki='Park One Image', name='Elsewhere Place', short='Elsewhere'), (lambda: self.fail('commit must not run'))
        res = A.run_all(self.d, [{'name': 'Far Away Park', 'state': 'IL', 'lat': 10.0, 'lon': 10.0, 'pinsrc': 'https://example.org/x'}], gather=g)
        self.assertEqual((res[0]['status'], res[0]['reason']), ('refused', 'duplicate')); self.assertIn('p1', res[0]['steps']['identity']['detail'])

    def test_the_state_prefix_makes_the_id(self):
        def g(cand, pid):
            steps = {s: {'result': 'found', 'detail': 'ok'} for s in tuple(contracts.PLACE_REQUIRED) + ('picture',)}
            return steps, PT.place(pid, imgwiki='Brand New Article'), (lambda: None)
        res = A.run_all(self.d, [{'name': 'Brand New State Park', 'state': 'IL', 'lat': 10.0, 'lon': 10.0, 'pinsrc': 'https://example.org/x'}], dry=True, gather=g)
        self.assertEqual((res[0]['status'], res[0]['id']), ('added', 'ilbrandnew'))


class Story(PT.Base):
    """The story step: written by one model, read by another, refused when rejected or flagged; a dry run makes no call."""
    def place(self): return {'name': 'Brand New State Park', 'kind': 'Forest', 'states': ['Illinois'], 'nodes': [{'id': 'a', 'sp': 'ss00-x', 'xh': 0.1}], 'raw': [], 'ev': {}}

    def run_step(self, answers, key='k', dry=False, check=None):
        import llm, gemini_stories as g
        from unittest import mock
        seq = list(answers)
        with mock.patch.object(llm, 'complete', side_effect=lambda *a, **k: seq.pop(0)), mock.patch.object(g, 'check', return_value=check), mock.patch('research.build', return_value=RT):
            return A.story_step(self.place(), species.table(self.d), key, dry, 'ilbrandnew')

    def test_a_dry_run_makes_no_call_and_is_not_a_failure(self):
        entry, text, step = self.run_step([], dry=True)
        self.assertEqual((entry, step['result']), (None, 'dry'))
        res = A.run_all(self.d, [{'name': 'Brand New State Park', 'state': 'IL', 'lat': 10.0, 'lon': 10.0, 'pinsrc': 'https://example.org/x'}], dry=True, gather=lambda c, pid: ({**{s: {'result': 'found', 'detail': 'ok'} for s in tuple(contracts.PLACE_REQUIRED) + ('picture',)}, 'story': step}, PT.place(pid, imgwiki='Brand New Article'), lambda: None))
        self.assertEqual(res[0]['status'], 'added')   # in a live run the same 'dry' step would refuse (see the next test)

    def test_a_live_run_adds_a_place_without_a_passing_story(self):
        res = A.run_all(self.d, [{'name': 'Brand New State Park', 'state': 'IL', 'lat': 10.0, 'lon': 10.0, 'pinsrc': 'https://example.org/x'}], gather=lambda c, pid: ({**{s: {'result': 'found', 'detail': 'ok'} for s in tuple(contracts.PLACE_REQUIRED) + ('picture',)}, 'story': {'result': 'missing', 'detail': 'flagged'}}, PT.place(pid, imgwiki='Brand New Article'), lambda: None))
        self.assertEqual(res[0]['status'], 'added')   # owner 10 Dec: no story is missing data, not bad data

    def test_no_key_is_a_missing_step(self):
        self.assertEqual(self.run_step([], key='')[2]['result'], 'missing')

    def test_a_draft_the_checks_reject_is_refused(self):
        step = self.run_step([{'answer': {'story': 's', 'matters': 'm'}, 'model': 'w'}], check='a number is not in the source')[2]
        self.assertEqual(step['result'], 'missing'); self.assertIn('rejected by the checks', step['detail'])

    def test_a_draft_the_judge_flags_is_refused_with_the_draft_in_the_detail(self):
        step = self.run_step([{'answer': {'story': 'The story.', 'matters': 'Why.'}, 'model': 'w'}, {'answer': {'verdict': 'flag', 'problems': ['a claim the text does not support']}, 'model': 'j'}])[2]
        self.assertEqual(step['result'], 'missing'); self.assertIn('judge flagged', step['detail']); self.assertIn('The story.', step['detail'])

    def test_the_story_step_leaves_the_place_as_it_was(self):
        import copy, llm, gemini_stories as g
        from unittest import mock
        place = self.place(); before = copy.deepcopy(place)
        with mock.patch.object(llm, 'complete', return_value={'error': 'busy'}), mock.patch.object(g, 'check', return_value=None), mock.patch('research.build', side_effect=lambda e, pid: RT):
            A.story_step(place, species.table(self.d), 'k', False, 'ilbrandnew')
        self.assertEqual(place, before)   # the live run of 1 Dec refused Kankakee because the joined nodes (names, no sp) were left on the place

    def test_a_draft_the_judge_passes_is_found(self):
        entry, text, step = self.run_step([{'answer': {'story': 'The story.', 'matters': 'Why.'}, 'model': 'w'}, {'answer': {'verdict': 'ok', 'problems': []}, 'model': 'j'}])
        self.assertEqual((step['result'], entry['story'], entry['matters'], text), ('found', 'The story.', 'Why.', RT))

    def test_a_live_run_is_capped(self):
        import io, contextlib
        items = json.dumps([{'name': 'P%d' % i, 'state': 'IL', 'lat': 1, 'lon': 1, 'pinsrc': 'https://example.org/x'} for i in range(A.MAX_LIVE + 1)]); f = os.path.join(self.d, 'c.json'); open(f, 'w').write(items)
        with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(A.main(['--file', f]), 1)


class CiteArticleTests(unittest.TestCase):
    def test_the_found_article_gets_the_day_it_was_read(self):
        place = {'sources': [{'title': 'Wikipedia: Sirmilik', 'url': 'x', 'at': 'unknown'}, {'title': 'GBIF: x', 'at': '2026-01-01'}]}
        A.cite_article(place, 'Sirmilik National Park', '2026-12-24', 123)
        self.assertEqual(place['sources'][0], {'title': 'Wikipedia: Sirmilik National Park', 'url': 'https://en.wikipedia.org/wiki/Sirmilik_National_Park', 'at': '2026-12-24', 'rev': 123})
        self.assertEqual(place['sources'][1], {'title': 'GBIF: x', 'at': '2026-01-01'})


class Recorded(PT.Base):
    def test_a_species_with_no_record_inside_the_outline_is_left_out(self):
        tab = species.table(self.d); sid = 'ss00-x'
        place = {'nodes': [{'id': 'a', 'sp': sid}, {'id': 'c', 'sp': 'none'}], 'raw': [['c', 'a', 'r']], 'ev': {'c>a': ['g']}, 'tip': {'id': 'a'}}
        found, none = A.keep_recorded(place, [], self.d, evidence=lambda p, r, root: ({}, [tab[sid]['latin']]))
        self.assertEqual((place['nodes'], place['raw'], place['ev'], none), ([], [], {}, [tab[sid]['latin']])); self.assertNotIn('tip', place)


class Sizes(unittest.TestCase):
    def test_the_large_copy_is_stored_with_the_small_one(self):   # #2353
        calls = []
        class W:
            def put(self, pid, entry, jpg): calls.append(('put', pid, sorted(entry), jpg))
            def put_large(self, pid, webp): calls.append(('large', pid, webp))
            def commit(self): calls.append(('commit',))
        A.put_picture(W(), 'x', {'a': 'b', 'large': b'L'}, b'S')
        self.assertEqual(calls, [('put', 'x', ['a'], b'S'), ('large', 'x', b'L'), ('commit',)])


class PromoteAddedTests(unittest.TestCase):
    RES = [{'id': 'a', 'status': 'added'}, {'id': None, 'status': 'refused'}, {'id': 'b', 'status': 'added'}]

    def test_only_the_added_places_are_checked_for_main(self):
        seen = []
        out = A.promote_added('.', self.RES, run=lambda root, ids, budget=None: seen.extend(ids) or [{'id': 'a', 'promoted': True}])
        self.assertEqual(seen, ['a', 'b']); self.assertEqual(out, [{'id': 'a', 'promoted': True}])

    def test_nothing_added_checks_nothing_and_a_failure_keeps_the_add(self):
        def boom(*a, **k): raise RuntimeError('GBIF down')
        self.assertEqual(A.promote_added('.', [{'id': None, 'status': 'refused'}], run=boom), [])
        self.assertEqual(A.promote_added('.', self.RES, run=boom)[0]['status'], 'not checked')


if __name__ == '__main__': unittest.main()
