#!/usr/bin/env python3
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'jobs')); sys.path.insert(0, os.path.join(ROOT, 'lib')); sys.path.insert(0, os.path.join(ROOT, 'build'))
import recheck as rc, speciessource as ss

def tree(about=None, cons=None):
    r = tempfile.mkdtemp(); sp = os.path.join(r, 'data', 'species'); os.makedirs(sp)
    json.dump(about or {}, open(os.path.join(sp, 'about.json'), 'w'))
    return r

def page(title, text, rev): return {'title': title, 'extract': text, 'revisions': [{'revid': rev}]}
def api(*pages, redirects=None):
    q = {'pages': {str(i): p for i, p in enumerate(pages)}}
    if redirects: q['redirects'] = [{'from': a, 'to': b} for a, b in redirects]
    return lambda url: {'query': q}

ROWS = {'a1': {'name': 'Aardwolf', 'wiki': 'Aardwolf', 'latin': 'Proteles cristatus'}, 'b1': {'name': 'Serviceberry', 'wiki': 'Amelanchier', 'latin': 'Amelanchier alnifolia'}}

def bind(name, code, item='Q1'):
    return {'n': {'value': name}, 'i': {'value': 'http://www.wikidata.org/entity/' + item}, 's': {'value': 'http://www.wikidata.org/entity/' + code}}

def crows(**cons):
    """Rows a1 (Aardwolf) and b1 (Serviceberry) with the given `cons` each (#1802 stage 3: the status lives in the row)."""
    return {k: dict(ROWS[k], sid=k, sk='taxon', **({'cons': cons[k]} if k in cons else {})) for k in ROWS}

class Conservation(unittest.TestCase):
    def test_same_gets_a_date_differs_and_gone_are_listed_and_left_alone(self):
        import tempfile, rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/a1/a1.json', dict(RT.row('a1', 'Aardwolf', 'Aardwolf', latin='Proteles cristatus', tl=3), cons={'c': 'LC', 'q': 'Q1'}), indent=1)
        RT.w(d, 'data/species/rows/b1/b1.json', dict(RT.row('b1', 'Serviceberry', 'Amelanchier', latin='Amelanchier alnifolia', tl=1), cons={'c': 'LC', 'q': 'Q2'}), indent=1)
        ask = lambda names: [bind('Proteles cristatus', 'Q211005', 'Q1')]   # a1 same; b1 not found now
        c, _ = rc.recheck_conservation(d, ask, '2026-12-18', 0, False, None, pause=0); self.assertEqual((c['same'], c['gone'], c['differs']), (1, 1, 0))
        t = species.table(d); self.assertEqual(t['a1']['cons'], {'c': 'LC', 'q': 'Q1', 'at': '2026-12-18'}); self.assertNotIn('at', t['b1']['cons'])
        self.assertEqual(json.load(open(os.path.join(d, 'data/audit/conservation_recheck.json')))['b1']['why'], 'Wikidata has no status now')
        ask2 = lambda names: [bind('Amelanchier alnifolia', 'Q278113', 'Q9')]
        c, _ = rc.recheck_conservation(d, ask2, '2026-12-19', 0, False, None, pause=0); self.assertEqual(c['differs'], 1); self.assertNotIn('at', species.table(d)['b1']['cons'])

    def test_no_answer_and_dry_run_change_nothing(self):
        rows = crows(a1={'c': 'LC', 'q': 'Q1'}); c, _ = rc.recheck_conservation('.', lambda n: None, '2026-12-18', 0, False, rows, pause=0); self.assertEqual(c['no answer'], 1)
        c, _ = rc.recheck_conservation('.', lambda n: [bind('Proteles cristatus', 'Q211005', 'Q1')], '2026-12-18', 0, True, rows, pause=0); self.assertEqual(c['same'], 1)
        self.assertNotIn('at', rows['a1']['cons'])

class DropAbout(unittest.TestCase):   # #1968: the combined sentence files go once every sentence and stamp is on its row
    def _tree(self, row_about, stamp_rev, rowrev):
        import rows_test as RT
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/a1/a1.json', dict(RT.row('a1', 'Calla', 'Calla', sk='group', latin='Calla', about=row_about, aboutFrom={'title': 'Calla', 'rev': rowrev, 'at': '2026-12-19'} if row_about else None)), indent=1)
        json.dump({'Calla': 'Calla is a genus of flowering plants in the family Araceae.', 'Orphan': 'x'}, open(os.path.join(d, 'data', 'species', 'about.json'), 'w'))
        json.dump({'Calla': {'rev': stamp_rev, 'at': '2026-12-19'}}, open(os.path.join(d, 'data', 'species', 'about_source.json'), 'w'))
        return d
    def test_removes_both_files_when_every_row_holds_its_sentence_and_stamp(self):
        d = self._tree('Calla is a genus of flowering plants in the family Araceae.', 77, 77)
        self.assertEqual(rc.drop_about_files(d, dry=True), (2, [])); self.assertTrue(os.path.exists(os.path.join(d, 'data/species/about.json')))   # a dry run removes nothing
        self.assertEqual(rc.drop_about_files(d, dry=False), (2, [])); self.assertFalse(os.path.exists(os.path.join(d, 'data/species/about.json'))); self.assertFalse(os.path.exists(os.path.join(d, 'data/species/about_source.json')))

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

class NameSources(unittest.TestCase):   # #1799: where is a name shown?
    def test_a_redirect_or_a_wikidata_name_is_a_source_and_the_rest_is_left(self):
        listed = {'a': {'name': 'Bastard oak', 'page': 'Quercus sinuata'}, 'b': {'name': 'Mexican juniper', 'page': 'Juniperus ashei'}, 'c': {'name': 'Fir and juniper', 'page': 'Abies spectabilis'}, 'd': {'name': 'Elsewhere', 'page': 'Quercus sinuata'}}
        def get(url):
            if 'prop=extracts' in url: return {'query': {'pages': {'1': {'title': 'Abies spectabilis', 'extract': 'The tree is also called Fir and juniper in some books.'}}}}
            if 'vernacularNames' in url: return {'results': [{'language': 'eng', 'vernacularName': 'Elsewhere'}]}
            if 'prop=pageprops' in url: return {'query': {'pages': {'1': {'title': 'Juniperus ashei', 'pageprops': {'wikibase_item': 'Q9'}}, '2': {'title': 'Abies spectabilis', 'pageprops': {'wikibase_item': 'Q8'}}}}}
            if 'wbgetentities' in url: return {'entities': {'Q9': {'aliases': {'en': [{'value': 'Mexican Juniper'}]}}, 'Q8': {'claims': {'P1843': [{'mainsnak': {'datavalue': {'value': {'language': 'en', 'text': 'Himalayan fir'}}}}]}}}}
            return {'query': {'redirects': [{'from': 'Bastard oak', 'to': 'Quercus sinuata'}, {'from': 'Elsewhere', 'to': 'Other page'}]}}
        found, left = rc.name_sources('.', get, listed=listed, rows={'d': {'tax': {'key': 7}}})
        self.assertEqual({k: v['src'] for k, v in found.items()}, {'a': 'wikipedia-redirect', 'b': 'wikidata', 'c': 'wikipedia-page', 'd': 'gbif'})
        self.assertEqual(found['a']['link'], 'https://en.wikipedia.org/w/index.php?title=Bastard_oak&redirect=no'); self.assertEqual(found['b']['link'], 'https://www.wikidata.org/wiki/Q9')
        self.assertEqual(found['d']['link'], 'https://www.gbif.org/species/7'); self.assertEqual(left, {})

class FillNameFrom(unittest.TestCase):   # #1799
    def test_the_row_gets_where_its_name_is_shown(self):
        import tempfile, rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/a1/a1.json', dict(RT.row('a1', 'Bastard oak', 'Quercus sinuata', latin='Quercus sinuata', tl=1)), indent=1)
        RT.w(d, 'data/audit/name_recheck.json', {'a1': {'name': 'Bastard oak', 'page': 'Quercus sinuata', 'at': '2026-12-18'}, 'zz': {'name': 'Gone', 'page': 'Nowhere', 'at': '2026-12-18'}}, indent=0)
        get = lambda url: {'query': {'redirects': [{'from': 'Bastard oak', 'to': 'Quercus sinuata'}]}}
        n0, left = rc.fill_name_from(d, get, '2026-12-19', 0, True); self.assertNotIn('nameFrom', species.table(d)['a1'])   # a dry run writes nothing
        n, left = rc.fill_name_from(d, get, '2026-12-19', 0, False); self.assertEqual(species.table(d)['a1']['nameFrom'], {'src': 'wikipedia-redirect', 'at': '2026-12-19'})   # no link stored: built from the name (#1852)
        self.assertEqual(rc.fill_name_from(d, get, '2026-12-20', 0, False)[0], 0)   # recorded once: not again
        import rows as rowlib; w = rowlib.Rows(d); w.update('a1', {'name': 'Other oak'}); self.assertNotIn('nameFrom', species.table(d)['a1'])   # a new name loses the old name's source

class NameLinks(unittest.TestCase):   # #1852
    def test_the_link_is_built_from_the_ids_and_not_stored(self):
        import tempfile, rows_test as RT, species, sourcelinks as sl
        d = tempfile.mkdtemp(); RT.build(d)
        nfs = {'a1': ('Selfheal', 'Prunella vulgaris', {'src': 'wikidata', 'link': 'https://www.wikidata.org/wiki/Q158469', 'at': '2026-12-18'}),
               'b2': ('Southern elephant seal', 'Southern elephant seal', {'src': 'wikipedia-title', 'link': 'https://en.wikipedia.org/wiki/Southern_elephant_seal', 'at': '2026-12-18'}),
               'c3': ('Giant sequoia', 'Sequoiadendron giganteum', {'src': 'wikipedia-redirect', 'link': 'https://en.wikipedia.org/w/index.php?title=Giant_sequoia&redirect=no', 'at': '2026-12-18'}),
               'd4': ('Mint', 'Pycnanthemum tenuifolium', {'src': 'gbif', 'link': 'https://www.gbif.org/species/2927347', 'at': '2026-12-18'})}
        for sid, (name, wiki, nf) in nfs.items(): RT.w(d, 'data/species/rows/%s/%s.json' % (sid, sid), dict(RT.row(sid, name, wiki, latin=wiki, nameFrom=nf)), indent=1)
        c0, h0 = rc.drop_name_links(d, True); self.assertEqual((c0, h0), (4, [])); self.assertIn('link', species.table(d)['a1']['nameFrom'])   # a dry run writes nothing
        c, h = rc.drop_name_links(d, False); t = species.table(d)
        self.assertEqual(t['a1']['nameFrom'], {'src': 'wikidata', 'at': '2026-12-18', 'id': 'Q158469'}); self.assertEqual(t['b2']['nameFrom'], {'src': 'wikipedia-title', 'at': '2026-12-18'})
        for sid, (name, wiki, nf) in nfs.items(): self.assertEqual(sl.name_link(t[sid]).split('?')[0].split('%27')[0].lower(), nf['link'].split('?')[0].lower())   # the same page as the stored link
        self.assertEqual(sl.name_link(t['d4']), 'https://www.gbif.org/species/2927347'); self.assertEqual(rc.drop_name_links(d, False)[0], 0)
        import rows as rowlib; w = rowlib.Rows(d); w.update('a1', {'nameFrom': {'src': 'wikidata', 'link': 'https://www.wikidata.org/wiki/Q1', 'at': '2026-12-19'}}); self.assertEqual(species.table(d)['a1']['nameFrom']['id'], 'Q1')   # the door stores no link

class RefreshAbout(unittest.TestCase):   # #1802 stage 4
    def test_a_sentence_with_no_source_is_read_again_and_recorded(self):
        import tempfile, rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/a1/a1.json', dict(RT.row('a1', 'Calla', 'Calla', sk='group', latin='Calla', about='Old sentence.')), indent=1)
        RT.w(d, 'data/species/rows/b2/b2.json', dict(RT.row('b2', 'Gone', 'Gone page', latin='Gone page', about='Another old sentence.')), indent=1)
        get = lambda url: {'query': {'pages': {'1': {'title': 'Calla', 'extract': 'Calla (Latin name or old name) is a genus of flowering plants in the family Araceae.', 'revisions': [{'revid': 77}]}, '2': {'title': 'Gone page', 'missing': ''}}}}
        c0, h0 = rc.refresh_about(d, get, '2026-12-19', 0, True); self.assertEqual(species.table(d)['a1']['about'], 'Old sentence.')   # a dry run writes nothing
        ch, held = rc.refresh_about(d, get, '2026-12-19', 0, False); r = species.table(d)['a1']
        self.assertEqual(r['about'], 'Calla is a genus of flowering plants in the family Araceae.'); self.assertEqual(r['aboutFrom'], {'title': 'Calla', 'rev': 77, 'at': '2026-12-19'})
        self.assertEqual(held['b2'][1], 'no-page'); self.assertEqual(species.table(d)['b2']['about'], 'Another old sentence.')   # a missing page leaves the old sentence alone
        self.assertEqual(rc.refresh_about(d, get, '2026-12-20', 0, False)[0], [])   # recorded once: not again

class RenameUnsourced(unittest.TestCase):   # #1799
    def test_a_species_whose_page_is_titled_by_its_latin_name_takes_it_and_the_rest_are_held(self):
        import tempfile, rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d)
        tx = {'rank': 'SPECIES', 'key': 1, 'at': '2026-12-01', 'src': 'gbif'}
        for sid, nm, lat, wk, t in (('a1', 'Wild oak', 'Quercus sinuata', 'Quercus sinuata', tx), ('b1', 'Screw pines', 'Pandanus', 'Pandanus', dict(tx, rank='GENUS')), ('c1', 'Odd name', 'Aus bus', 'Aus cus', tx)):
            RT.w(d, 'data/species/rows/%s/%s.json' % (sid, sid), dict(RT.row(sid, nm, wk, latin=lat, tl=1), tax=t), indent=1)
        RT.w(d, 'data/species/search_vocabulary.json', {'also_called': {}}, indent=0)
        get = lambda url: {'query': {'pages': {str(i): {'title': t} for i, t in enumerate(('Quercus sinuata', 'Pandanus', 'Aus cus'))}}}
        mine = lambda dd: {k: v for k, v in dd.items() if k in ('a1', 'b1', 'c1')}
        ch, held = rc.rename_unsourced(d, get, '2026-12-19', 0, True)
        self.assertEqual([c for c in ch if c[0] in ('a1', 'b1', 'c1')], [('a1', 'Wild oak', 'Quercus sinuata'), ('b1', 'Screw pines', 'Screw pines (now a group row)')]); self.assertEqual(mine(held), {'c1': ('Odd name', 'other-title: page "Aus cus", Latin "Aus bus"')}); self.assertEqual(species.table(d)['b1']['sk'], 'taxon')   # a dry run writes nothing
        rc.rename_unsourced(d, get, '2026-12-19', 0, False); t = species.table(d)
        self.assertEqual(t['a1']['name'], 'Quercus sinuata'); self.assertEqual(t['a1']['nameFrom']['src'], 'wikipedia-title'); self.assertEqual(t['b1']['sk'], 'group'); self.assertNotIn('tax', t['b1']); self.assertEqual(t['c1']['name'], 'Odd name')
        self.assertEqual(t['a1']['alsoCalled'], ['Wild oak'])   # the row itself keeps its former name (#2016)

    def test_a_rename_keeps_the_old_name_findable(self):
        import tempfile, rows_test as RT, species, rows as rowlib
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/a1/a1.json', dict(RT.row('a1', 'Bastard oak', 'Quercus sinuata', latin='Quercus sinuata', tl=1)), indent=1)
        RT.w(d, 'data/species/search_vocabulary.json', {'also_called': {}}, indent=0)
        w = rowlib.Rows(d); w.update('a1', {'name': 'Sinuate oak'}); w.update('a1', {'name': 'Sinuate oak'}); w.update('a1', {'name': 'SINUATE OAK'})
        self.assertEqual(species.table(d)['a1']['alsoCalled'], ['Bastard oak'])   # once, and a change of case adds nothing

    def test_a_second_rename_adds_a_second_former_name_and_a_row_with_none_has_no_key(self):   # #2016: a list, one per rename
        import tempfile, rows_test as RT, species, rows as rowlib
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/a1/a1.json', dict(RT.row('a1', 'Bastard oak', 'Quercus sinuata', latin='Quercus sinuata', tl=1)), indent=1)
        RT.w(d, 'data/species/rows/b1/b1.json', dict(RT.row('b1', 'Plain name', 'Aus bus', latin='Aus bus', tl=1)), indent=1)
        w = rowlib.Rows(d); w.update('a1', {'name': 'Sinuate oak'}); w.update('a1', {'name': 'Wavy oak'}); w.update('b1', {'name': 'PLAIN NAME'})
        t = species.table(d); self.assertEqual(t['a1']['alsoCalled'], ['Bastard oak', 'Sinuate oak']); self.assertNotIn('alsoCalled', t['b1'])

    def test_a_page_titled_by_the_rows_own_common_name_is_its_source(self):
        import tempfile, rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d); tx = {'rank': 'SPECIES', 'key': 1, 'at': '2026-12-01', 'src': 'gbif'}
        RT.w(d, 'data/species/rows/d1/d1.json', dict(RT.row('d1', 'Odd name', 'Aus cus', latin='Aus bus', tl=1), tax=tx), indent=1)
        RT.w(d, 'data/species/search_vocabulary.json', {'also_called': {}}, indent=0)
        get = lambda url: {'query': {'redirects': [{'from': 'Aus cus', 'to': 'Odd name'}], 'pages': {'1': {'title': 'Odd name'}}}}
        ch, held = rc.rename_unsourced(d, get, '2026-12-19', 0, False); t = species.table(d)
        self.assertIn(('d1', 'Odd name', 'Odd name'), ch); self.assertEqual(t['d1']['name'], 'Odd name'); self.assertEqual(t['d1']['nameFrom']['src'], 'wikipedia-title'); self.assertNotIn('d1', held)

class ConsById(unittest.TestCase):   # #1802 stage 4: asked by the recorded Wikidata item
    def test_same_changed_none_and_conflict(self):
        r = lambda **k: rc.recheck_cons_by_id('.', lambda ids: GOT, '2026-12-19', 0, True, crows(**k))[0]
        GOT = [bind('x', 'Q211005', 'Q1'), bind('x', 'Q719675', 'Q2')]
        c = r(a1={'c': 'LC', 'q': 'Q1'}, b1={'c': 'VU', 'q': 'Q2'}); self.assertEqual((c['same'], c['changed']), (1, 1))
        GOT = [bind('x', 'Q11394', 'Q1'), bind('x', 'Q211005', 'Q1')]
        c = r(a1={'c': 'LC', 'q': 'Q1'}, b1={'c': 'VU', 'q': 'Q2'}); self.assertEqual((c['conflict'], c['no status']), (1, 1))
    def test_live_writes_same_and_changed_only(self):
        import tempfile, rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/a1/a1.json', dict(RT.row('a1', 'Aardwolf', 'Aardwolf', latin='Proteles cristatus', tl=3), cons={'c': 'NT', 'q': 'Q1'}), indent=1)
        RT.w(d, 'data/species/rows/b1/b1.json', dict(RT.row('b1', 'Serviceberry', 'Amelanchier', latin='Amelanchier alnifolia', tl=1), cons={'c': 'LC', 'q': 'Q2'}), indent=1)
        c, _ = rc.recheck_cons_by_id(d, lambda ids: [bind('x', 'Q11394', 'Q1')], '2026-12-19', 0, False)
        t = species.table(d); self.assertEqual(t['a1']['cons'], {'c': 'EN', 'q': 'Q1', 'at': '2026-12-19'}); self.assertNotIn('at', t['b1']['cons'])
    def test_no_answer_changes_nothing(self):
        c, _ = rc.recheck_cons_by_id('.', lambda ids: None, '2026-12-19', 0, False, crows(a1={'c': 'LC', 'q': 'Q1'})); self.assertEqual(c['no answer'], 1)

class NamesByLatin(unittest.TestCase):   # #1886
    def test_wikidata_keeps_the_name_and_the_rest_take_the_latin_name_from_gbif(self):
        import tempfile, rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d)
        for sid, nm, lat, key in (('a1', 'Wild oak', 'Quercus sinuata', 5), ('b1', 'Odd name', 'Aus bus', 7)):
            RT.w(d, 'data/species/rows/%s/%s.json' % (sid, sid), dict(RT.row(sid, nm, 'Other page', latin=lat, tl=1), tax={'rank': 'SPECIES', 'key': key, 'at': '2026-12-01', 'src': 'gbif'}), indent=1)
        RT.w(d, 'data/species/search_vocabulary.json', {'also_called': {}}, indent=0)
        ask = lambda q: [{'n': {'value': 'Quercus sinuata'}, 'i': {'value': 'http://www.wikidata.org/entity/Q9'}, 'a': {'value': 'Wild Oak'}}]
        ch, held = rc.names_by_latin(d, ask, '2026-12-20', 0, False); t = species.table(d)
        self.assertEqual({c[0]: c[3] for c in ch if c[0] in ('a1', 'b1')}, {'a1': 'wikidata Q9', 'b1': 'gbif 7'})
        self.assertEqual((t['a1']['name'], t['a1']['nameFrom']['src'], t['a1']['nameFrom']['id']), ('Wild oak', 'wikidata', 'Q9'))
        self.assertEqual((t['b1']['name'], t['b1']['nameFrom']['src'], t['b1']['nameFrom']['id']), ('Aus bus', 'gbif', '7'))
        self.assertEqual(t['b1']['alsoCalled'], ['Odd name'])

class TlFrom(unittest.TestCase):   # #1662: the rule behind a trophic level
    def test_the_rule_is_recorded_and_a_different_level_is_kept_as_set_by_person(self):
        import tempfile, rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d)
        plant = {'rank': 'SPECIES', 'key': 1, 'at': '2026-12-01', 'src': 'gbif', 'kingdom': 'Plantae'}
        for sid, nm, tl, about, tax in (('a1', 'Oak', 1, 'A tree.', plant), ('b1', 'Lynx', 4, 'The lynx is a predator that hunts hares.', dict(plant, kingdom='Animalia')), ('c1', 'Mole', 2, 'A small burrowing animal.', dict(plant, kingdom='Animalia'))):
            RT.w(d, 'data/species/rows/%s/%s.json' % (sid, sid), dict(RT.row(sid, nm, nm, latin=nm + ' x', tl=tl), about=about, tax=tax), indent=1)
        c, ex = rc.record_tl_from(d, '2026-12-20', 0, False); t = species.table(d)
        self.assertEqual({k: t[k]['tlFrom']['rule'] for k in ('a1', 'b1', 'c1')}, {'a1': 'plant', 'b1': 'set-by-person', 'c1': 'legacy'})
        self.assertEqual((t['b1']['tl'], len(ex)), (4, 1))
        c2, _ = rc.record_tl_from(d, '2026-12-21', 0, False); self.assertEqual(c2, {})   # nothing left to record

class DescFrom(unittest.TestCase):   # #1921: how a description was made
    def test_the_template_is_role_v1_and_other_text_is_legacy(self):
        import tempfile, rows_test as RT, species, speciessource as ss
        d = tempfile.mkdtemp(); RT.build(d)
        tmpl = 'Oak (Quercus x): a plant that turns sunlight into food. Recorded 8 times near the park in GBIF.'
        for sid, nm, desc in (('a1', 'Oak', tmpl), ('b1', 'Lynx', 'A medium cat that hunts hares.'), ('c1', 'Elk', 'Elk (Cervus x): a plant that turns sunlight into food.')):
            RT.w(d, 'data/species/rows/%s/%s.json' % (sid, sid), {k: v for k, v in dict(RT.row(sid, nm, nm, latin=nm + ' x'), desc=desc).items() if k != 'descFrom'}, indent=1)   # a row with no record yet
        other = ss.desc_counts(d)[1]   # fixture rows that already record their rule as legacy
        self.assertEqual(ss.desc_counts(d)[0], 3)
        c = rc.record_desc_from(d, '2026-12-20', 0, False); t = species.table(d)
        self.assertEqual(c, {'role-v1': 1, 'legacy': 2})
        import jsonschema; sch = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'build', 'schemas', 'species-row.schema.json')))
        for k in ('a1', 'b1'): self.assertIsNone(next((e for e in jsonschema.Draft7Validator(sch).iter_errors(t[k]) if 'descFrom' in str(e.path) or 'descFrom' in e.message), None))   # the row schema allows the record (the first run failed the gate without it)
        self.assertEqual(t['a1']['descFrom'], {'rule': 'role-v1', 'at': '2026-12-20'}); self.assertEqual(t['b1']['descFrom'], {'rule': 'legacy'})
        self.assertEqual(ss.desc_counts(d), (0, 2 + other, 0)); self.assertEqual(rc.record_desc_from(d, '2026-12-21', 0, False), {})
    def test_a_row_with_no_sentence_and_a_level_records_role_v1(self):   # #2120
        import tempfile, rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/n1/n1.json', {k: v for k, v in dict(RT.row('n1', 'Sage', 'Sage', latin='Salvia x'), desc='').items() if k != 'descFrom'}, indent=1)
        before = {k: dict(v) for k, v in species.table(d).items()}
        self.assertEqual(rc.record_desc_from(d, '2026-12-22', 0, True).get('role-v1'), 1)   # dry run writes nothing
        rc.record_desc_from(d, '2026-12-22', 0, False)
        self.assertEqual(species.table(d)['n1']['descFrom'], {'rule': 'role-v1', 'at': '2026-12-22'})
        self.assertEqual(rc.record_desc_from(d, '2026-12-23', 0, False), {})
    def test_a_false_role_v1_is_an_error(self):
        import tempfile, rows_test as RT, speciessource as ss
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/a1/a1.json', dict(RT.row('a1', 'Oak', 'Oak', latin='Oak x'), desc='A tree.', descFrom={'rule': 'role-v1', 'at': '2026-12-20'}), indent=1)
        self.assertEqual(ss.desc_counts(d)[2], 1)   # the fixture has other rows with a description and no record

class DescSchema(unittest.TestCase):   # #1921: only a role-v1 row may store no sentence
    def test_desc_is_required_unless_the_row_is_role_v1(self):
        import jsonschema, rows_test as RT
        sch = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'build', 'schemas', 'species-row.schema.json')))
        v = jsonschema.Draft7Validator(sch); base = {k: x for k, x in RT.row('a1', 'Oak', 'Oak', latin='Quercus x').items() if k not in ('desc', 'descFrom')}
        self.assertTrue(list(v.iter_errors(base)))                                                          # no sentence, no rule: refused
        self.assertTrue(list(v.iter_errors(dict(base, descFrom={'rule': 'legacy'}))))                      # a written description must be stored
        self.assertEqual(list(v.iter_errors(dict(base, descFrom={'rule': 'role-v1', 'at': '2026-12-21'}))), [])

class DescMove(unittest.TestCase):   # #1921 step 2: the park count moves out of the stored sentence
    def _root(self):
        import tempfile, rows_test as RT
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/ss/ss00-x.json'.replace('ss/ss00-x', 'ss/ss00-x'), dict(RT.row('ss00-x', 'Oak', 'Oak', latin='Quercus', tl=1), desc='Oak (Quercus): a plant that turns sunlight into food. Recorded 8 times near the park in GBIF.', descFrom={'rule': 'role-v1', 'at': '2026-12-21'}), indent=1)
        pf = os.path.join(d, 'data', 'places', 'p1.json'); e = json.load(open(pf))
        e['nodes'][0]['desc'] = 'Oak (Quercus): a plant that turns sunlight into food. Recorded 1 times near the park in GBIF.'   # this park's own count
        e['nodes'].append({'id': 'n0b', 'sp': 'ss00-x'})   # inherits the row's sentence
        e['nodes'][1]['desc'] = 'Some written text.'       # another species row (legacy): untouched
        json.dump(e, open(pf, 'w'))
        return d, pf

    def test_counts_move_to_the_nodes_and_the_sentence_is_dropped(self):
        import species
        d, pf = self._root()
        self.assertEqual(rc.move_desc_to_count(d, True)[:2], (1, 2)); self.assertIn('desc', species.table(d)['ss00-x'])   # dry run writes nothing
        ch, nodes, held = rc.move_desc_to_count(d, False); self.assertEqual((ch, nodes, held), (1, 2, []))
        e = json.load(open(pf)); n = {x['id']: x for x in e['nodes']}
        self.assertEqual((n['n0'].get('rc'), 'desc' in n['n0']), (1, False)); self.assertEqual((n['n0b'].get('rc'), 'desc' in n['n0b']), (8, False))
        self.assertEqual(n['n1']['desc'], 'Some written text.')
        self.assertNotIn('desc', species.table(d)['ss00-x']); self.assertEqual(species.table(d)['ss00-x']['descFrom']['rule'], 'role-v1')
        self.assertEqual(rc.move_desc_to_count(d, False)[:2], (0, 0))   # a second run changes nothing

    def test_the_built_description_equals_the_old_one_except_for_the_grammar_of_one(self):
        import species, roledesc
        d, pf = self._root(); before = {x['id']: x['desc'] for x in species.join(json.load(open(pf)), species.table(d))['nodes'] if x['id'] in ('n0', 'n0b')}
        rc.move_desc_to_count(d, False)
        after = {x['id']: x['desc'] for x in species.join(json.load(open(pf)), species.table(d))['nodes'] if x['id'] in ('n0', 'n0b')}
        self.assertEqual(after['n0b'], before['n0b']); self.assertEqual(after['n0'], before['n0'].replace('1 times', '1 time'))

class RetireConservation(unittest.TestCase):   # #1802 stage 3b
    def _root(self, row_cons, asked=('abc',)):
        import tempfile
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'species', 'rows', 'ab'))
        json.dump({'sid': 'abc', 'sk': 'taxon', 'latin': 'A b', 'name': 'AB', 'wiki': 'A b', 'tl': 2, 'ic': 'x', 'desc': 'd', 'descFrom': {'rule': 'legacy'}, 'about': 'x', **({'cons': row_cons} if row_cons else {})}, open(os.path.join(d, 'data', 'species', 'rows', 'ab', 'abc.json'), 'w'))
        json.dump({'abc': {'c': 'LC', 'q': 'Q1', 'at': '2026-12-19'}} if not asked else {}, open(os.path.join(d, 'data', 'species', 'conservation.json'), 'w')); json.dump(list(asked), open(os.path.join(d, 'data', 'species', 'conservation_asked.json'), 'w')); return d

    def test_the_files_go_only_when_every_entry_is_in_its_row(self):
        same = {'c': 'LC', 'q': 'Q1', 'at': '2026-12-19'}
        d = self._root(dict(same, q='Q2'), asked=()); f = os.path.join(d, 'data', 'species', 'conservation.json')
        self.assertEqual(rc.retire_conservation(d, dry=False), (1, ['abc'])); self.assertTrue(os.path.exists(f))   # differs: nothing removed
        d = self._root(None); self.assertEqual(rc.retire_conservation(d, dry=False)[1], ['abc'])   # asked, but the row has nothing: nothing removed
        d = self._root(same, asked=()); f = os.path.join(d, 'data', 'species', 'conservation.json'); g = os.path.join(d, 'data', 'species', 'conservation_asked.json')
        self.assertEqual(rc.retire_conservation(d, dry=True), (1, [])); self.assertTrue(os.path.exists(f))   # a dry run removes nothing
        self.assertEqual(rc.retire_conservation(d, dry=False), (1, [])); self.assertFalse(os.path.exists(f) or os.path.exists(g))
        self.assertEqual(rc.retire_conservation(d, dry=False), (0, []))   # already gone
        d = self._root({'none': True, 'at': '2026-12-19'}); self.assertEqual(rc.retire_conservation(d, dry=False)[1], [])   # asked, and the row says so
        d = self._root(None, asked=('abc', 'zzz')); import json as _j; r = os.path.join(d, 'data', 'species', 'rows', 'ab', 'abc.json'); row = _j.load(open(r)); row['sk'] = 'group'; _j.dump(row, open(r, 'w'))
        self.assertEqual(rc.retire_conservation(d, dry=False)[1], [])   # asked about a group row (and an id with no row): nothing to carry, the entry goes with the file

class DropAboutCopies(unittest.TestCase):   # #1968: a row that lacks its sentence or stamp gets it from the files before they go
    def test_a_row_short_of_its_sentence_and_source_is_filled_and_the_files_go(self):
        import rows_test as RT, species
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/a1/a1.json', {k: v for k, v in RT.row('a1', 'Calla', 'Calla', sk='group', latin='Calla').items() if k not in ('about', 'aboutFrom')}, indent=1)
        json.dump({'Calla': 'Calla is a genus of flowering plants in the family Araceae.'}, open(os.path.join(d, 'data/species/about.json'), 'w'))
        json.dump({'Calla': {'rev': 77, 'at': '2026-12-18'}}, open(os.path.join(d, 'data/species/about_source.json'), 'w'))
        self.assertEqual(rc.drop_about_files(d, dry=True), (1, ['a1'])); self.assertTrue(os.path.exists(os.path.join(d, 'data/species/about.json')))
        self.assertEqual(rc.drop_about_files(d, dry=False), (1, [])); r = species.table(d)['a1']
        self.assertEqual(r['about'], 'Calla is a genus of flowering plants in the family Araceae.'); self.assertEqual(r['aboutFrom'], {'title': 'Calla', 'rev': 77, 'at': '2026-12-18'})
        self.assertFalse(os.path.exists(os.path.join(d, 'data/species/about.json')))


if __name__ == '__main__':
    unittest.main()
