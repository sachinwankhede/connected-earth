#!/usr/bin/env python3
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'lib')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'build')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'jobs'))
import speciessource as ss

def tree(cons=None):
    r = tempfile.mkdtemp(); sp = os.path.join(r, 'data', 'species'); os.makedirs(sp)
    if cons: import rows_test; rows_test.put_cons(r, cons)   # each species row's own status (#1802 stage 3)
    return r

class T(unittest.TestCase):
    def test_revision_of_follows_the_page_and_ignores_a_missing_one(self):
        ok = lambda u: {'query': {'pages': {'1': {'title': 'X', 'revisions': [{'revid': 99}]}}}}
        self.assertEqual(ss.revision_of(ok, 'X'), 99)
        self.assertIsNone(ss.revision_of(lambda u: {'query': {'pages': {'-1': {'title': 'X', 'missing': ''}}}}, 'X')); self.assertIsNone(ss.revision_of(lambda u: None, 'X'))

    def test_the_conservation_count_and_the_ratchet(self):
        r = tree({'s1': {'c': 'LC', 'q': 'Q1', 'at': 'd'}, 's2': {'c': 'LC', 'q': 'Q2'}})
        self.assertEqual(ss.cons_undated(r), 1)
        old = ss.CONSERVATION_UNDATED_LIMIT
        try:
            ss.CONSERVATION_UNDATED_LIMIT = 1; self.assertEqual(ss.check(r), [])
            ss.CONSERVATION_UNDATED_LIMIT = 0; self.assertEqual(len(ss.check(r)), 1)
        finally: ss.CONSERVATION_UNDATED_LIMIT = old

    def test_the_limits_are_todays_counts_for_the_real_data_at_most(self):
        self.assertEqual(ss.ABOUT_UNSOURCED_LIMIT, 0); self.assertEqual(ss.CONSERVATION_UNDATED_LIMIT, 0)
        self.assertFalse(hasattr(ss, 'ABOUT_UNSTAMPED_LIMIT'))   # #1968: no combined file, so nothing is counted by title

    def test_a_role_v1_row_must_not_store_its_sentence(self):   # #1921 step 3
        r = tree()
        import json, os
        d = os.path.join(r, 'data', 'species', 'rows', 'zz'); os.makedirs(d, exist_ok=True)
        row = {'sid': 'zz99', 'latin': 'Zus zus', 'name': 'Zus', 'tl': 1, 'wiki': 'Zus', 'ic': 'x', 'sk': 'taxon', 'desc': 'Zus (Zus zus): a plant that turns sunlight into food. Recorded 3 times near the park in GBIF.', 'descFrom': {'rule': 'role-v1', 'at': '2026-12-21'}}
        json.dump(row, open(os.path.join(d, 'zz99.json'), 'w'))
        self.assertEqual(ss.desc_stored_role(r), 1); self.assertTrue(any('store their description' in e for e in ss.check(r)))
        del row['desc']; json.dump(row, open(os.path.join(d, 'zz99.json'), 'w')); self.assertEqual(ss.desc_stored_role(r), 0)

if __name__ == '__main__': unittest.main()


class RowSource(unittest.TestCase):
    def _root(self, row):
        import tempfile
        d = tempfile.mkdtemp(); p = os.path.join(d, 'data', 'species', 'rows', 'ab'); os.makedirs(p)
        json.dump(row, open(os.path.join(p, 'abc.json'), 'w')); return d

    def test_good_row(self):
        r = {'sid': 'abc', 'wiki': 'Aardwolf', 'about': 'x' * 40, 'aboutFrom': {'title': 'Aardwolf', 'rev': 5, 'at': '2026-12-18'}}
        self.assertEqual(ss.row_errors(self._root(r)), [])

    def test_a_name_source_must_make_a_followable_link_and_have_a_day(self):   # #1799, #1802 stage 4, #1852
        r = {'sid': 'abc', 'wiki': 'Aardwolf', 'name': 'Aardwolf', 'nameFrom': {'src': 'wikipedia-title', 'at': '2026-12-19'}}
        self.assertEqual(ss.row_errors(self._root(r)), [])   # the link is built from the name: nothing stored
        self.assertEqual(ss.row_errors(self._root(dict(r, nameFrom={'src': 'wikidata', 'id': 'Q158469', 'at': '2026-12-19'}))), [])
        self.assertEqual(len(ss.row_errors(self._root(dict(r, nameFrom={'src': 'wikidata', 'at': '2026-12-19'})))), 1)   # a Wikidata record with no item makes no link
        self.assertEqual(len(ss.row_errors(self._root(dict(r, nameFrom={'src': 'gbif', 'id': 'abc', 'at': '2026-12-19'})))), 1)   # a GBIF key is a number
        self.assertEqual(len(ss.row_errors(self._root(dict(r, nameFrom=dict(r['nameFrom'], at='today'))))), 1)
        self.assertEqual(len(ss.row_errors(self._root(dict(r, nameFrom=dict(r['nameFrom'], link='https://en.wikipedia.org/wiki/Aardwolf'))))), 1)   # a stored link is refused: it is built from the ids (#1852)
        self.assertEqual(ss.name_unsourced(self._root({'sid': 'abc', 'sk': 'taxon', 'name': 'Aardwolf'})), 1)
        self.assertEqual(ss.name_unsourced(self._root(dict(r, sk='taxon'))), 0)

    def test_wrong_page_and_missing_parts(self):
        r = {'sid': 'abc', 'wiki': 'Aardwolf', 'about': 'x' * 40, 'aboutFrom': {'title': 'Other', 'rev': 5, 'at': '2026-12-18'}}
        self.assertEqual(len(ss.row_errors(self._root(r))), 1)
        r['aboutFrom'] = {'title': 'Aardwolf', 'rev': 'x', 'at': 'today'}; self.assertEqual(len(ss.row_errors(self._root(r))), 1)
        del r['about']; self.assertEqual(len(ss.row_errors(self._root(r))), 1)

    def test_a_sentence_without_aboutfrom_is_counted_and_complete_rows_are_clean(self):
        r = {'sid': 'abc', 'sk': 'taxon', 'wiki': 'Aardwolf', 'about': 'x' * 40}
        root = self._root(r); self.assertEqual(ss.about_unsourced(root), 1)   # counted against ABOUT_UNSOURCED_LIMIT (0)
        r['aboutFrom'] = {'title': 'Aardwolf', 'rev': 5, 'at': '2026-12-18'}
        json.dump(r, open(os.path.join(root, 'data', 'species', 'rows', 'ab', 'abc.json'), 'w')); self.assertEqual(ss.row_errors(root), []); self.assertEqual(ss.about_unsourced(root), 0)

    def test_a_new_shared_species_file_fails_and_the_named_lists_do_not(self):   # #1802: a fact about one species has one home, its row
        r = {'sid': 'abc', 'sk': 'taxon', 'wiki': 'A'}
        root = self._root(r); d = os.path.join(root, 'data', 'species')
        open(os.path.join(d, 'taxonomy_review.json'), 'w').write('{}')
        self.assertEqual(ss.file_errors(root), [])
        open(os.path.join(d, 'about.json'), 'w').write('{}')   # #1968: the combined sentence file may not come back
        self.assertEqual(len(ss.file_errors(root)), 1); os.remove(os.path.join(d, 'about.json'))
        open(os.path.join(d, 'habitat.json'), 'w').write('{}')   # a per-species table beside the rows
        self.assertEqual(len(ss.file_errors(root)), 1); self.assertIn('habitat.json', ss.file_errors(root)[0])
        self.assertEqual(len(ss.check(root)), 1)   # the check the data pull request runs


