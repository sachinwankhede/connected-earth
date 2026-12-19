#!/usr/bin/env python3
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'lib'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'build')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'jobs'))   # species.py (the match is read from the rows) and the fixture helper rows_test
import sourcelinks as sl

def tree(area=None, cons=None, tax=None):
    r = tempfile.mkdtemp()
    for d in ('data/place_inputs', 'data/species'): os.makedirs(os.path.join(r, d))
    json.dump({'area': area or {}}, open(os.path.join(r, 'data/place_inputs/p.json'), 'w'))
    json.dump(cons or {}, open(os.path.join(r, 'data/species/conservation.json'), 'w'))
    import rows_test; rows_test.put_tax(r, tax or {})   # each species row's own match (#1802)
    return r

class T(unittest.TestCase):
    def test_each_kind_makes_its_link(self):
        self.assertEqual(sl.link('gbif-occurrence', '6469694574'), 'https://www.gbif.org/occurrence/6469694574')
        self.assertEqual(sl.link('gbif-species', 1865107), 'https://www.gbif.org/species/1865107')
        self.assertEqual(sl.link('wikidata', 'Q60744142'), 'https://www.wikidata.org/wiki/Q60744142')
        self.assertEqual(sl.link('wikipedia-title', 'Amelanchier alnifolia'), 'https://en.wikipedia.org/wiki/Amelanchier_alnifolia')
        self.assertEqual(sl.link('wikipedia-revision', '123'), 'https://en.wikipedia.org/w/index.php?oldid=123')

    def test_an_unknown_kind_or_a_wrong_shape_has_no_link(self):
        self.assertIsNone(sl.link('padus', '1')); self.assertIsNone(sl.link('wikidata', '60744142')); self.assertIsNone(sl.link('gbif-occurrence', 'abc')); self.assertIsNone(sl.link('gbif-occurrence', None))

    def test_evidence_link(self):
        self.assertEqual(sl.evidence_link('gbif:1865107:outline:6469694574'), 'https://www.gbif.org/occurrence/6469694574')
        self.assertEqual(sl.evidence_link('https://en.wikipedia.org/wiki/X'), 'https://en.wikipedia.org/wiki/X')
        self.assertIsNone(sl.evidence_link('search')); self.assertIsNone(sl.evidence_link('gbif:1:outline')); self.assertIsNone(sl.evidence_link('gbif:x:outline:5'))

    def test_check_passes_good_ids_and_leaves_bare_search_to_place_inputs(self):
        r = tree({'a': 'gbif:1:outline:2', 'b': 'search'}, {'x': {'c': 'LC', 'q': 'Q1'}}, {'x': {'key': 7}})
        self.assertEqual(sl.check(r), [])

    def test_a_manual_taxonomy_entry_needs_no_gbif_key(self):
        self.assertEqual(sl.check(tree(tax={'x': {'src': 'manual', 'rank': 'CLASS'}})), [])
        self.assertEqual(len(sl.check(tree(tax={'x': {'src': 'gbif'}}))), 1)

    def test_check_names_each_id_it_cannot_turn_into_a_link(self):
        r = tree({'a': 'gbif:1:outline:zz', 'b': 'whatever'}, {'x': {'c': 'LC', 'q': '12'}, 'y': {'c': 'LC'}}, {'x': {'key': 'k'}})
        e = sl.check(r); self.assertEqual(len(e), 5); self.assertTrue(any('area evidence for a' in x for x in e) and any('Wikidata id' in x for x in e) and any('GBIF key' in x for x in e))

if __name__ == '__main__': unittest.main()


class OutlineLinks(unittest.TestCase):
    def test_rules(self):
        import sourcelinks as sl
        self.assertIn('osmtype=R&osmid=9450443', sl.link('osm-feature', 'R9450443')); self.assertIsNone(sl.link('osm-feature', '9450443'))
        self.assertIn('Unit_Nm', sl.link('padus-unit', 'Acadia National Park'))
        self.assertEqual(sl.outline_link({'source': 'osm', 'oid': 'W5'}, {}), sl.link('osm-feature', 'W5')); self.assertIsNone(sl.outline_link({'source': 'osm'}, {}))
        self.assertIn('Unit_Nm', sl.outline_link({'source': 'padus'}, {'n': 'Acadia'}))
