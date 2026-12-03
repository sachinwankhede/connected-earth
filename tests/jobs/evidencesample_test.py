"""jobs/evidencesample.py (#1326): samples stored evidence entries and re-asks GloBI; the query is a fake here, so nothing is downloaded."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'build', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import evidencesample as E

SPECIES = {'fox': 'Vulpes vulpes', 'vole': 'Microtus arvalis', 'owl': 'Bubo bubo', 'fish': 'Orestias', 'bear': 'Ursus arctos horribilis', 'elk': 'Cervus canadensis'}
DIETS = {'fox': {'vole': ['a'], 'elk': ['a']}, 'owl': {'vole': ['a'], 'fish': ['a']}, 'bear': {'elk': ['g', 'Ursus arctos', 'Cervus canadensis']}}


def tree():
    r = tempfile.mkdtemp(); os.makedirs(os.path.join(r, 'data', 'species'))
    json.dump({k: {'sid': k, 'latin': v, 'name': k} for k, v in SPECIES.items()}, open(os.path.join(r, 'data', 'species', 'species.json'), 'w'))
    for eater, prey in DIETS.items():
        d = os.path.join(r, 'data', 'diets', eater[:2]); os.makedirs(d, exist_ok=True)
        json.dump({'sid': eater, 'prey': {p: {'ev': ev, 'k': 'e'} for p, ev in prey.items()}}, open(os.path.join(d, eater + '.json'), 'w'))
    return r


class Names(unittest.TestCase):
    def test_species_and_genus_names(self):
        self.assertEqual((E.species_name('Ursus arctos horribilis'), E.species_name('Orestias'), E.species_name(None)), ('Ursus arctos', None, None))
        self.assertEqual((E.genus('Orestias'), E.genus('')), ('Orestias', None))


class Check(unittest.TestCase):
    def test_finest_level_with_a_record(self):
        seen = []
        def q(a, b): seen.append((a, b)); return 3 if (a, b) == ('Vulpes', 'Microtus') else 0
        self.assertEqual(E.check('Vulpes vulpes', 'Microtus arvalis', q)[0], 'genus')
        self.assertEqual(seen, [('Vulpes vulpes', 'Microtus arvalis'), ('Vulpes', 'Microtus')])
        self.assertEqual(E.check('Vulpes vulpes', 'Microtus arvalis', lambda a, b: 1)[0], 'species')
        self.assertEqual(E.check('Vulpes vulpes', 'Microtus arvalis', lambda a, b: 0)[0], 'none')
        self.assertEqual(E.check('Bubo bubo', 'Orestias', lambda a, b: 0)[0], 'none')   # a genus-only node: asked at genus level only
        self.assertEqual(E.check('', 'Orestias', lambda a, b: 1)[0], 'unnamed')


class Run(unittest.TestCase):
    def test_sample_counts_by_stored_code_and_never_writes(self):
        r = tree(); before = sorted(os.listdir(os.path.join(r, 'data')))
        out = E.run(r, n_a=10, n_other=10, seed=1, query=lambda a, b: 2 if a == 'Vulpes vulpes' else 0)
        a, g = out['by_stored_code']['a'], out['by_stored_code']['g']
        self.assertEqual(a['asked'], 4); self.assertEqual(a['species'], 2); self.assertEqual(g['asked'], 1); self.assertEqual(sorted(os.listdir(os.path.join(r, 'data'))), before)
        self.assertEqual(a['species'] + a['genus'] + a['none'] + a['unnamed'] + a['error'], a['asked']); self.assertEqual(a['genus_node'], 1)
        self.assertIn('| a | 4 |', E.render(out))

    def test_stops_at_the_call_limit_and_after_repeated_failures(self):
        r = tree()
        self.assertIn('call limit', E.run(r, 10, 10, 1, query=lambda a, b: 0, max_calls=2)['stopped'])
        def bad(a, b): raise OSError('down')
        out = E.run(r, 10, 10, 1, query=bad); self.assertIn('failed requests', out['stopped']) if out['calls'] >= 8 else self.assertEqual(out['stopped'], '')
        self.assertEqual(out['by_stored_code']['a']['error'] + out['by_stored_code']['g']['error'], out['calls'])


if __name__ == '__main__': unittest.main()
