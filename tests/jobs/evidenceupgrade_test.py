"""jobs/evidenceupgrade.py (#1326): upgrades `a` entries from a fake GloBI; nothing is downloaded."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'build', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import evidenceupgrade as U, diets, species

SPECIES = {'fox': 'Vulpes vulpes', 'vole': 'Microtus arvalis', 'owl': 'Bubo bubo', 'fish': 'Orestias', 'hare': 'Lepus europaeus', 'lynx': 'Lynx lynx'}
DIETS = {'fox': {'vole': ['a'], 'hare': ['a']}, 'owl': {'vole': ['a'], 'fish': ['a']}, 'lynx': {'hare': ['g', 'Lynx lynx', 'Lepus europaeus']}}


def tree():
    r = tempfile.mkdtemp(); os.makedirs(os.path.join(r, 'data', 'species'))
    json.dump({k: {'sid': k, 'latin': v, 'name': k} for k, v in SPECIES.items()}, open(os.path.join(r, 'data', 'species', 'species.json'), 'w'))
    for eater, prey in DIETS.items():
        d = os.path.join(r, 'data', 'diets', eater[:2]); os.makedirs(d, exist_ok=True)
        json.dump({'sid': eater, 'prey': {p: {'ev': ev, 'k': 'e'} for p, ev in prey.items()}}, open(os.path.join(d, eater + '.json'), 'w'))
    return r


def fake(a, b):   # a record for fox>vole at species level, for fox>hare at genus level only
    return 1 if (a, b) in (('Vulpes vulpes', 'Microtus arvalis'), ('Vulpes', 'Lepus')) else 0


def stored(r, prey, eater): return diets.table(r)[(prey, eater)]


TEXT = {'Vulpes vulpes': 'The red fox eats common voles and other small mammals.', 'Bubo bubo': 'The owl sleeps by day.'}


def fake_wiki(url):
    import urllib.parse
    t = urllib.parse.unquote(url.split('titles=')[1])
    return {'query': {'pages': {'1': {'title': t, 'extract': TEXT[t]}} if t in TEXT else {'-1': {'title': t, 'missing': ''}}}}


class Upgrade(unittest.TestCase):
    def test_upgrades_marks_and_skips_next_time(self):
        r = tree(); out = U.run(r, 100, fake, today='2026-12-03')
        self.assertEqual((out['total_a'], out['results']['species'], out['results']['genus'], out['results']['none']), (4, 1, 1, 2))
        self.assertEqual(stored(r, 'vole', 'fox'), {'ev': ['g', 'Vulpes vulpes', 'Microtus arvalis'], 'k': 'e', 'src': 'globi-recheck', 'at': '2026-12-03'})
        self.assertEqual(stored(r, 'hare', 'fox')['ev'], ['gg', 'Vulpes', 'Lepus'])
        self.assertEqual(stored(r, 'fish', 'owl'), {'ev': ['a'], 'k': 'e', 'src': 'globi-asked', 'at': '2026-12-03'})   # genus-only node, nothing found: still a, marked asked
        self.assertEqual(stored(r, 'hare', 'lynx')['ev'][0], 'g')   # a non-`a` entry is never touched
        self.assertEqual(U.todo(r), [])
        self.assertEqual(U.run(r, 100, fake)['asked'], 0)

    def test_dry_run_writes_nothing_and_limit_applies(self):
        r = tree(); out = U.run(r, 100, fake, dry=True)
        self.assertEqual((out['written'], out['asked']), (0, 4)); self.assertEqual(len(U.todo(r)), 4)
        self.assertEqual(U.run(r, 2, fake)['asked'], 2); self.assertEqual(len(U.todo(r)), 2)

    def test_failures_leave_entries_alone_and_stop_after_eight(self):
        r = tree()
        def bad(a, b): raise OSError('down')
        out = U.run(r, 100, bad); self.assertEqual(out['results']['error'], 4); self.assertEqual(len(U.todo(r)), 4)

    def test_wikipedia_pass_writes_w_for_a_named_prey_and_marks_the_rest_asked(self):
        r = tree(); nothing = lambda a, b: 0
        U.run(r, 100, nothing, today='2026-12-01')                      # GloBI finds nothing: all four `a` entries become globi-asked
        out = U.run(r, 100, nothing, today='2026-12-02', get=fake_wiki)
        self.assertEqual(out['wiki']['match'], 1)
        self.assertEqual(stored(r, 'vole', 'fox'), {'ev': ['w', 'Vulpes vulpes', 'Microtus arvalis'], 'k': 'e', 'src': 'wikipedia', 'at': '2026-12-02'})
        self.assertEqual(stored(r, 'fish', 'owl')['src'], 'wiki-asked'); self.assertEqual(stored(r, 'fish', 'owl')['ev'], ['a'])   # article without the prey
        self.assertEqual(stored(r, 'hare', 'fox')['src'], 'wiki-asked')
        self.assertIn('Matched sentences', U.render(out)); self.assertIn('common voles', U.render(out))
        again = U.run(r, 100, nothing, today='2026-12-03', get=fake_wiki)
        self.assertEqual(again['wiki']['asked'], 0)                     # nothing is asked twice
        self.assertEqual(U.todo(r), [])                                 # and an entry Wikipedia was asked about is not sent back to GloBI

    def test_gg_is_recoded_to_g_only_when_both_nodes_are_above_species_level(self):
        r = tree()
        d = os.path.join(r, 'data', 'diets', 'ow'); o = json.load(open(os.path.join(d, 'owl.json')))
        o['prey']['fish'] = {'ev': ['gg', 'Bubo', 'Orestias'], 'k': 'e', 'src': 'globi-recheck', 'at': '2026-12-01'}   # owl is a species node: stays gg
        o['prey']['vole'] = {'ev': ['gg', 'Bubo', 'Microtus'], 'k': 'e', 'src': 'globi-recheck', 'at': '2026-12-01'}
        json.dump(o, open(os.path.join(d, 'owl.json'), 'w'))
        s = json.load(open(os.path.join(r, 'data', 'species', 'species.json'))); s['bug2'] = {'sid': 'bug2', 'latin': 'Insecta', 'name': 'Insects'}; s['cat'] = {'sid': 'cat', 'latin': 'Felidae', 'name': 'Cats'}
        json.dump(s, open(os.path.join(r, 'data', 'species', 'species.json'), 'w'))
        os.makedirs(os.path.join(r, 'data', 'diets', 'ca'), exist_ok=True)
        json.dump({'sid': 'cat', 'prey': {'bug2': {'ev': ['gg', 'Felidae', 'Insecta'], 'k': 'e', 'src': 'globi-recheck', 'at': '2026-12-01'}}}, open(os.path.join(r, 'data', 'diets', 'ca', 'cat.json'), 'w'))
        out = U.run(r, 0, fake)
        self.assertEqual(out['recoded'], 1); self.assertEqual(stored(r, 'bug2', 'cat')['ev'], ['g', 'Felidae', 'Insecta'])
        self.assertEqual(stored(r, 'fish', 'owl')['ev'][0], 'gg')

    def test_set_entries_refuses_a_pair_not_in_the_table(self):
        r = tree()
        with self.assertRaises(KeyError): diets.set_entries(r, {('nope', 'fox'): {'ev': ['a']}})


if __name__ == '__main__': unittest.main()
