"""build/evidence_report.py (#1326): counts feeding links by evidence level; read only."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import evidence_report as R, species


def place(**kw):
    p = {'id': 'x', 'level': 'local', 'nodes': [{'id': 'grass', 'latin': 'Poa'}, {'id': 'deer', 'latin': 'Cervus canadensis'}, {'id': 'wolf', 'latin': 'Canis lupus'}, {'id': 'sun'}],
         'raw': [['sun', 'grass'], ['grass', 'deer'], ['deer', 'wolf', 's']],
         'ev': {'grass>deer': ['g', 'Cervus canadensis', 'Poa'], 'deer>wolf': ['gf', 'Canis lupus', 'Cervus canadensis']}}
    p.update(kw); return p


class Helpers(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(R.classify({'stage': 'pilot', 'level': 'local'}), 'pilot')
        self.assertEqual(R.classify({'level': 'national'}), 'main park'); self.assertEqual(R.classify({}), 'main world')

    def test_links_skip_resource_links_and_carry_the_entry(self):
        ls = list(R.links_of(place()))
        self.assertEqual([(a, b) for a, b, _e in ls], [('grass', 'deer'), ('deer', 'wolf')]); self.assertEqual(ls[1][2][0], 'gf')

    def test_level_defaults_to_none_and_ignores_unknown_codes(self):
        self.assertEqual((R.level(None), R.level(['g', 'a', 'b']), R.level(['zz'])), ('none', 'g', 'none'))

    def test_names_must_be_the_two_species_of_the_link(self):
        p = place()
        self.assertFalse(R.names_mismatch(p, 'grass', 'deer', ['g', 'Cervus canadensis', 'Poa']))
        self.assertTrue(R.names_mismatch(p, 'grass', 'deer', ['g', 'Cervus elaphus', 'Poa']))
        self.assertFalse(R.names_mismatch(p, 'grass', 'deer', ['a']))   # an `a` entry names no species


class Report(unittest.TestCase):
    def test_counts_by_level_and_the_weak_share_cap(self):
        real = species.join; species.join = lambda p, tab: p
        try:
            with tempfile.TemporaryDirectory() as r:
                os.makedirs(os.path.join(r, 'data', 'places'))
                json.dump(place(), open(os.path.join(r, 'data', 'places', 'x.json'), 'w'))
                json.dump(place(id='y', level=None, ev={'grass>deer': ['a']}), open(os.path.join(r, 'data', 'places', 'y.json'), 'w'))
                out = R.report(r, ('gf', 'a'), 0.6, tab={})
                self.assertEqual(out['main park']['by']['g'], 1); self.assertEqual(out['main park']['by']['gf'], 1)
                self.assertEqual((out['main park']['pass'], out['main park']['places']), (1, 1))   # 1 of 2 links weak = 50%, within 60%
                w = out['main world']; self.assertEqual((w['by']['a'], w['by']['none'], w['pass']), (1, 1, 0))   # both links weak = 100%
                self.assertEqual(R.report(r, ('gf', 'a'), 1.0, tab={})['main world']['pass'], 1)
        finally: species.join = real


if __name__ == '__main__': unittest.main()
