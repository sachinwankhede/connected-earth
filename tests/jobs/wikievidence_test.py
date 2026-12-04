"""jobs/wikievidence.py (#1342): the Wikipedia match on a fake article; nothing is downloaded."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'build', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import wikievidence as W

SPECIES = {'fox': {'latin': 'Vulpes vulpes', 'name': 'Red fox'}, 'vole': {'latin': 'Microtus arvalis', 'name': 'Common vole'}, 'hare': {'latin': 'Lepus europaeus', 'name': 'European hare'}, 'bug': {'latin': 'Insecta', 'name': 'Insects'}, 'owl': {'latin': 'Bubo bubo', 'name': 'Eurasian eagle-owl'}}
DIETS = {'fox': {'vole': 'globi-asked', 'hare': 'globi-asked', 'bug': 'globi-asked'}, 'owl': {'hare': 'globi-asked', 'vole': None}}
TEXT = {'Vulpes vulpes': 'The red fox is a canid. It mostly eats common voles and other small mammals. Foxes are eaten by wolves. The fox does not eat European hare. Insecta are a large group; the fox feeds on insects.',
        'Bubo bubo': 'The owl hunts the European hare at night.'}


def tree():
    r = tempfile.mkdtemp(); os.makedirs(os.path.join(r, 'data', 'species'))
    json.dump({k: dict(v, sid=k) for k, v in SPECIES.items()}, open(os.path.join(r, 'data', 'species', 'species.json'), 'w'))
    for eater, prey in DIETS.items():
        d = os.path.join(r, 'data', 'diets', eater[:2]); os.makedirs(d, exist_ok=True)
        json.dump({'sid': eater, 'prey': {p: dict({'ev': ['a'], 'k': 'e'}, **({'src': s} if s else {})) for p, s in prey.items()}}, open(os.path.join(d, eater + '.json'), 'w'))
    return r


def fake(url):
    import urllib.parse
    t = urllib.parse.unquote(url.split('titles=')[1])
    return {'query': {'pages': {'1': {'title': t, 'extract': TEXT[t]}} if t in TEXT else {'-1': {'title': t, 'missing': ''}}}}


class Match(unittest.TestCase):
    def test_exact_name_with_an_eating_word_matches_but_not_reversed_or_negated(self):
        t = TEXT['Vulpes vulpes']
        self.assertIn('common voles', W.match(t, {'common vole', 'microtus arvalis'}))   # plural s allowed
        self.assertIsNone(W.match(t, {'wolf'}))             # not in the text as a prey at all
        self.assertIsNone(W.match('Foxes are eaten by wolves.', {'wolves'}))   # reversed: the fox is the prey
        self.assertIsNone(W.match(t, {'european hare', 'lepus europaeus'}))      # negated
    def test_names_need_four_letters(self):
        self.assertEqual(W.names_of({'latin': 'Ox', 'name': 'Ox'}), set())


class Run(unittest.TestCase):
    def test_only_globi_asked_entries_are_looked_at_and_nothing_is_written(self):
        r = tree(); before = sorted(os.listdir(os.path.join(r, 'data')))
        self.assertEqual(W.todo(r), [('fox', 'bug'), ('fox', 'hare'), ('fox', 'vole'), ('owl', 'hare')])
        out = W.run(r, 10, 1, fake)
        res = {(x['eater'], x['prey']): x['result'] for x in out['rows']}
        self.assertEqual(res[('Vulpes vulpes', 'Microtus arvalis')], 'match')
        self.assertEqual(res[('Vulpes vulpes', 'Lepus europaeus')], 'no match')
        self.assertEqual(res[('Bubo bubo', 'Lepus europaeus')], 'match')
        self.assertEqual(sorted(os.listdir(os.path.join(r, 'data'))), before)
        self.assertIn('Matched sentences', W.render(out))

    def test_request_limit_stops_the_run(self):
        out = W.run(tree(), 10, 1, fake, max_requests=1)
        self.assertEqual(out['requests'], 1); self.assertIn('request limit', out['stopped'])


if __name__ == '__main__': unittest.main()
