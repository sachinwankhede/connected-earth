import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'jobs'))
import regenerate as T

ROWS = {'sunlight': 'sunlight', 'oak': 'quercus', 'deer': 'cervus', 'wolf': 'canis', 'moss': 'bryum', 'fox': 'vulpes'}
PLACE = {'nodes': [{'id': 'sun', 'sp': 'sunlight', 'xh': .1}, {'id': 'oak', 'sp': 'quercus', 'xh': .3}, {'id': 'deer', 'sp': 'cervus', 'xh': .6}],
         'raw': [['sun', 'oak', 'r'], ['oak', 'deer']], 'ev': {'oak>deer': ['g', 'x', 'y']}}


def gen(**kw):
    g = {'nodes': [{'id': 'sun', 'name': 'Sunlight', 'xh': .1}, {'id': 'oak', 'name': 'Oak', 'xh': .3}, {'id': 'deer', 'name': 'Deer', 'xh': .6}, {'id': 'wolf', 'name': 'Wolf', 'xh': .8}, {'id': 'moss', 'name': 'Moss', 'xh': .2}],
         'raw': [['sun', 'moss', 'r'], ['moss', 'deer'], ['deer', 'wolf']], 'ev': {'moss>deer': ['g', 'a', 'b'], 'deer>wolf': ['w', 'c', 'd']}}
    g.update(kw); return g


class Missing(unittest.TestCase):
    def test_a_species_with_a_sourced_link_and_no_row_is_reported(self):
        rows = {k: v for k, v in ROWS.items() if k != 'wolf'}
        m = T.missing(PLACE, gen(), rows)
        self.assertEqual([x['name'] for x in m], ['Wolf']); self.assertIsNone(m[0]['tl'])

    def test_a_missing_eater_of_plants_only_gets_no_level(self):   # a raw link is [eaten, eater]; only plant links in the web does not make an animal a plant-eater (a shrew, 7 Dec)
        g = gen(); g['nodes'].append({'id': 'rabbit', 'name': 'Rabbit', 'xh': .5}); g['raw'] += [['sun', 'oak', 'r'], ['oak', 'rabbit']]; g['ev']['oak>rabbit'] = ['g', 'a', 'b']
        m = {x['name']: x['tl'] for x in T.missing(PLACE, g, ROWS)}
        self.assertIsNone(m['Rabbit'])

    def test_nothing_is_reported_when_every_species_has_a_row(self): self.assertEqual(T.missing(PLACE, gen(), ROWS), [])


class Merge(unittest.TestCase):
    def test_adds_a_species_with_a_sourced_link_and_its_sun_link(self):
        n, r, ev, added = T.merge(PLACE, gen(), ROWS)
        self.assertEqual(added, ['moss', 'wolf'])
        self.assertIn(['moss', 'deer'], r); self.assertIn(['deer', 'wolf'], r); self.assertIn(['sun', 'moss', 'r'], r)
        self.assertIn('moss>deer', ev); self.assertIn('deer>wolf', ev); self.assertEqual(ev['oak>deer'], ['g', 'x', 'y'])

    def test_a_link_with_no_evidence_adds_nothing(self):
        n, r, ev, added = T.merge(PLACE, gen(ev={}), ROWS)
        self.assertEqual((added, r, len(n)), ([], PLACE['raw'], 3))

    def test_a_species_with_no_row_is_left_out(self):
        n, r, ev, added = T.merge(PLACE, gen(), {k: v for k, v in ROWS.items() if k != 'wolf'})
        self.assertEqual(added, ['moss']); self.assertNotIn(['deer', 'wolf'], r)

    def test_a_clashing_id_gets_a_new_one_and_the_place_is_not_changed(self):
        before = repr(PLACE)
        g = gen(); g['nodes'][4]['id'] = 'oak'; g['nodes'][1]['id'] = 'oak0'; g['raw'] = [['oak', 'deer']]
        n, r, ev, added = T.merge(PLACE, g, ROWS)
        self.assertEqual(repr(PLACE), before); self.assertEqual(added, [])

    def test_every_added_node_has_a_link(self):
        n, r, ev, added = T.merge(PLACE, gen(), ROWS)
        linked = {x for e in r for x in e[:2]}
        self.assertTrue(all(i in linked for i in added))

    def test_a_rain_or_soil_node_the_place_lacks_comes_with_the_link_that_needs_it(self):
        rows = dict(ROWS, rain='rain')
        g = gen(); g['nodes'].append({'id': 'rain', 'name': 'Rain', 'xh': .05}); g['raw'].append(['rain', 'moss', 'r'])
        n, r, ev, added = T.merge(PLACE, g, rows)
        ids = {x['id'] for x in n}
        self.assertIn('rain', ids); self.assertIn(['rain', 'moss', 'r'], r)
        self.assertTrue(all(e[0] in ids and e[1] in ids for e in r), 'every link names a node the place has')


class Where(unittest.TestCase):
    def test_a_state_code_becomes_its_name_and_an_unknown_place_is_refused(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'lib')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'build'))
        self.assertEqual(T.where({'states': ['02']}), ({'state': 'Alaska'}, 'Alaska'))
        self.assertEqual(T.where({'country': '450'})[1], 'Madagascar')
        self.assertEqual(T.where({}), (None, None))


class Cap(unittest.TestCase):
    def test_a_live_run_takes_up_to_100_places_and_refuses_more(self):
        import io, contextlib
        for n, code in ((101, 1),):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf): rc = T.main(['--ids', '|'.join('p%d' % i for i in range(n))])
            self.assertEqual(rc, code); self.assertIn('give 1 to 100 place ids', buf.getvalue())


class Radius(unittest.TestCase):
    def _main(self, ids):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): rc = T.main(['--ids', ids, '--dry'])
        return rc, buf.getvalue()

    def test_a_radius_that_is_not_a_number_or_out_of_range_is_refused(self):
        for ids in ('a:x', 'a:0', 'a:-5', 'a:1001'):
            rc, out = self._main(ids); self.assertEqual(rc, 1, ids); self.assertIn('input error', out)

    def test_the_radius_reaches_the_build_only_for_a_place_with_no_outline(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
        no_outline, with_outline = 'whaldabra', 'whkilimanjaro'   # a place without and one with a file in data/outlines
        if not (os.path.exists(os.path.join(root, 'data/places', no_outline + '.json')) and os.path.exists(os.path.join(root, 'data/places', with_outline + '.json'))): self.skipTest('places not in this checkout')
        has = lambda i: os.path.exists(os.path.join(root, 'data/outlines', i + '.json'))
        if has(no_outline) or not has(with_outline): self.skipTest('outline files changed')
        seen = {}
        def build(cand, pid, full, work, outline): seen[pid] = (cand.get('radius'), bool(outline)); return None, 'stub'
        T.run(root, [no_outline, with_outline], dry=True, build=build, radii={no_outline: 40, with_outline: 40})
        self.assertEqual(seen[no_outline], (40, False)); self.assertEqual(seen[with_outline], (None, True))


if __name__ == '__main__': unittest.main()
