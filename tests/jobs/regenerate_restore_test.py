import json, os, shutil, sys, tempfile, unittest
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', d))
import regenerate as T

TAB = {'oak': {'sk': 'taxon'}, 'deer': {'sk': 'taxon'}, 'red-sea': {'sk': 'resource', 'wiki': 'Red Sea'}, 'thin-soil': {'sk': 'resource', 'wiki': 'Soil'}, 'soil-and-nutrients': {'sk': 'resource'}}
PLACE = {'nodes': [{'id': 'oak', 'sp': 'oak'}, {'id': 'deer', 'sp': 'deer'}], 'raw': [['oak', 'deer']], 'ev': {'oak>deer': ['g']}}


def held(nid, sp): return {'nodes': [{'id': nid, 'sp': sp, 'xh': .3}], 'raw': [[nid, 'oak', 'r'], [nid, 'gone', 'r']], 'ev': {}}


class Restore(unittest.TestCase):
    def test_a_resource_with_a_picture_returns_with_the_links_that_still_have_both_ends(self):
        ch, back = T.restore(PLACE, held('water', 'red-sea'), TAB, lambda r: True)
        self.assertEqual(back, [('water', 'water')])
        self.assertEqual(ch['raw'], [['oak', 'deer'], ['water', 'oak', 'r']])
        self.assertEqual(ch['nodes'][-1], {'id': 'water', 'sp': 'red-sea', 'xh': .3})

    def test_nothing_returns_without_a_picture_or_a_link_or_for_a_species(self):
        self.assertEqual(T.restore(PLACE, held('water', 'red-sea'), TAB, lambda r: False), ({}, []))
        self.assertEqual(T.restore(dict(PLACE, nodes=[PLACE['nodes'][1]], raw=[]), held('water', 'red-sea'), TAB, lambda r: True), ({}, []))
        self.assertEqual(T.restore(PLACE, held('elm', 'elm'), dict(TAB, elm={'sk': 'taxon'}), lambda r: True), ({}, []))

    def test_a_specific_soil_replaces_the_plain_soil(self):
        p = {'nodes': PLACE['nodes'] + [{'id': 'soil', 'sp': 'soil-and-nutrients'}], 'raw': PLACE['raw'] + [['soil', 'oak', 'r']]}
        ch, back = T.restore(p, held('rock', 'thin-soil'), TAB, lambda r: True)
        self.assertEqual([n['sp'] for n in ch['nodes']], ['oak', 'deer', 'thin-soil'])
        self.assertEqual(ch['raw'], [['oak', 'deer'], ['rock', 'oak', 'r']])

    def test_the_record_is_emptied_once_the_node_is_back(self):
        root = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, root); os.makedirs(os.path.join(root, 'data', 'held'))
        f = os.path.join(root, 'data', 'held', 'x.json')
        with open(f, 'w') as fh: json.dump(held('water', 'red-sea'), fh)
        class W:
            places = {'x': PLACE}
            def update(self, pid, ch, dry=False): return {'status': 'updated'}
        W.root = root
        self.assertEqual(T.restore_held(W(), 'x', TAB, has_picture=lambda r: True), ['water'])
        self.assertFalse(os.path.exists(f))

    def test_a_held_species_with_a_found_record_returns_and_one_without_stays(self):   # Wrangel, 30 Dec
        h = {'nodes': [{'id': 'owl', 'sp': 'owl', 'xh': .9}, {'id': 'moss', 'sp': 'moss', 'xh': .1}, {'id': 'bear', 'sp': 'bear', 'xh': .8}],
             'raw': [['moss', 'owl'], ['owl', 'bear'], ['deer', 'bear']], 'ev': {'owl>bear': ['g']}}
        tab = dict(TAB, owl={'sk': 'taxon'}, moss={'sk': 'taxon'}, bear={'sk': 'taxon'})
        ch, back = T.restore(PLACE, h, tab, lambda r: False, frozenset({'owl', 'bear'}))
        self.assertEqual([x for x, _ in back], ['bear', 'owl'])   # bear hangs on the deer, then the owl on the bear
        self.assertNotIn('moss', [n['sp'] for n in ch['nodes']])
        self.assertEqual(ch['ev']['owl>bear'], ['g'])


class Usable(unittest.TestCase):
    def test_a_main_place_skips_a_pilot_row_that_is_not_ready(self):
        class W:
            def main_problems(self, sid): return ['no picture'] if sid == 'bare' else []
        rows = {'a': 'bare', 'b': 'ready', 'c': 'oak'}; tab = {'bare': {'stage': 'pilot'}, 'ready': {'stage': 'pilot'}, 'oak': {}}
        self.assertEqual(sorted(T.usable({}, rows, tab, W()).values()), ['oak', 'ready'])
        self.assertEqual(T.usable({'stage': 'pilot'}, rows, tab, W()), rows)


if __name__ == '__main__': unittest.main()
