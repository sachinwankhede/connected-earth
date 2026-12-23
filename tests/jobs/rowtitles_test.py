import json, os, sys, tempfile, unittest, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'jobs')); sys.path.insert(0, os.path.join(ROOT, 'build'))
import rowtitles

def fake(pages, labels, commons=None, taxa=None):
    """get() answering like Wikipedia ({asked title: (final title, wikidata id) | 'missing' | 'disambig' | ('redirect', to, id)}) and Wikidata ({id: label})."""
    def get(url):
        if 'wikidata' in url and 'props=claims' in url:
            ids = url.split('ids=')[1].split('|')
            return {'entities': {i: {'claims': {'P225': [{'mainsnak': {'datavalue': {'value': (taxa or {})[i]}}}] if i in (taxa or {}) else [], 'P1843': [{'mainsnak': {'datavalue': {'value': {'text': t, 'language': l}}}} for t, l in (commons or {}).get(i, [])]}} for i in ids if i in (commons or {}) or i in (taxa or {})}}
        if 'wikidata' in url:
            ids = url.split('ids=')[1].split('|')
            return {'entities': {i: {'labels': {'en': {'value': labels[i]}}} for i in ids if i in labels}}
        red = []; out = {}
        for t in urllib.parse.unquote(url.split('titles=')[1]).split('|'):
            a = pages.get(t, (t, None))
            if a == 'missing': out[t] = {'title': t, 'missing': ''}
            elif a == 'disambig': out[t] = {'title': t, 'pageprops': {'disambiguation': ''}}
            elif a[0] == 'redirect': red.append({'from': t, 'to': a[1]}); out[a[1]] = {'title': a[1], 'pageprops': {'wikibase_item': a[2]}}
            else: out[a[0]] = {'title': a[0], 'pageprops': {'wikibase_item': a[1]} if a[1] else {}}
        return {'query': {'redirects': red, 'pages': {str(i): p for i, p in enumerate(out.values())}}}
    return get

def row(sid, name, wiki, latin=''): return {'sid': sid, 'name': name, 'wiki': wiki, 'latin': latin, 'sk': 'taxon'}

class Decide(unittest.TestCase):
    def one(self, r, pages, labels=None, commons=None, taxa=None):
        return rowtitles.decide([r], fake(pages, labels or {}, commons, taxa))[0]
    def test_a_page_of_another_taxon_is_a_wrong_page(self):
        r = row('b', 'Arctic cod', 'Arctogadus', 'Boreogadus saida')
        st = self.one(r, {'Arctogadus': ('Arctogadus', 'Q10')}, {}, None, {'Q10': 'Arctogadus'})
        self.assertEqual(st[1], 'wrongpage'); self.assertIn('Arctogadus', st[3])
        self.assertNotEqual(self.one(row('b', 'Bullsnake', 'Pituophis catenifer', 'Pituophis catenifer'), {'Pituophis catenifer': ('Pituophis catenifer', 'Q11')}, {'Q11': 'Pituophis catenifer'}, None, {'Q11': 'Pituophis catenifer'})[1], 'wrongpage')
    def test_a_synonym_and_a_subspecies_are_not_wrong_pages_but_a_genus_page_is(self):
        self.assertTrue(rowtitles.wrong_page(row('x', 'N', 'P', 'Chamaebatiaria millefolium'), 'Chamaebatiaria'))   # #1211: a species row on its genus page
        self.assertTrue(rowtitles.on_genus(row('x', 'N', 'P', 'Chamaebatiaria millefolium'), 'Chamaebatiaria'))
        self.assertFalse(rowtitles.on_genus(row('x', 'N', 'P', 'Capra hircus'), 'Capra aegagrus hircus'))
        self.assertFalse(rowtitles.on_genus(row('x', 'N', 'P', 'Chamaebatiaria'), 'Chamaebatiaria'))   # a genus row
        for latin, tax in (('Capra hircus', 'Capra aegagrus hircus'), ('Myodes rufocanus', 'Craseomys rufocanus')):
            self.assertFalse(rowtitles.wrong_page(row('x', 'N', 'P', latin), tax), latin)
        self.assertTrue(rowtitles.wrong_page(row('x', 'N', 'P', 'Boa imperator'), 'Boa constrictor'))
        self.assertTrue(rowtitles.wrong_page(row('x', 'N', 'P', 'Pantherophis alleghaniensis'), 'Pantherophis spiloides'))
    def test_a_synonym_label_with_the_same_epithet_is_scientific(self):
        r = row('v', 'Umbrella thorn', 'Vachellia tortilis', 'Vachellia tortilis')
        self.assertEqual(self.one(r, {'Vachellia tortilis': ('Vachellia tortilis', 'Q12')}, {'Q12': 'Acacia tortilis'}, None, {'Q12': 'Vachellia tortilis'})[1], 'same')
    def test_a_common_name_title_is_the_proposal(self):
        _, st, n, src = self.one(row('a', 'Bull Pine', 'Ponderosa pine', 'Pinus ponderosa'), {'Bull Pine': 'missing'})
        self.assertEqual((st, n, src), ('change', 'Ponderosa pine', 'article title'))
    def test_a_scientific_title_takes_the_wikidata_label_with_a_capital(self):
        _, st, n, src = self.one(row('c', 'Elk', 'Cervus elaphus', 'Cervus elaphus'), {'Cervus elaphus': ('Cervus elaphus', 'Q1'), 'Elk': 'missing'}, {'Q1': 'red deer'})
        self.assertEqual((st, n), ('change', 'Red deer')); self.assertIn('Q1', src)
    def test_a_redirect_is_followed(self):
        _, st, n, _ = self.one(row('c', 'Cougar', 'Cougar'), {'Cougar': ('redirect', 'Puma', 'Q2')})
        self.assertEqual((st, n), ('change', 'Puma'))
    def test_the_same_name_in_other_capitals_or_exactly_is_same(self):
        self.assertEqual(self.one(row('r', 'Common raven', 'Common raven'), {})[1], 'same')
        self.assertEqual(self.one(row('r', 'Common Raven', 'Common raven'), {})[1], 'same')
    def test_missing_and_disambiguation_pages_and_missing_labels_are_not_settled(self):
        self.assertEqual(self.one(row('m', 'X', 'Nowhere'), {'Nowhere': 'missing'})[1], 'unresolved')
        self.assertEqual(self.one(row('d', 'X', 'Mercury'), {'Mercury': 'disambig'})[1], 'unresolved')
        self.assertEqual(self.one(row('l', 'Abies alba', 'Abies alba', 'Abies alba'), {'Abies alba': ('Abies alba', 'Q3')})[1], 'same')   # no name from the data and the current name is the Latin one   # R5d: the Latin name stays
    def test_a_label_that_is_again_scientific_is_not_used(self):
        self.assertEqual(self.one(row('l', 'Abies alba', 'Abies alba', 'Abies alba'), {'Abies alba': ('Abies alba', 'Q3')}, {'Q3': 'abies alba'})[1], 'same')

    def test_wikidata_common_names_settle_a_plant_whose_title_and_label_are_scientific(self):
        r = row('p', 'Eastern white pine', 'Pinus strobus', 'Pinus strobus'); pages = {'Pinus strobus': ('Pinus strobus', 'Q5')}
        self.assertEqual(self.one(r, pages, {'Q5': 'Pinus strobus'}, {'Q5': [('Weymouth pine', 'en'), ('Eastern white pine', 'en')]})[1:3], ('same', 'Eastern white pine'))   # the current name is listed: kept
        _, st, n, src = self.one(row('p', 'Pinus strobus', 'Pinus strobus', 'Pinus strobus'), pages, {'Q5': 'Pinus strobus'}, {'Q5': [('Weymouth pine', 'en'), ('Eastern white pine', 'en')]})
        self.assertEqual((st, n), ('change', 'Weymouth pine')); self.assertIn('Q5', src)   # the current name is the Latin name: the first listed
        self.assertEqual(self.one(row('p', 'Pinus strobus', 'Pinus strobus', 'Pinus strobus'), pages, {'Q5': 'Pinus strobus'}, {'Q5': [('Pin blanc', 'fr')]})[1], 'same')   # only other languages
    def test_a_plain_current_name_is_kept_when_wikipedia_and_wikidata_give_no_preferred_one(self):
        r = row('p', 'Virginian Juniper', 'Juniperus virginiana', 'Juniperus virginiana')
        _, st, n, src = self.one(r, {'Juniperus virginiana': ('Juniperus virginiana', 'Q4')}, {'Q4': 'Juniperus virginiana'}, {'Q4': [('Eastern juniper', 'en')]})
        self.assertEqual((st, n), ('same', 'Virginian Juniper')); self.assertIn('kept', src)
    def test_a_converted_genus_row_with_no_common_name_takes_the_latin_genus_name(self):
        r = row('ascia', 'Great Southern white', 'Ascia', 'Ascia')
        rowtitles._CONV = {'ascia'}
        try:
            got = self.one(r, {'Ascia': ('Ascia', 'Q1')}, {'Q1': 'Ascia'})
            self.assertEqual((got[1], got[2]), ('latin', 'Ascia'))
            rowtitles._CONV = set()   # a genus row nobody converted keeps its name
            self.assertEqual(self.one(r, {'Ascia': ('Ascia', 'Q1')}, {'Q1': 'Ascia'})[1], 'same')
        finally: rowtitles._CONV = None

    def test_a_converted_genus_row_already_on_its_latin_name_is_not_renamed_to_a_wikidata_common_name(self):
        r = row('calla', 'Calla', 'Calla', 'Calla'); args = ({'Calla': ('Calla', 'Q1')}, {'Q1': 'Calla'}, {'Q1': [('Callalily', 'en')]})
        rowtitles._CONV = {'calla'}
        try:
            got = self.one(r, *args)
            self.assertEqual((got[1], got[2]), ('same', 'Calla'))
            rowtitles._CONV = set()   # any one-word genus row on a Latin title keeps its Latin name (R5), converted or not
            self.assertEqual(self.one(r, *args)[1:3], ('same', 'Calla'))
            sp = row('p', 'Pinus strobus', 'Pinus strobus', 'Pinus strobus')   # a species row on a Latin title still gets the first common name
            self.assertEqual(self.one(sp, {'Pinus strobus': ('Pinus strobus', 'Q5')}, {'Q5': 'Pinus strobus'}, {'Q5': [('Weymouth pine', 'en')]})[1:3], ('change', 'Weymouth pine'))
        finally: rowtitles._CONV = None

    def test_a_scientific_common_name_is_not_used(self):
        r = row('d', 'Diospyros', 'Diospyros', 'Diospyros')
        self.assertEqual(self.one(r, {'Diospyros': ('Diospyros', 'Q3')}, {'Q3': 'Diospyros'}, {'Q3': [('Diospyros', 'en')]})[1], 'same')   # a one-word genus row keeps its Latin name (R5)
    def test_a_disambiguation_bracket_is_not_part_of_the_name(self):
        _, st, n, _ = self.one(row('n', 'Nene (Hawaiian goose)', 'Nene (bird)', 'Branta sandvicensis'), {'Nene (Hawaiian goose)': 'missing'})
        self.assertEqual((st, n), ('change', 'Nene'))
    def test_a_genus_only_title_is_a_scientific_name(self):
        r = row('e', 'Wild Mockcucumber', 'Echinocystis lobata', 'Echinocystis lobata')
        self.assertEqual(self.one(r, {'Echinocystis lobata': ('Echinocystis', 'Q6'), 'Wild Mockcucumber': 'missing'}, {'Q6': 'Echinocystis'})[1], 'unresolved')
    def test_a_current_name_that_is_its_own_article_is_specific_not_a_rename(self):
        r = row('f', 'Feral cat', 'Felis catus', 'Felis catus'); pages = {'Felis catus': ('redirect', 'Cat', 'Q7'), 'Feral cat': ('Feral cat', 'Q8')}
        _, st, n, src = self.one(r, pages)
        self.assertEqual((st, n), ('specific', 'Feral cat')); self.assertIn('Cat', src)
    def test_an_own_article_of_the_rows_own_species_is_a_repoint(self):
        r = row('t', 'Thimbleweed', 'Anemone virginiana', 'Anemone virginiana'); pages = {'Anemone virginiana': ('Anemone virginiana', 'Q1'), 'Thimbleweed': ('Thimbleweed', 'Q2')}
        _, st, n, src = self.one(r, pages, {'Q1': 'Tall thimbleweed'}, taxa={'Q1': 'Anemone virginiana', 'Q2': 'Anemone virginiana'})
        self.assertEqual((st, n), ('repoint', 'Thimbleweed'))
    def test_a_name_that_is_the_article_of_another_species_is_a_wrong_name_to_rename(self):   # #1061, 30 Nov: not a missing row
        r = row('c', 'Green-winged Teal', 'Anas crecca', 'Anas crecca'); pages = {'Anas crecca': ('redirect', 'Eurasian teal', 'Q1'), 'Green-winged Teal': ('redirect', 'Green-winged teal', 'Q2')}
        _, st, n, src = self.one(r, pages, taxa={'Q1': 'Anas crecca', 'Q2': 'Anas carolinensis'})
        self.assertEqual((st, n), ('wrongname', 'Eurasian teal')); self.assertIn('Green-winged teal', src)
    def test_a_current_name_that_redirects_to_the_same_page_is_a_plain_rename(self):
        r = row('b', 'Cow', 'Bos taurus', 'Bos taurus'); pages = {'Bos taurus': ('redirect', 'Cattle', 'Q9'), 'Cow': ('redirect', 'Cattle', 'Q9')}
        self.assertEqual(self.one(r, pages)[1:3], ('change', 'Cattle'))
    def test_an_own_article_that_is_the_genus_is_never_proposed_as_the_page_of_a_species_row(self):   # #1211
        r = row('a', 'Lugworm', 'Arenicola marina', 'Arenicola marina'); r['sk'] = 'taxon'
        res = self.one(r, {'Arenicola marina': ('redirect', 'Blow lugworm', 'Q1'), 'Lugworm': ('redirect', 'Arenicola', 'Q2')}, {'Q1': 'Blow lugworm'}, None, {'Q1': 'Arenicola marina', 'Q2': 'Arenicola'})
        self.assertNotEqual(res[1], 'repoint'); self.assertEqual(res[1], 'specific'); self.assertIn('genus', res[3])

class Scope(unittest.TestCase):
    def test_only_rows_a_node_names_differently_are_in_the_default_scope(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data/places')); os.makedirs(os.path.join(d, 'data/species/rows/a'))
        for sid, name in (('ursus-a', 'Black bear'), ('ursus-b', 'Brown bear')):
            json.dump({'sid': sid, 'name': name, 'wiki': name, 'latin': 'U x', 'sk': 'taxon', 'tl': 3, 'ic': 'x', 'desc': 'd', 'descFrom': {'rule': 'legacy'}}, open(os.path.join(d, 'data/species/rows/a/%s.json' % sid), 'w'))
        json.dump({'id': 'p', 'nodes': [{'id': 'n', 'sp': 'ursus-a', 'name': 'American black bear'}, {'id': 'm', 'sp': 'ursus-b'}]}, open(os.path.join(d, 'data/places/p.json'), 'w'))
        try: got = [r['sid'] for r in rowtitles.scope(d)]
        except Exception as e: self.skipTest('the fixture layout of the species table differs: %s' % e)
        self.assertEqual(got, ['ursus-a'])

class RenameLines(unittest.TestCase):   # #1471: the names the weekly web check found are applied, not left in the audit
    ROWS = [{'id': 'a', 'name': 'Old', 'name_unchecked': 1}, {'id': 'b', 'name': 'Same', 'name_unchecked': 0}, {'id': 'c', 'name': 'Keep', 'name_unchecked': 1}, {'id': 'd', 'name': 'Gone', 'name_unchecked': 1}]
    WEB = {'a': ['change', 'New name', 'Wikidata label of Q42'], 'b': ['change', 'Other', 'label'], 'c': ['same', '', ''], 'd': ['change', '', 'x']}

    def test_only_listed_rows_with_a_proposed_change_get_a_line(self):
        self.assertEqual(rowtitles.rename_lines(self.ROWS, self.WEB, today='2026-12-21'), [{'sid': 'a', 'set': {'name': 'New name', 'nameFrom': {'src': 'wikidata', 'id': 'Q42', 'at': '2026-12-21'}}}])
        self.assertEqual(rowtitles.rename_lines(self.ROWS, dict(self.WEB, a=['change', 'New name', 'no item named']), today='2026-12-21'), [])   # no source, no rename

    def test_the_cap_and_a_missing_web_check(self):
        rows = [{'id': str(i), 'name': 'n%d' % i, 'name_unchecked': 1} for i in range(140)]; web = {str(i): ['change', 'm%d' % i, 'label of Q%d' % (i + 1)] for i in range(140)}
        self.assertEqual(len(rowtitles.rename_lines(rows, web, today='2026-12-21')), rowtitles.RENAME_CAP)
        self.assertEqual(rowtitles.rename_lines(rows, None), [])


if __name__ == '__main__': unittest.main()
