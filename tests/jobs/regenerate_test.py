import os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'jobs'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'lib')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'build'))
import regenerate as T

ROWS = {'sunlight': 'sunlight', 'oak': 'quercus', 'deer': 'cervus', 'wolf': 'canis', 'moss': 'bryum', 'fox': 'vulpes'}
PLACE = {'nodes': [{'id': 'sun', 'sp': 'sunlight', 'xh': .1}, {'id': 'oak', 'sp': 'quercus', 'xh': .3}, {'id': 'deer', 'sp': 'cervus', 'xh': .6}],
         'raw': [['sun', 'oak', 'r'], ['oak', 'deer']], 'ev': {'oak>deer': ['g', 'x', 'y']}}


def gen(**kw):
    g = {'nodes': [{'id': 'sun', 'name': 'Sunlight', 'xh': .1}, {'id': 'oak', 'name': 'Oak', 'xh': .3}, {'id': 'deer', 'name': 'Deer', 'xh': .6}, {'id': 'wolf', 'name': 'Wolf', 'xh': .8}, {'id': 'moss', 'name': 'Moss', 'xh': .2}],
         'raw': [['sun', 'moss', 'r'], ['moss', 'deer'], ['deer', 'wolf']], 'ev': {'moss>deer': ['g', 'a', 'b'], 'deer>wolf': ['w', 'c', 'd']}}
    g.update(kw); return g

class OwnLinks(unittest.TestCase):   # links between two species a place has, also when the builder did not pick them
    TAB = {'ficus': {'sk': 'taxon', 'tl': 1, 'latin': 'Ficus alba', 'tax': {'kingdom': 'Plantae', 'family': 'Moraceae'}},
           'bat': {'sk': 'taxon', 'tl': 2, 'latin': 'Pteropus niger', 'tax': {'kingdom': 'Animalia', 'class': 'Mammalia', 'order': 'Chiroptera', 'phylum': 'Chordata'}},
           'bird': {'sk': 'taxon', 'tl': 3, 'latin': 'Corvus albus', 'tax': {'kingdom': 'Animalia', 'class': 'Aves', 'order': 'Passeriformes', 'phylum': 'Chordata'}}}
    PLACE = {'nodes': [{'id': k, 'sp': k} for k in ('ficus', 'bat', 'bird')], 'raw': []}

    def test_adds_a_recorded_plausible_link_and_nothing_else(self):
        says = {'Pteropus niger': ['Ficus'], 'Corvus albus': ['Pteropus niger']}   # a crow does not eat a bat
        r, ev = T.own_links(self.PLACE, self.TAB, says.get)
        self.assertEqual((r, ev), ([['ficus', 'bat']], {'ficus>bat': ['gg', 'Pteropus niger', 'Ficus alba']}))
        self.assertEqual(T.own_links(dict(self.PLACE, raw=r), self.TAB, says.get)[0], [])

    def test_a_failed_request_adds_nothing(self):
        self.assertEqual(T.own_links(self.PLACE, self.TAB, lambda n: None), ([], {}))

class StampSources(unittest.TestCase):   # #1959: a source is dated only when it was really read
    SRC = [{'title': 'Wikipedia: X', 'url': 'u', 'at': '2026-12-01', 'rev': 3}, {'title': 'GBIF: species occurrence records', 'url': 'g', 'at': 'unknown'}, {'title': 'GloBI: Global Biotic Interactions', 'url': 'b', 'at': 'unknown'}]

    def test_only_the_named_source_is_dated(self):
        s = T.stamp_source({'sources': self.SRC}, 'GBIF', '2026-12-21')
        self.assertEqual([x['at'] for x in s], ['2026-12-01', '2026-12-21', 'unknown'])   # Wikipedia keeps its day, GloBI was not read so stays unknown
        self.assertEqual(self.SRC[1]['at'], 'unknown')   # the place is not changed

    def test_a_source_that_already_has_a_day_or_a_place_without_one_gives_nothing(self):
        self.assertIsNone(T.stamp_source({'sources': [{'title': 'GBIF: x', 'at': '2026-12-02'}]}, 'GBIF', '2026-12-21'))
        self.assertIsNone(T.stamp_source({'sources': [{'title': 'Wikipedia: X', 'at': 'unknown'}]}, 'GBIF', '2026-12-21'))
        self.assertIsNone(T.stamp_source({}, 'GBIF', '2026-12-21'))

    def test_the_evidence_run_dates_the_gbif_entry_through_the_place_writer(self):
        calls = []
        w = type('W', (), {'update': lambda self, pid, ch, dry=False: calls.append((pid, ch, dry)) or {'status': 'updated'}})()
        place = {'id': 'p', 'sources': self.SRC, 'nodes': []}
        import tempfile
        r = T.evidence_only(place, None, tempfile.mkdtemp(), dry=True, evidence=lambda *a, **k: ({}, []), w=w, today='2026-12-21')
        self.assertTrue(r.get('gbif_dated')); self.assertEqual(calls[0][1]['sources'][1]['at'], '2026-12-21'); self.assertEqual(calls[0][1]['sources'][2]['at'], 'unknown')

class StampRead(unittest.TestCase):   # #1544: GBIF and GloBI are dated only when the draft step read them without a failed request
    SRC = StampSources.SRC

    def _work(self, body):
        import tempfile, json, os
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'drafts'))
        if body is not None: json.dump(body, open(os.path.join(d, 'drafts', 'p.json'), 'w'))
        return d

    def test_clean_read_needs_a_draft_without_failed_requests(self):
        self.assertTrue(T.read_clean(self._work({'id': 'p'}), 'p'))
        self.assertFalse(T.read_clean(self._work({'id': 'p', 'failed': 2}), 'p'))
        self.assertFalse(T.read_clean(self._work(None), 'p'))

    def test_both_entries_are_dated_and_others_keep_their_day(self):
        s = T.stamp_read({'sources': self.SRC}, '2026-12-21')
        self.assertEqual([x['at'] for x in s], ['2026-12-01', '2026-12-21', '2026-12-21'])
        self.assertEqual(self.SRC[1]['at'], 'unknown')

    def test_nothing_to_date_gives_none(self):
        self.assertIsNone(T.stamp_read({'sources': [{'title': 'GBIF: x', 'at': '2026-12-02'}, {'title': 'GloBI: y', 'at': '2026-12-02'}]}, '2026-12-21'))
        self.assertIsNone(T.stamp_read({}, '2026-12-21'))

class Missing(unittest.TestCase):
    def test_a_species_with_a_sourced_link_and_no_row_is_reported(self):
        rows = {k: v for k, v in ROWS.items() if k != 'wolf'}
        m = T.missing(PLACE, gen(), rows)
        self.assertEqual([x['name'] for x in m], ['Wolf']); self.assertNotIn('tl', m[0])

    def test_a_missing_eater_of_plants_only_gets_no_level(self):   # a raw link is [eaten, eater]; only plant links in the web does not make an animal a plant-eater (a shrew, 7 Dec)
        g = gen(); g['nodes'].append({'id': 'rabbit', 'name': 'Rabbit', 'xh': .5}); g['raw'] += [['sun', 'oak', 'r'], ['oak', 'rabbit']]; g['ev']['oak>rabbit'] = ['g', 'a', 'b']
        m = {x['name']: x for x in T.missing(PLACE, g, ROWS)}
        self.assertNotIn('tl', m['Rabbit'])

    def test_nothing_is_reported_when_every_species_has_a_row(self): self.assertEqual(T.missing(PLACE, gen(), ROWS), [])

class BaseNodes(unittest.TestCase):   # #1544: regenerate adds the sunlight node a place lacks
    TAB = {'sunlight': {'sk': 'resource', 'cat': 'abiotic'}, 'quercus': {'sk': 'taxon', 'tl': 1}, 'bryum': {'sk': 'taxon', 'tl': 1}, 'cervus': {'sk': 'taxon', 'tl': 2}}

    def place(self, **kw):
        p = {'nodes': [{'id': 'oak', 'sp': 'quercus', 'xh': .3}, {'id': 'moss', 'sp': 'bryum', 'xh': .4}, {'id': 'deer', 'sp': 'cervus', 'xh': .6}], 'raw': [['oak', 'deer'], ['moss', 'deer']]}
        p.update(kw); return p

    def test_a_place_with_no_sunlight_gets_the_node_linked_to_each_plant_only(self):
        nodes, raw = T.base_nodes(self.place(), self.TAB)
        self.assertEqual(nodes, [{'id': 'sun', 'sp': 'sunlight', 'xh': 0.12}])
        self.assertEqual(raw, [['sun', 'oak', 'r'], ['sun', 'moss', 'r']])   # the animal is not linked to the sun

    def test_nothing_is_added_when_the_place_has_sunlight_or_no_plant(self):
        have = self.place(); have['nodes'].append({'id': 'sun', 'sp': 'sunlight', 'xh': .1})
        self.assertEqual(T.base_nodes(have, self.TAB), ([], []))
        self.assertEqual(T.base_nodes(self.place(nodes=[{'id': 'deer', 'sp': 'cervus', 'xh': .6}]), self.TAB), ([], []))   # a node with no link would break N3

    def test_rainfall_and_soil_come_too_and_a_specific_soil_is_kept(self):
        tab = dict(self.TAB, rainfall={'sk': 'resource'}, **{'soil-and-nutrients': {'sk': 'resource'}, 'thin-alpine-soil': {'sk': 'resource'}})
        nodes, raw = T.base_nodes(self.place(), tab)
        self.assertEqual([n['id'] for n in nodes], ['sun', 'rain', 'soil'])
        self.assertEqual(len(raw), 6)
        p = self.place(); p['nodes'].append({'id': 'ground', 'sp': 'thin-alpine-soil', 'xh': .8}); p['raw'].append(['ground', 'oak', 'r'])
        self.assertEqual([n['id'] for n in T.base_nodes(p, tab)[0]], ['sun', 'rain'])

    def test_the_id_does_not_clash_with_a_node_of_the_place(self):
        p = self.place(); p['nodes'].append({'id': 'sun', 'sp': 'cervus', 'xh': .9})
        self.assertEqual(T.base_nodes(p, self.TAB)[0][0]['id'], 'sun2')

class Merge(unittest.TestCase):
    def test_adds_a_species_with_a_sourced_link_and_its_sun_link(self):
        n, r, ev, added = T.merge(PLACE, gen(), ROWS)
        self.assertEqual(added, ['moss', 'wolf'])
        self.assertIn(['moss', 'deer'], r); self.assertIn(['deer', 'wolf'], r); self.assertIn(['sun', 'moss', 'r'], r)
        self.assertIn('moss>deer', ev); self.assertIn('deer>wolf', ev); self.assertEqual(ev['oak>deer'], ['g', 'x', 'y'])

    def test_a_sourced_link_between_two_species_the_place_has_is_added(self):
        place = dict(PLACE, raw=[['sun', 'oak', 'r']], ev={})
        g = gen(raw=[['oak', 'deer']], ev={'oak>deer': ['g', 'x', 'y']})
        n, r, ev, added = T.merge(place, g, ROWS)
        self.assertEqual((added, r, ev), ([], [['sun', 'oak', 'r'], ['oak', 'deer']], {'oak>deer': ['g', 'x', 'y']}))
        self.assertEqual(T.merge(place, gen(raw=[['oak', 'deer']], ev={}), ROWS)[1], place['raw'])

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
    def test_a_live_run_takes_up_to_the_cap_and_refuses_more(self):
        import io, contextlib
        for n, code in ((T.MAX_LIVE + 1, 1),):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf): rc = T.main(['--ids', '|'.join('p%d' % i for i in range(n))])
            self.assertEqual(rc, code); self.assertIn('give 1 to %d place ids' % T.MAX_LIVE, buf.getvalue())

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
        T.run(root, [no_outline, with_outline], dry=True, build=build, radii={no_outline: 40, with_outline: 40}, evidence=lambda *a, **k: ({}, []), cd_pairs={})
        self.assertEqual(seen[no_outline], (40, False)); self.assertEqual(seen[with_outline], (None, True))

class RefusedMove(unittest.TestCase):
    def test_a_refused_move_keeps_the_new_species_in_pilot(self):   # #2343
        class W:
            def update(self, pid, changes, dry=False, area=None): return {'status': 'refused' if changes.get('stage') == 'main' else 'updated'}
        r, ch, area = T.write_move(W(), 'x', {'stage': 'pilot'}, {'nodes': [1], 'stage': 'main'}, {'nodes': [1]}, {'a': 'b'})
        self.assertEqual((r['status'], ch, area), ('updated', {'nodes': [1]}, {'a': 'b'}))   # the new species keep their records (#2432)

class AreaRadius(unittest.TestCase):
    def test_radius_from_area(self):
        self.assertEqual(T.radius_from_area(314.16)[0], 10.0)
        self.assertEqual(T.radius_from_area(1)[0], 1.0)   # never under 1 km
        self.assertEqual(T.radius_from_area(None)[0], T.DEFAULT_KM)   # no area: the default
        self.assertEqual(T.radius_from_area(0)[0], T.DEFAULT_KM)
        km, why = T.radius_from_area(100000); self.assertIsNone(km); self.assertIn('over 50', why)

    def test_auto_reaches_the_build_only_for_a_place_with_no_outline_and_a_big_place_is_refused(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        names = sorted(f[:-5] for f in os.listdir(os.path.join(root, 'data/places')) if f.endswith('.json'))
        has = lambda i: os.path.exists(os.path.join(root, 'data/outlines', i + '.json'))
        without = [i for i in names if not has(i)]; withit = [i for i in names if has(i)]
        if not without or not withit: self.skipTest('no place of one kind in this checkout')
        no_outline, with_outline = without[0], withit[0]
        seen = {}
        def build(cand, pid, full, work, outline): seen[pid] = cand.get('radius'); return None, 'stub'
        res = T.run(root, [no_outline, with_outline], dry=True, build=build, radii={no_outline: 'auto', with_outline: 'auto'}, evidence=lambda *a, **k: ({}, []), cd_pairs={}, area_of=lambda p: 200.0)
        self.assertEqual(seen[no_outline], 8.0); self.assertIsNone(seen[with_outline])
        self.assertEqual([r['radius']['km'] for r in res if r['id'] == no_outline], [8.0])
        res = T.run(root, [no_outline], dry=True, build=build, radii={no_outline: 'auto'}, evidence=lambda *a, **k: ({}, []), cd_pairs={}, area_of=lambda p: 90000.0)
        self.assertEqual(res[0]['status'], 'refused'); self.assertIn('radius', res[0]['reason'])

class Promote(unittest.TestCase):
    class W:
        root = '.'
        def __init__(self, bad): self.bad = bad
        def admission(self, p): return self.bad if p.get('stage') == 'main' else []
    def setUp(self):   # what a place records about its sources has its own test below
        for p in (mock.patch('admission.unsourced', return_value=[]), mock.patch.object(T, 'base_nodes', return_value=([], []))):
            p.start(); self.addCleanup(p.stop)
    def test_a_place_with_something_unsourced_stays_in_pilot(self):   # owner 22 Dec (#2122)
        with mock.patch('admission.unsourced', return_value=['outline without its credit']):
            self.assertEqual(T.promote(self.W([]), {'stage': 'pilot'}, {'nodes': [1]}), {'nodes': [1]})
    def test_a_pilot_place_that_now_has_everything_moves_to_main_and_one_that_does_not_stays(self):
        ch = {'blurb': 'x'}
        self.assertEqual(T.promote(self.W([]), {'stage': 'pilot'}, ch), {'blurb': 'x', 'stage': 'main'})
        self.assertEqual(T.promote(self.W(['species 5<12']), {'stage': 'pilot'}, ch), ch)
        self.assertEqual(T.promote(self.W([]), {}, ch), ch)          # a main place stays as it is

    def test_a_pilot_place_moves_to_main_by_skipping_its_pilot_species(self):   # owner 12 Dec (#1443)
        class W2(self.W):
            tab = {'a': {}, 'b': {}, 'p': {'stage': 'pilot'}}
            def admission(self, p): return [] if p.get('stage') == 'main' and not any(n['sp'] == 'p' for n in p['nodes']) else (['pilot species rows'] if p.get('stage') == 'main' else [])
        pl = {'stage': 'pilot', 'nodes': [{'id': 'n1', 'sp': 'a'}, {'id': 'n2', 'sp': 'b'}, {'id': 'n3', 'sp': 'p'}], 'raw': [['n1', 'n2'], ['n3', 'n1'], ['n2', 'n3']], 'ev': {'n1>n2': ['g'], 'n3>n1': ['g'], 'n2>n3': ['g']}}
        out = T.promote(W2([]), pl, {})
        self.assertEqual(out['stage'], 'main'); self.assertEqual([n['id'] for n in out['nodes']], ['n1', 'n2']); self.assertEqual(out['raw'], [['n1', 'n2']]); self.assertEqual(out['ev'], {'n1>n2': ['g']})
        out2 = T.promote(W2([]), dict(pl, tip={'id': 'n3'}), {})   # the tip is a pilot species: it cannot be skipped
        self.assertNotIn('stage', out2)

class PromoteWithoutChange(unittest.TestCase):
    def test_a_ready_pilot_place_moves_to_main_even_when_regenerate_finds_nothing_new(self):   # owner 9 Dec
        import json as J, sys
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        sys.path.insert(0, os.path.join(root, 'lib')); sys.path.insert(0, os.path.join(root, 'build'))
        import places as PL
        w = PL.Places(root); pid = next((i for i, e in w.places.items() if e.get('stage') == 'pilot' and not w.admission(dict(e, stage='main')) and e.get('nodes')), None)
        if not pid: self.skipTest('no ready pilot place')
        with mock.patch('admission.unsourced', return_value=[]), mock.patch.object(T, 'own_links', return_value=([], {})):   # no GloBI in a test: a slow answer there hung the job
            out = T.run(root, [pid], dry=True, build=lambda *a, **k: ({'nodes': [], 'raw': [], 'ev': {}}, None), evidence=lambda *a, **k: ({}, []), cd_pairs={})
        self.assertEqual((out[0]['status'], out[0].get('promoted')), ('updated', True), out[0])

class DatedWhenRead(unittest.TestCase):   # #1544: a full regenerate dates GBIF and GloBI only after a clean read
    def _run(self, failed):
        import json as J, sys
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        sys.path.insert(0, os.path.join(root, 'lib')); sys.path.insert(0, os.path.join(root, 'build'))
        import places as PL
        w = PL.Places(root)
        pid = next((i for i, e in sorted(w.places.items()) if e.get('stage') == 'main' and any(str(x.get('title')).startswith(('GBIF', 'GloBI')) and x.get('at') == 'unknown' for x in e.get('sources') or [])), None)
        if not pid: self.skipTest('no place with an undated GBIF or GloBI entry')
        def build(cand, p, full, work, outline):
            os.makedirs(os.path.join(work, 'drafts'), exist_ok=True); J.dump(dict(id=p, **({'failed': 1} if failed else {})), open(os.path.join(work, 'drafts', p + '.json'), 'w'))
            return {'nodes': [], 'raw': [], 'ev': {}}, None
        with mock.patch.object(T, 'own_links', return_value=([], {})):
            return T.run(root, [pid], dry=True, build=build, evidence=lambda *a, **k: ({}, []), cd_pairs={})[0]

    def test_a_clean_read_dates_the_sources_even_when_nothing_else_is_new(self):
        r = self._run(False); self.assertEqual((r['status'], r.get('dated')), ('updated', True), r)

    def test_a_read_with_a_failed_request_dates_nothing(self):
        r = self._run(True); self.assertEqual(r['status'], 'unchanged', r)

class NewSpeciesNeedARecord(unittest.TestCase):   # #2432: the bare word `search` fails the data check, so no species is written with it
    def _run(self, got):
        written = []
        class W:
            places = {'p': {'id': 'p', 'name': 'P', 'lat': 0, 'lon': 0, 'nodes': [{'id': 'oak', 'sp': 'o'}], 'raw': [], 'ev': {}}}
            def update(self, pid, changes, dry=False, area=None): written.append((changes, area)); return {'status': 'updated'}
        merged = (W.places['p']['nodes'] + [{'id': 'fox', 'sp': 'f'}, {'id': 'owl', 'sp': 'w'}], [['oak', 'fox'], ['oak', 'owl']], {}, ['fox', 'owl'])
        with mock.patch.object(T, 'where', return_value=({}, True)), mock.patch('places.Places', return_value=W()), mock.patch.object(T, 'restore_held', return_value=[]), mock.patch.object(T, 'merge', return_value=merged), mock.patch.object(T, 'missing', return_value=[]), \
             mock.patch.object(T, 'usable', return_value=[]), mock.patch.object(T, 'cd_links', return_value=([], {})), mock.patch.object(T, 'own_links', return_value=([], {})), mock.patch('species.table', return_value={}), mock.patch('species.name_key', return_value=''), \
             mock.patch('place_inputs.species_of', side_effect=lambda pl, tab: [n['sp'] for n in pl['nodes']]), mock.patch.object(T, '_sp_rows', return_value={}), mock.patch.object(T, 'promote', side_effect=lambda w, p, ch: ch):
            out = T.run('/nonexistent', ['p'], build=lambda *a, **k: ({'nodes': []}, None), evidence=lambda *a, **k: ({x: got[x] for x in got if x in [n['sp'] for n in a[0]['nodes']]} if k.get('have') == {'o'} else {}, []), cd_pairs={}, eats=lambda n: [])
        return out[0], written

    def test_only_the_species_with_a_record_is_written(self):
        r, written = self._run({'f': 'gbif:1:outline:5'})
        self.assertEqual((r['added'], r['no_record']), (['fox'], ['owl']))
        self.assertEqual(([n['id'] for n in written[-1][0]['nodes']], written[-1][1]), (['oak', 'fox'], {'f': 'gbif:1:outline:5'}))

    def test_none_with_a_record_writes_nothing(self):
        r, written = self._run({})
        self.assertEqual((r['status'], r['no_record'], written), ('unchanged', ['fox', 'owl'], []))

class Evidence(unittest.TestCase):
    def test_gbif_evidence_records_an_occurrence_and_lists_species_without_one(self):   # #1456
        import json as J, re
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        names = sorted(f[:-5] for f in os.listdir(os.path.join(root, 'data/places')) if f.endswith('.json'))
        pid = next((i for i in names if os.path.exists(os.path.join(root, 'data/outlines', i + '.json'))), None)
        if not pid: self.skipTest('no place with an outline')
        place = J.load(open(os.path.join(root, 'data/places', pid + '.json'))); rings = J.load(open(os.path.join(root, 'data/outlines', pid + '.json')))['r']
        shape = mock.patch.object(T, 'search_shape', return_value=('POLYGON((0 0,1 0,1 1,0 0))', 'outline')); shape.start(); self.addCleanup(shape.stop)   # not the geometry of whichever real outline sorts first
        seen = []
        def getj(url):
            k = int(re.search(r'taxonKey=(\d+)', url).group(1)); seen.append(k)
            return {'results': []} if len(seen) == 1 else {'results': [{'key': 1000 + len(seen)}]}
        got, none = T.gbif_evidence(place, rings, root, getj=getj, have={})
        self.assertEqual(len(none), 1); self.assertTrue(got)
        self.assertTrue(all(re.fullmatch(r'gbif:\d+:outline:\d+', v) for v in got.values()))
        have = dict(got); g2, n2 = T.gbif_evidence(place, rings, root, getj=getj, have=have); self.assertEqual(len(g2) + len(have), len(got) + 1)   # species with evidence are not asked again; the one with no record is

    def test_a_place_without_an_outline_uses_a_circle(self):
        w, how = T.search_shape({'lat': 10.0, 'lon': 20.0}, None, 6.0); self.assertEqual(how, 'circle6'); self.assertTrue(w.startswith('POLYGON((')); self.assertEqual(w.split(',')[0].split('((')[1].count(' '), 1)

class Rule1(unittest.TestCase):
    def test_check_lists_species_with_no_sighting_in_the_area(self):
        import tempfile
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        names = sorted(f[:-5] for f in os.listdir(os.path.join(root, 'data/places')) if f.endswith('.json'))
        pid = next((i for i in names if os.path.exists(os.path.join(root, 'data/outlines', i + '.json'))), None)
        if not pid: self.skipTest('no place with an outline')
        out = T.run(root, [pid], dry=True, radii={pid: 'check'}, check=lambda p, r, rt: {'checked': 3, 'outside': ['Canis lupus'], 'why': None})
        self.assertEqual((out[0]['status'], out[0]['outside'], out[0]['checked']), ('checked', ['Canis lupus'], 3))

    def test_far_lists_only_species_missing_within_25_km(self):
        import json as J
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        names = sorted(f[:-5] for f in os.listdir(os.path.join(root, 'data/places')) if f.endswith('.json'))
        pid = next((i for i in names if os.path.exists(os.path.join(root, 'data/outlines', i + '.json'))), None)
        if not pid: self.skipTest('no place with an outline')
        place = J.load(open(os.path.join(root, 'data/places', pid + '.json')))
        rings = J.load(open(os.path.join(root, 'data/outlines', pid + '.json')))['r']
        calls = []
        def getj(u):   # narrow facet: nothing recorded; wide facet: nothing either; per-species: nothing
            calls.append(u); return {'facets': [{'counts': []}], 'count': 0}
        r = T.rule1_check(place, rings, root, getj=getj)
        self.assertEqual(r['outside'], r['far'])
        def getj2(u):   # the wide facet (second facet call) holds every species
            calls.append(u)
            if 'facet=speciesKey' in u:
                n = sum('facet=speciesKey' in c for c in calls)
                if n >= 2:
                    import species; tax = species.taxonomy(root)   # each row's own match (#1802)
                    return {'facets': [{'counts': [{'name': str(t['key']), 'count': 1} for t in tax.values() if t.get('key')]}]}
            return {'facets': [{'counts': []}], 'count': 0}
        calls.clear(); r = T.rule1_check(place, rings, root, getj=getj2)
        self.assertEqual(r['far'], [])

    def test_wiki_evidence_keeps_the_sentences_that_name_the_place(self):
        pages = {'Panthera leo': 'The lion lives in Africa. It is found in Mole National Park in Ghana. It hunts at dusk.', 'Mole National Park': 'Mole is in Ghana. Panthera leo is recorded there.'}
        def getj(u):
            import urllib.parse
            t = urllib.parse.unquote(u.split('titles=')[1])
            return {'query': {'pages': {'1': {'extract': pages.get(t, '')}}}}
        place = {'name': 'Mole National Park', 'place': 'Ghana', 'imgwiki': 'Mole National Park'}
        r = T.wiki_evidence(place, ['Panthera leo', 'Nothing here'], getj=getj)
        self.assertEqual(r['Panthera leo']['range'], ['It is found in Mole National Park in Ghana.'])
        self.assertEqual(r['Panthera leo']['place_page'], ['Panthera leo is recorded there.'])
        self.assertEqual(r['Nothing here'], {'page': False, 'range': [], 'place_page': []})

    def test_facet_reading(self):
        keys, trunc, ok = T.species_keys_in_area('POLYGON((0 0,1 0,1 1,0 0))', getj=lambda u: {'facets': [{'counts': [{'name': '5', 'count': 2}, {'name': '9', 'count': 1}]}]}, limit=2000)
        self.assertEqual((keys, trunc, ok), ({5, 9}, False, True))
        self.assertEqual(T.species_keys_in_area('x', getj=lambda u: None)[2], False)


class MovePoint(unittest.TestCase):   # #2390: id:move=lat,lon,source draws the web again at the new point, in one write
    def test_the_new_web_replaces_the_old_and_only_recorded_species_stay(self):
        import places_test as PT
        b = PT.Base('setUp'); b.setUp()
        gen = {'nodes': [{'id': 'm%d' % i, 'latin': 'Specius n%d' % (i % 5), 'name': 'x', 'xh': 0.5} for i in range(5)], 'raw': [['m0', 'm1'], ['m1', 'm2'], ['m3', 'm4']],
               'ev': {'m0>m1': ['gs'], 'm1>m2': ['gs'], 'm3>m4': ['gs']}, 'tip': {'id': 'm0', 'title': 't', 'text': 'x'}}
        seen = {}
        class W:
            def update(self, pid, ch, dry=False, area=None): seen.update(ch=ch, area=area); return {'status': 'updated'}
        import species
        found = lambda pl, rings, root, km=6.0, have=None: ({'ss%02d-x' % i: 'gbif:1:circle6:%d' % i for i in range(3)}, [])
        r = T.move(W(), b.d, b.pl.places['p1'], (45.0, -90.0, 'https://example.org/a'), 'X', {}, species.table(b.d), False, lambda *a: (gen, None), found)
        self.assertEqual((r['status'], r['species']), ('updated', 3), r)
        self.assertEqual(sorted(n['id'] for n in seen['ch']['nodes']), ['m0', 'm1', 'm2'])
        self.assertEqual((seen['ch']['lat'], seen['ch']['stage'], sorted(seen['area'])), (45.0, 'pilot', ['ss00-x', 'ss01-x', 'ss02-x']))


class SightingLicence(unittest.TestCase):
    def test_a_sighting_query_takes_only_cc0_and_cc_by(self):
        seen = []
        T.gbif_record(1, 'POINT(0 0)', lambda u: seen.append(u) or {'count': 0, 'results': []})
        self.assertIn('&license=CC0_1_0&license=CC_BY_4_0&', seen[0])


if __name__ == '__main__':
    unittest.main()
