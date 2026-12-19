#!/usr/bin/env python3
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'jobs')); sys.path.insert(0, os.path.join(ROOT, 'lib')); sys.path.insert(0, os.path.join(ROOT, 'build'))
import recheck as rc, speciessource as ss

def tree(about=None, cons=None):
    r = tempfile.mkdtemp(); sp = os.path.join(r, 'data', 'species'); os.makedirs(sp)
    json.dump(about or {}, open(os.path.join(sp, 'about.json'), 'w')); json.dump(cons or {}, open(os.path.join(sp, 'conservation.json'), 'w'))
    return r

def page(title, text, rev): return {'title': title, 'extract': text, 'revisions': [{'revid': rev}]}
def api(*pages, redirects=None):
    q = {'pages': {str(i): p for i, p in enumerate(pages)}}
    if redirects: q['redirects'] = [{'from': a, 'to': b} for a, b in redirects]
    return lambda url: {'query': q}

ROWS = {'a1': {'name': 'Aardwolf', 'wiki': 'Aardwolf', 'latin': 'Proteles cristatus'}, 'b1': {'name': 'Serviceberry', 'wiki': 'Amelanchier', 'latin': 'Amelanchier alnifolia'}}

class About(unittest.TestCase):
    def test_a_sentence_still_at_the_start_of_the_page_is_stamped_with_its_revision(self):
        r = tree({'Aardwolf': 'The aardwolf is a hyaenid.'})
        c, ex = rc.recheck_about(r, api(page('Aardwolf', 'The aardwolf is a hyaenid. It eats termites. Later text.', 77)), '2026-12-18', 0, False, ROWS)
        self.assertEqual(c['same'], 1); self.assertEqual(json.load(open(ss.path(r))), {'Aardwolf': {'rev': 77, 'at': '2026-12-18'}})

    def test_a_changed_sentence_is_listed_and_never_overwritten_or_stamped(self):
        r = tree({'Aardwolf': 'The aardwolf is a hyaenid.'}); rc.recheck_about(r, api(page('Aardwolf', 'A completely different lead.', 78)), '2026-12-18', 0, False, ROWS)
        self.assertFalse(os.path.exists(ss.path(r))); self.assertEqual(json.load(open(os.path.join(r, 'data/species/about.json')))['Aardwolf'], 'The aardwolf is a hyaenid.')
        self.assertEqual(json.load(open(os.path.join(r, 'data/audit/about_recheck.json')))['Aardwolf']['why'], 'differs')

    def test_a_missing_page_and_no_answer_are_counted_and_not_stamped(self):
        r = tree({'Gone': 'x y.', 'Other': 'z.'})
        c, _ = rc.recheck_about(r, api({'title': 'Gone', 'missing': ''}), '2026-12-18', 0, False, ROWS); self.assertEqual((c['no page'], c['no answer']), (2, 0)); self.assertFalse(os.path.exists(ss.path(r)))   # Gone is missing; Other is not in the answer at all
        c, _ = rc.recheck_about(r, lambda u: None, '2026-12-18', 0, False, ROWS); self.assertEqual(c['no answer'], 2)

    def test_a_redirect_is_followed_and_only_values_without_a_revision_are_read(self):
        r = tree({'Old name': 'The aardwolf is a hyaenid.', 'Done': 'd.'}); ss.stamp(r, 'Done', 5, '2026-12-01')
        asked = []
        get = lambda u: (asked.append(u), {'query': {'redirects': [{'from': 'Old name', 'to': 'Aardwolf'}], 'pages': {'1': page('Aardwolf', 'The aardwolf is a hyaenid. More.', 9)}}})[1]
        c, _ = rc.recheck_about(r, get, '2026-12-18', 0, False, ROWS); self.assertEqual(c['same'], 1); self.assertEqual(len(asked), 1); self.assertNotIn('Done', asked[0])
        self.assertEqual(json.load(open(ss.path(r)))['Old name']['rev'], 9)

    def test_a_name_missing_from_its_page_is_listed(self):
        r = tree({'Aardwolf': 'The aardwolf is a hyaenid.'}); rows = {'a1': {'name': 'Earth wolf pup', 'wiki': 'Aardwolf'}}
        c, _ = rc.recheck_about(r, api(page('Aardwolf', 'The aardwolf is a hyaenid. More.', 7)), '2026-12-18', 0, False, rows)
        self.assertEqual(c['name not in page'], 1); self.assertIn('a1', json.load(open(os.path.join(r, 'data/audit/name_recheck.json'))))
        r2 = tree({'Aardwolf': 'The aardwolf is a hyaenid.'}); c, _ = rc.recheck_about(r2, api(page('Aardwolf', 'The aardwolf is a hyaenid. More.', 7)), '2026-12-18', 0, False, ROWS); self.assertEqual(c['name not in page'], 0)

    def test_a_dry_run_writes_nothing_and_max_limits_the_run(self):
        r = tree({'Aardwolf': 'The aardwolf is a hyaenid.', 'Zed': 'z.'}); c, _ = rc.recheck_about(r, api(page('Aardwolf', 'The aardwolf is a hyaenid. x', 1)), '2026-12-18', 1, True, ROWS)
        self.assertEqual(c['same'], 1); self.assertFalse(os.path.exists(ss.path(r))); self.assertFalse(os.path.exists(os.path.join(r, 'data', 'audit')))

def bind(name, code, item='Q1'):
    return {'n': {'value': name}, 'i': {'value': 'http://www.wikidata.org/entity/' + item}, 's': {'value': 'http://www.wikidata.org/entity/' + code}}

class Conservation(unittest.TestCase):
    def test_same_gets_a_date_differs_and_gone_are_listed_and_left_alone(self):
        cons = {'a1': {'c': 'LC', 'q': 'Q1'}, 'b1': {'c': 'LC', 'q': 'Q2'}}; r = tree(cons=cons)
        ask = lambda names: [bind('Proteles cristatus', 'Q211005', 'Q1')]   # a1 same; b1 not found now
        c, _ = rc.recheck_conservation(r, ask, '2026-12-18', 0, False, ROWS, pause=0); self.assertEqual((c['same'], c['gone'], c['differs']), (1, 1, 0))
        got = json.load(open(os.path.join(r, 'data/species/conservation.json'))); self.assertEqual(got['a1'], {'c': 'LC', 'q': 'Q1', 'at': '2026-12-18'}); self.assertNotIn('at', got['b1'])
        self.assertEqual(json.load(open(os.path.join(r, 'data/audit/conservation_recheck.json')))['b1']['why'], 'Wikidata has no status now')
        ask2 = lambda names: [bind('Amelanchier alnifolia', 'Q278113', 'Q9')]
        c, _ = rc.recheck_conservation(r, ask2, '2026-12-19', 0, False, ROWS, pause=0); self.assertEqual(c['differs'], 1); self.assertNotIn('at', json.load(open(os.path.join(r, 'data/species/conservation.json')))['b1'])

    def test_no_answer_and_dry_run_change_nothing(self):
        r = tree(cons={'a1': {'c': 'LC', 'q': 'Q1'}}); c, _ = rc.recheck_conservation(r, lambda n: None, '2026-12-18', 0, False, ROWS, pause=0); self.assertEqual(c['no answer'], 1)
        c, _ = rc.recheck_conservation(r, lambda n: [bind('Proteles cristatus', 'Q211005', 'Q1')], '2026-12-18', 0, True, ROWS, pause=0); self.assertEqual(c['same'], 1)
        self.assertNotIn('at', json.load(open(os.path.join(r, 'data/species/conservation.json')))['a1'])


class FillAboutFrom(unittest.TestCase):
    def test_sets_only_stamped_rows_with_a_sentence(self):
        rows = {'a': {'sid': 'a', 'sk': 'taxon', 'wiki': 'A', 'about': 'x' * 40}, 'b': {'sid': 'b', 'sk': 'taxon', 'wiki': 'B', 'about': 'y' * 40}, 'c': {'sid': 'c', 'sk': 'taxon', 'wiki': 'A'}, 'd': {'sid': 'd', 'sk': 'resource', 'wiki': 'A', 'about': 'z'}}
        import tempfile, json
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'species')); json.dump({'A': {'rev': 7, 'at': '2026-12-18'}}, open(os.path.join(d, 'data', 'species', 'about_source.json'), 'w'))
        self.assertEqual(rc.fill_about_from(d, dry=True, rows=rows), (1, 1, 1)); self.assertNotIn('aboutFrom', rows['a'])

class FillTax(unittest.TestCase):
    def test_copies_taxon_entries_only(self):
        rows = {'a': {'sid': 'a', 'sk': 'taxon'}, 'b': {'sid': 'b', 'sk': 'taxon', 'tax': {'key': 1}}, 'c': {'sid': 'c', 'sk': 'group'}, 'd': {'sid': 'd', 'sk': 'taxon'}}
        tax = {'a': {'key': 1, 'at': '2026-11-04', 'src': 'gbif'}, 'b': {'key': 1}, 'c': {'key': 2}}
        self.assertEqual(rc.fill_tax('.', dry=True, rows=rows, tax=tax), (1, 1))

    def test_a_match_that_is_gone_is_cleared_from_the_row(self):   # a group, or a taxon whose entry was dropped
        rows = {'g': {'sid': 'g', 'sk': 'group', 'tax': {'key': 1}}, 'b': {'sid': 'b', 'sk': 'taxon', 'tax': {'key': 1}}, 'c': {'sid': 'c', 'sk': 'group'}}
        self.assertEqual(rc.fill_tax('.', dry=True, rows=rows, tax={}), (2, 1))



class FillCons(unittest.TestCase):   # #1802 stage 3
    def test_the_status_goes_into_the_row_and_a_gone_one_is_cleared(self):
        c = {'c': 'LC', 'q': 'Q1', 'at': '2026-12-18'}
        rows = {'a': {'sid': 'a', 'sk': 'taxon'}, 'b': {'sid': 'b', 'sk': 'taxon', 'cons': c}, 'g': {'sid': 'g', 'sk': 'group', 'cons': c}, 'd': {'sid': 'd', 'sk': 'taxon'}}
        self.assertEqual(rc.fill_cons('.', dry=True, rows=rows, cons={'a': c, 'b': c}), (2, 1))   # a is set, g (a group) is cleared; d has no status
        rows['d']['cons'] = {'none': True, 'at': '2026-12-19'}
        self.assertEqual(rc.fill_cons('.', dry=True, rows=rows, cons={'a': c, 'b': c}), (2, 1))   # "asked, no status" is left alone

    def test_unasked_taxa_are_asked_and_the_row_gets_a_status_or_none(self):
        import rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d); tab = species.table(d)
        RT.w(d, 'data/species/rows/ss/ss00-x.json', dict(RT.row('ss00-x', 'Aardwolf', 'Aardwolf', latin='Proteles cristatus', tl=3)), indent=1)
        RT.w(d, 'data/species/rows/ss/ss01-x.json', dict(RT.row('ss01-x', 'Serviceberry', 'Amelanchier', latin='Amelanchier alnifolia', tl=1)), indent=1)
        ask = lambda names: [bind('Proteles cristatus', 'Q211005', 'Q1')]
        c, ids = rc.ask_unasked(d, ask, '2026-12-19', 0, True, pause=0); self.assertEqual(c['status'] + c['none'], len(ids)); self.assertNotIn('cons', species.table(d)['ss00-x'])   # a dry run writes nothing
        c, ids = rc.ask_unasked(d, ask, '2026-12-19', 0, False, pause=0); t = species.table(d)
        self.assertEqual(t['ss00-x']['cons'], {'c': 'LC', 'q': 'Q1', 'at': '2026-12-19'}); self.assertEqual(t['ss01-x']['cons'], {'none': True, 'at': '2026-12-19'})
        self.assertEqual(rc.ask_unasked(d, ask, '2026-12-20', 0, False, pause=0)[1], [])   # asked once: not asked again

class RetireTaxonomy(unittest.TestCase):   # #1802 stage 2d
    def _root(self, row_tax):
        import tempfile
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'species', 'rows', 'ab'))
        json.dump({'sid': 'abc', 'sk': 'taxon', 'latin': 'A b', 'name': 'AB', 'wiki': 'A b', 'tl': 2, 'ic': 'x', 'desc': 'd', 'about': 'x', **({'tax': row_tax} if row_tax else {})}, open(os.path.join(d, 'data', 'species', 'rows', 'ab', 'abc.json'), 'w'))
        json.dump({'abc': {'key': 1, 'at': '2026-12-19', 'src': 'gbif'}}, open(os.path.join(d, 'data', 'species', 'taxonomy.json'), 'w')); return d

    def test_the_file_goes_only_when_every_entry_is_in_its_row(self):
        same = {'key': 1, 'at': '2026-12-19', 'src': 'gbif'}
        d = self._root(dict(same, key=2)); f = os.path.join(d, 'data', 'species', 'taxonomy.json')
        self.assertEqual(rc.retire_taxonomy(d, dry=False), (1, ['abc'])); self.assertTrue(os.path.exists(f))   # differs: nothing removed
        d = self._root(None); self.assertEqual(rc.retire_taxonomy(d, dry=False)[1], ['abc'])   # no tax in the row: nothing removed
        d = self._root(same); f = os.path.join(d, 'data', 'species', 'taxonomy.json')
        self.assertEqual(rc.retire_taxonomy(d, dry=True), (1, [])); self.assertTrue(os.path.exists(f))   # a dry run removes nothing
        self.assertEqual(rc.retire_taxonomy(d, dry=False), (1, [])); self.assertFalse(os.path.exists(f))
        self.assertEqual(rc.retire_taxonomy(d, dry=False), (0, []))   # already gone

if __name__ == '__main__': unittest.main()
