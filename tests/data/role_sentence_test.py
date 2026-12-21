#!/usr/bin/env python3
"""#1921: a role-v1 species description is built, not stored: lib/roledesc.py and build/species.py join()."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import roledesc, species


class RoleSentence(unittest.TestCase):
    def test_sentence_with_and_without_a_count(self):
        self.assertEqual(roledesc.sentence('Mallard', 'Anas platyrhynchos', 2, 21), 'Mallard (Anas platyrhynchos): eats plants or other primary food sources. Recorded 21 times near the park in GBIF.')
        self.assertEqual(roledesc.sentence('Mallard', 'Anas platyrhynchos', 2, 1).endswith('Recorded 1 time near the park in GBIF.'), True)
        self.assertEqual(roledesc.sentence('Oak', 'Quercus', 1), 'Oak (Quercus): a plant that turns sunlight into food.')
        self.assertIsNone(roledesc.sentence('Oak', 'Quercus', 0)); self.assertIsNone(roledesc.sentence('', 'Quercus', 1))
        self.assertTrue(roledesc.sentence('Oak', 'Quercus', 1, 1234).endswith('Recorded 1,234 times near the park in GBIF.'))

    def test_parse_reads_the_stored_template_and_nothing_else(self):
        self.assertEqual(roledesc.parse('Oak (Quercus): a plant that turns sunlight into food. Recorded 8 times near the park in GBIF.'), ('Oak', 'Quercus', 1, 8))
        self.assertIsNone(roledesc.parse('A leafy tree of the valley slopes.'))

    def test_join_builds_the_sentence_from_the_current_row_and_the_node_count(self):
        tab = {'oak': {'sid': 'ab12', 'latin': 'Quercus', 'name': 'Valley oak', 'tl': 1, 'wiki': 'Quercus', 'ic': 'x', 'sk': 'taxon', 'descFrom': {'rule': 'role-v1', 'at': '2026-12-21'}}}
        eco = {'id': 'p', 'nodes': [{'id': 'oak', 'sp': 'ab12', 'xh': 0.5, 'rc': 12}, {'id': 'oak2', 'sp': 'ab12', 'xh': 0.6}]}
        out = species.join(eco, tab)['nodes']
        self.assertEqual(out[0]['desc'], 'Valley oak (Quercus): a plant that turns sunlight into food. Recorded 12 times near the park in GBIF.')
        self.assertEqual(out[1]['desc'], 'Valley oak (Quercus): a plant that turns sunlight into food.')   # no count: no count in the sentence
        self.assertNotIn('rc', out[0]); self.assertNotIn('descFrom', out[0])   # the app receives the sentence, not the parts

    def test_a_row_that_still_stores_its_text_is_not_rebuilt(self):   # until the data job drops the stored sentences, the stored text is shown as it is
        tab = {'oak': {'sid': 'ab12', 'latin': 'Quercus', 'name': 'Oak', 'tl': 1, 'wiki': 'Quercus', 'ic': 'x', 'sk': 'taxon', 'desc': 'Oak (Quercus): a plant that turns sunlight into food. Recorded 1 times near the park in GBIF.', 'descFrom': {'rule': 'role-v1', 'at': '2026-12-21'}}}
        self.assertEqual(species.join({'id': 'p', 'nodes': [{'id': 'oak', 'sp': 'ab12', 'xh': 0.5}]}, tab)['nodes'][0]['desc'], tab['oak']['desc'])

    def test_a_legacy_row_and_a_node_that_stores_its_own_text_are_untouched(self):
        tab = {'oak': {'sid': 'ab12', 'latin': 'Quercus', 'name': 'Oak', 'tl': 1, 'wiki': 'Quercus', 'ic': 'x', 'sk': 'taxon', 'desc': 'A tree.', 'descFrom': {'rule': 'legacy'}}}
        self.assertEqual(species.join({'id': 'p', 'nodes': [{'id': 'oak', 'sp': 'ab12', 'xh': 0.5, 'rc': 3}]}, tab)['nodes'][0]['desc'], 'A tree.')
        tab['oak']['descFrom'] = {'rule': 'role-v1', 'at': '2026-12-21'}
        self.assertEqual(species.join({'id': 'p', 'nodes': [{'id': 'oak', 'sp': 'ab12', 'xh': 0.5, 'desc': 'Own text.'}]}, tab)['nodes'][0]['desc'], 'Own text.')

    def test_validator_accepts_a_role_v1_row_with_no_text_and_refuses_one_that_cannot_build(self):
        import tempfile, json, speciessource
        for good, name in ((True, 'Oak'), (False, '')):
            d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'species', 'rows', 'ab'))
            row = {'sid': 'ab12', 'latin': 'Quercus', 'name': name, 'tl': 1, 'sk': 'taxon', 'descFrom': {'rule': 'role-v1', 'at': '2026-12-21'}}
            json.dump(row, open(os.path.join(d, 'data', 'species', 'rows', 'ab', 'ab12.json'), 'w'))
            self.assertEqual(speciessource.desc_counts(d)[2], 0 if good else 1)


if __name__ == '__main__': unittest.main()
