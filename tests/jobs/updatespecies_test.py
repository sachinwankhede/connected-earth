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
        sp5 = ['ss%02d-x' % i for i in range(5)] * 3
        RT.w(self.d, 'data/places/p1.json', PT.place('p1', imgwiki='First Article', nodes=PT.nodes(14, sp5)))   # a chain of links, not a star: no node hangs on the species that leaves alone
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

    def test_a_node_left_with_no_link_leaves_too(self):
        e = PT.place('p6', imgwiki='Sixth Article', nodes=PT.nodes(14, ['ss%02d-x' % i for i in range(5)] * 3)); ids = [n['id'] for n in e['nodes']]
        gone = next(n['id'] for n in e['nodes'] if n['sp'] == 'ss00-x'); other = 'n13'
        e['raw'] = [[gone, other]] + [[a, b] for a, b in PT.LINKS if other not in (a, b) and gone not in (a, b)]   # n13 is linked only to a node of the species that leaves
        e['ev'] = {'%s>%s' % (a, b): ['gs'] for a, b in e['raw']}
        RT.w(self.d, 'data/places/p6.json', e); RT.w(self.d, 'photos/places/places.json', {'p5': {'f': 'p5.jpg'}, 'p1': {'f': 'p1.jpg'}, 'p6': {'f': 'p6.jpg'}})
        res = U.run(self.d, [{'sid': 'ss00-x', 'set': {'stage': 'pilot'}, 'remove_nodes': True}], dry=False)
        self.assertNotEqual(res[0]['status'], 'refused', res[0])
        out = P.Places(self.d).places['p6']; linked = {x for r in out['raw'] for x in r[:2]}
        self.assertNotIn(other, [n['id'] for n in out['nodes']])
        self.assertEqual([n['id'] for n in out['nodes'] if n['id'] not in linked], [])   # N3 holds

    def test_a_place_whose_whole_web_hangs_on_the_species_refuses_the_line_and_is_not_left_with_unlinked_nodes(self):
        e = PT.place('p7', imgwiki='Seventh Article', nodes=PT.nodes(10)); e['raw'] = [['n%d' % i, 'n0'] for i in range(1, 10)]; e['ev'] = {'n%d>n0' % i: ['gs'] for i in range(1, 10)}
        RT.w(self.d, 'data/places/p7.json', e); RT.w(self.d, 'photos/places/places.json', {'p5': {'f': 'p5.jpg'}, 'p1': {'f': 'p1.jpg'}, 'p7': {'f': 'p7.jpg'}})
        res = U.run(self.d, [{'sid': 'ss00-x', 'set': {'stage': 'pilot'}, 'remove_nodes': True}], dry=False)
        self.assertEqual(res[0]['status'], 'refused'); self.assertEqual(len(P.Places(self.d).places['p7']['nodes']), 10)



class Retaxonomy(PT.Base):
    class Src:
        def __init__(self, ok): self.ok = ok
        def taxonomy(self, cand): return ({'rank': 'GENUS', 'key': 7, 'match': 'exact', 'gname': cand['latin']}, '') if self.ok else (None, 'confidence 60')

    def test_an_accepted_match_is_written_and_a_dry_run_writes_nothing(self):
        path = os.path.join(self.d, 'data/species/taxonomy.json')
        before = open(path).read() if os.path.exists(path) else ''
        r = U.run(self.d, [{'sid': 'ss00-x', 'retaxonomy': True}], dry=True, src=self.Src(True))[0]
        self.assertEqual((r['status'], r['key']), ('updated', 7)); self.assertEqual(open(path).read() if os.path.exists(path) else '', before)
        r = U.run(self.d, [{'sid': 'ss00-x', 'retaxonomy': True}], dry=False, src=self.Src(True))[0]
        self.assertEqual(json.load(open(path))['ss00-x']['key'], 7)
        self.assertEqual(U.R.Rows(self.d).tab['ss00-x']['tax']['key'], 7)   # and the row carries it (#1802)
        self.assertEqual(U.run(self.d, [{'sid': 'ss00-x', 'retaxonomy': True}], dry=False, src=self.Src(True))[0]['status'], 'unchanged')   # already there: not looked up again

    def test_a_doubtful_match_writes_nothing_and_says_why(self):
        r = U.run(self.d, [{'sid': 'ss01-x', 'retaxonomy': True}], dry=False, src=self.Src(False))[0]
        self.assertEqual(r['status'], 'refused'); self.assertIn('confidence 60', r['errors'][0])
        p = os.path.join(self.d, 'data/species/taxonomy.json'); self.assertFalse(os.path.exists(p) and 'ss01-x' in json.load(open(p)))

    def test_only_a_taxon_row_has_taxonomy(self):
        self.assertEqual(U.run(self.d, [{'sid': 'nosuchrow', 'retaxonomy': True}], dry=True, src=self.Src(True))[0]['status'], 'refused')


class Repage(PT.Base):
    class Src:
        def __init__(self, text, latin='Taxus ss00', raw='raw extract'): self.t, self.l, self.raw = text, latin, raw
        def summary(self, title):
            import addspecies as A
            return A.summary_of(self.t)
        def latin(self, title): return self.l

    def row(self): return json.load(open(os.path.join(self.d, 'data/species/rows/ss/ss00-x.json')))

    def test_the_page_and_its_summary_are_set_together_and_a_dry_run_writes_nothing(self):
        lat = self.row()['latin']; txt = 'The %s is a species of tree that grows in cool, damp woods across the region.' % lat.split()[-1]
        r = U.run(self.d, [{'sid': 'ss00-x', 'page': 'Right page'}], dry=True, src=self.Src(txt, lat))[0]
        self.assertEqual(r['status'], 'updated'); self.assertNotEqual(self.row().get('wiki'), 'Right page')
        r = U.run(self.d, [{'sid': 'ss00-x', 'page': 'Right page'}], dry=False, src=self.Src(txt, lat))[0]
        self.assertEqual(r['status'], 'updated', r); row = self.row(); self.assertEqual((row['wiki'], row['about']), ('Right page', txt))
        self.assertEqual(json.load(open(os.path.join(self.d, 'data/species/about.json')))['Right page'], txt)   # the raw extract, as fetched

    def test_a_summary_with_only_the_common_name_passes_when_wikidata_says_the_page_is_that_taxon(self):   # the prairie rattlesnake, gizzard shad and southern rock agama pages (17 Dec)
        lat = self.row()['latin']; txt = 'The prairie rattlesnake is a venomous pit viper native to the western United States and southwestern Canada.'
        r = U.run(self.d, [{'sid': 'ss00-x', 'page': 'Common name page'}], dry=True, src=self.Src(txt, lat))[0]; self.assertEqual(r['status'], 'updated', r)
        r = U.run(self.d, [{'sid': 'ss00-x', 'page': 'Common name page'}], dry=True, src=self.Src(txt, 'Another taxon'))[0]; self.assertEqual(r['status'], 'refused', r)

    def test_a_text_that_is_not_about_the_species_says_which_phrase_tripped(self):
        r = U.run(self.d, [{'sid': 'ss00-x', 'page': 'P'}], dry=True, src=self.Src('Silver fir is a common name for multiple trees and may refer to: the following.'))[0]
        self.assertEqual(r['status'], 'refused'); self.assertIn("matched 'may refer to'", r['errors'][0])

    def test_a_disambiguation_page_a_neighbour_and_a_page_about_another_taxon_are_refused(self):
        lat = self.row()['latin']; before = json.dumps(self.row(), sort_keys=True)
        for src in (self.Src('Silver fir is a common name for multiple trees and may refer to: the following.'), self.Src('A long text about another animal that never names the species at all here.', None), self.Src('The %s is a species of tree that grows in cool damp woods across the region.' % lat.split()[-1], 'Other taxon')):
            r = U.run(self.d, [{'sid': 'ss00-x', 'page': 'Wrong page'}], dry=False, src=src)[0]
            self.assertEqual(r['status'], 'refused', r)
        self.assertIn('it starts: A long text', r['errors'][0]) if 'another animal' in src.t else None   # a refusal shows how the text begins
        self.assertEqual(json.dumps(self.row(), sort_keys=True), before)
        self.assertEqual(U.run(self.d, [{'sid': 'nosuchrow', 'page': 'X'}], dry=True, src=self.Src('x'))[0]['status'], 'refused')


class DropSpecies(ToPilot):
    def test_without_takes_the_nodes_and_their_links_out_and_nothing_dangles(self):
        ch, err = self.pl.without('p1', ['ss04-x']); self.assertIsNone(err)
        ids = {n['id'] for n in ch['nodes']}
        self.assertTrue(all(n['sp'] != 'ss04-x' for n in ch['nodes']))
        self.assertTrue(all(a in ids and b in ids for a, b in ch['raw']))
        self.assertTrue(all(k.split('>')[0] in ids and k.split('>')[-1] in ids for k in ch['ev']))

    def test_a_dry_run_writes_nothing_and_a_place_that_would_fall_below_a_floor_is_refused(self):
        import updateplaces as UP
        before = open(os.path.join(self.d, 'data/places/p1.json')).read()
        r = UP.run(self.d, [{'id': 'p1', 'drop_species': ['ss00-x', 'ss01-x', 'ss02-x']}], dry=True)[0]
        self.assertEqual(open(os.path.join(self.d, 'data/places/p1.json')).read(), before)
        r = UP.run(self.d, [{'id': 'p1', 'drop_species': ['ss00-x', 'ss01-x', 'ss02-x', 'ss03-x', 'ss04-x']}], dry=False)[0]
        self.assertEqual(r['status'], 'refused'); self.assertEqual(open(os.path.join(self.d, 'data/places/p1.json')).read(), before)

    def test_the_tip_cannot_be_dropped_and_a_missing_place_is_refused(self):
        import updateplaces as UP
        pl = P.Places(self.d); tipnode = pl.places['p1']['nodes'][0]
        pl.places['p1']['tip'] = {'id': tipnode['id']}
        ch, err = pl.without('p1', [tipnode['sp']]); self.assertIn('tip', err)
        self.assertEqual(UP.run(self.d, [{'id': 'nosuch', 'drop_species': ['ss00-x']}], dry=True)[0]['status'], 'refused')

    def test_a_row_a_place_used_before_the_run_and_none_uses_after_moves_to_pilot_and_a_row_never_used_stays(self):
        import updateplaces as UP
        used = UP._used(self.d); path = lambda sid: os.path.join(self.d, 'data/species/rows/ss/%s.json' % sid)
        self.assertIn('ss04-x', used)
        before = used | {'ss03-x'}   # as if ss04 had been used before and is not now; ss03 is used now and stays
        orig = UP._used; UP._used = lambda root, _u=used - {'ss04-x'}: _u   # the place no longer uses ss04
        try: UP._unused_to_pilot(self.d, before)
        finally: UP._used = orig
        self.assertEqual(json.load(open(path('ss04-x'))).get('stage'), 'pilot')
        self.assertNotEqual(json.load(open(path('ss00-x'))).get('stage'), 'pilot')

if __name__ == '__main__': unittest.main()
