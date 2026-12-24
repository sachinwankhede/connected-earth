#!/usr/bin/env python3
"""lib/journeys.py (#1080): the network of a journey in either shape, and the rules that refuse one."""
import copy
import datetime
import json
import os
import shutil
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import journey_fixture as JF
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "lib"))
import journeys
from creation_ledger import Ledger

NODES = {
    'p1': {'osprey': {'sp': 'S1'}, 'soil': {'cat': 'resource'}},
    'p2': {'osprey': {'sp': 'S1'}, 'soil': {'cat': 'resource'}, 'fish': {'sp': 'S9'}},
    'p3': {'osprey': {'sp': 'S1'}},
}


def node_of(eco, node): return NODES.get(eco, {}).get(node)


def species():
    return {'id': 'osprey', 'type': 'species', 'species': 'S1',
            'stops': [{'eco': 'p1', 'node': 'osprey'}, {'eco': 'p2', 'node': 'osprey'}, {'eco': 'p3', 'node': 'osprey'}],
            'legs': [{'a': 0, 'b': 2, 'dir': 'both', 'when': 'Spring.'}, {'a': 1, 'b': 2, 'dir': 'both'}]}


class NetworkTests(unittest.TestCase):
    def test_ends_is_two_stops_and_one_both_leg(self):
        j = {'ends': [{'eco': 'p1', 'node': 'osprey'}, {'eco': 'p2', 'node': 'osprey'}]}
        self.assertEqual(journeys.network(j), (j['ends'], [{'a': 0, 'b': 1, 'dir': 'both'}]))

    def test_from_to_is_two_stops_and_one_ab_leg(self):
        j = {'from': {'eco': 'p1', 'node': 'soil'}, 'to': {'eco': 'p2', 'node': 'soil'}}
        self.assertEqual(journeys.network(j), ([j['from'], j['to']], [{'a': 0, 'b': 1, 'dir': 'ab'}]))

    def test_stops_and_legs_pass_through_and_the_journey_is_not_changed(self):
        j = species(); before = copy.deepcopy(j)
        self.assertEqual(journeys.network(j), (j['stops'], j['legs'])); self.assertEqual(j, before)

    def test_a_file_with_none_of_the_shapes_has_no_network(self):
        self.assertEqual(journeys.network({'id': 'x'}), ([], []))


class CheckTests(unittest.TestCase):
    def errs(self, j, **kw): return journeys.check(j, node_of, **kw)

    def test_a_three_stop_species_journey_with_two_legs_is_accepted(self):
        self.assertEqual(self.errs(species(), file_id='osprey'), [])

    def test_a_flow_with_resource_nodes_and_one_way_legs_is_accepted(self):
        j = {'id': 'dust', 'type': 'flow', 'stops': [{'eco': 'p1', 'node': 'soil'}, {'eco': 'p2', 'node': 'soil'}], 'legs': [{'a': 0, 'b': 1, 'dir': 'ab'}]}
        self.assertEqual(self.errs(j), [])

    def test_the_id_must_be_the_file_name_and_plain(self):
        self.assertTrue(any('file name' in e for e in self.errs(species(), file_id='chesosprey')))
        j = species(); j['id'] = 'Osprey 2'
        self.assertTrue(any('lowercase' in e for e in self.errs(j)))

    def test_type_is_species_or_flow(self):
        j = species(); j['type'] = 'route'
        self.assertTrue(any('type must be' in e for e in self.errs(j)))

    def test_at_least_two_stops_and_a_place_once(self):
        j = species(); j['stops'] = j['stops'][:1]; j['legs'] = []
        self.assertTrue(any('at least two stops' in e for e in self.errs(j)))
        j = species(); j['stops'][1]['eco'] = 'p1'
        self.assertTrue(any('a stop twice' in e for e in self.errs(j)))

    def test_every_node_must_exist(self):
        j = species(); j['stops'][2]['node'] = 'nothing'
        self.assertTrue(any('not in place p3' in e for e in self.errs(j)))
        j = species(); j['stops'][2]['eco'] = 'nowhere'
        self.assertTrue(any('not in place nowhere' in e for e in self.errs(j)))

    def test_a_species_journey_needs_its_species_on_every_node(self):
        j = species(); j['stops'][1]['node'] = 'fish'
        self.assertTrue(any("species 'S9'" in e for e in self.errs(j)))
        j = species(); del j['species']
        self.assertTrue(any('has a species id' in e for e in self.errs(j)))

    def test_a_flow_has_no_species_and_its_stops_are_resource_nodes(self):
        j = {'id': 'dust', 'type': 'flow', 'species': 'S1', 'stops': [{'eco': 'p1', 'node': 'osprey'}, {'eco': 'p2', 'node': 'soil'}], 'legs': [{'a': 0, 'b': 1, 'dir': 'ab'}]}
        e = self.errs(j)
        self.assertTrue(any('no species id' in x for x in e)); self.assertTrue(any('resource node' in x for x in e))

    def test_a_flow_goes_one_way(self):
        j = {'id': 'dust', 'type': 'flow', 'stops': [{'eco': 'p1', 'node': 'soil'}, {'eco': 'p2', 'node': 'soil'}], 'legs': [{'a': 0, 'b': 1, 'dir': 'both'}]}
        self.assertTrue(any('one way' in e for e in self.errs(j)))

    def test_legs_are_positions_not_to_itself_and_not_repeated(self):
        for legs, word in (([{'a': 0, 'b': 5, 'dir': 'both'}], 'positions'), ([{'a': 1, 'b': 1, 'dir': 'both'}], 'itself'),
                           ([{'a': 0, 'b': 2, 'dir': 'both'}, {'a': 2, 'b': 0, 'dir': 'both'}, {'a': 1, 'b': 2, 'dir': 'both'}], 'repeats'),
                           ([{'a': 0, 'b': 2, 'dir': 'up'}, {'a': 1, 'b': 2, 'dir': 'both'}], 'dir must be'),
                           ([{'a': 0, 'b': 2, 'dir': 'both', 'when': ' '}, {'a': 1, 'b': 2, 'dir': 'both'}], 'when is a sentence')):
            j = species(); j['legs'] = legs
            self.assertTrue(any(word in e for e in self.errs(j)), word)

    def test_two_one_way_legs_in_opposite_directions_are_two_legs(self):
        j = {'id': 'dust', 'type': 'flow', 'stops': [{'eco': 'p1', 'node': 'soil'}, {'eco': 'p2', 'node': 'soil'}], 'legs': [{'a': 0, 'b': 1, 'dir': 'ab'}, {'a': 1, 'b': 0, 'dir': 'ab'}]}
        self.assertEqual(self.errs(j), [])

    def test_every_stop_is_in_a_leg_and_the_legs_form_one_network(self):
        j = species(); j['legs'] = [{'a': 0, 'b': 2, 'dir': 'both'}]
        self.assertTrue(any('one network' in e for e in self.errs(j)))
        j = species(); j['stops'].append({'eco': 'p4', 'node': 'x'}); NODES['p4'] = {'x': {'sp': 'S1'}}
        try: j['legs'] = [{'a': 0, 'b': 1, 'dir': 'both'}, {'a': 2, 'b': 3, 'dir': 'both'}]; self.assertTrue(any('one network' in e for e in self.errs(j)))
        finally: del NODES['p4']

    def test_todays_files_pass_in_their_old_shape(self):
        pair = {'id': 'altiplano', 'type': 'species', 'species': 'S1', 'ends': [{'eco': 'p1', 'node': 'osprey'}, {'eco': 'p2', 'node': 'osprey'}]}
        self.assertEqual(self.errs(pair, file_id='altiplano'), [])
        flow = {'id': 'dust', 'type': 'flow', 'from': {'eco': 'p1', 'node': 'soil'}, 'to': {'eco': 'p2', 'node': 'soil'}}
        self.assertEqual(self.errs(flow), [])


SRC = [{'t': 'Wikipedia: Osprey', 'u': 'https://en.wikipedia.org/wiki/Osprey'}]


class WriterTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, 'data', 'places')); os.makedirs(os.path.join(self.root, 'data', 'journeys'))
        for eco, nodes in NODES.items():
            nl = [dict(v, id=k) for k, v in nodes.items()]
            json.dump({'id': eco, 'nodes': nl}, open(os.path.join(self.root, 'data', 'places', eco + '.json'), 'w'))
        self.w = journeys.Journeys(self.root)
        self.day = datetime.date(2026, 12, 2)

    def tearDown(self): shutil.rmtree(self.root)

    def draft(self, **kw):
        d = species(); d['sources'] = SRC; d.update(kw); return d

    def test_add_writes_one_file_with_the_next_pos_and_a_second_add_exists(self):
        r = self.w.add(self.draft()); self.assertEqual((r['status'], r['id']), ('added', 'osprey'))
        self.assertEqual(json.load(open(self.w.path('osprey')))['pos'], 1)
        self.assertEqual(self.w.add(self.draft())['status'], 'exists')
        self.assertEqual(journeys.Journeys(self.root).items['osprey']['pos'], 1)

    def test_a_typed_pos_is_ignored_and_ends_are_stored_as_stops(self):
        d = self.draft(pos=99); self.w.add(d)
        self.assertEqual(self.w.items['osprey']['pos'], 1)
        pair = {'id': 'pair', 'type': 'species', 'species': 'S1', 'sources': SRC, 'ends': [{'eco': 'p1', 'node': 'osprey'}, {'eco': 'p3', 'node': 'osprey'}]}
        self.assertEqual(self.w.add(pair)['status'], 'added')
        j = self.w.items['pair']; self.assertEqual((j['pos'], 'ends' in j, len(j['stops']), j['legs'][0]['dir']), (2, False, 2, 'both'))

    def test_an_existing_id_with_capitals_can_be_updated_but_not_added(self):
        d = self.draft(id='Osprey')
        self.assertEqual(self.w.add(d)['status'], 'refused')
        j = journeys._shape(species()); j['id'] = 'Osprey'; j['sources'] = SRC; j['pos'] = 0
        self.w._write('Osprey', j)
        self.assertEqual(self.w.update('Osprey', {'matters': 'x'})['status'], 'updated')

    def test_dry_writes_nothing(self):
        self.assertEqual(self.w.add(self.draft(), dry=True)['status'], 'added')
        self.assertFalse(os.path.exists(self.w.path('osprey')))

    def test_a_refusal_names_the_reason_and_goes_to_the_ledger(self):
        led = Ledger('journey', self.root)
        r = self.w.add(self.draft(sources=[]), ledger=led, now=self.day)
        self.assertEqual((r['status'], r['reason']), ('refused', 'a journey has at least one source'))
        self.assertFalse(os.path.exists(self.w.path('osprey')))
        self.assertEqual(Ledger('journey', self.root).get('osprey')['reason'], r['reason'])
        self.w.add(self.draft(), ledger=led, now=self.day)
        self.assertIsNone(Ledger('journey', self.root).get('osprey'))

    def test_a_dry_refusal_is_not_written_to_the_ledger(self):
        led = Ledger('journey', self.root); self.w.add(self.draft(sources=[]), ledger=led, dry=True)
        self.assertFalse(os.path.exists(led.path))

    def test_a_duplicate_is_refused_and_an_overlap_is_reported(self):
        self.w.add(self.draft())
        r = self.w.add(self.draft(id='again')); self.assertIn('duplicate of osprey', r['errors'])
        two = self.draft(id='second'); two['stops'] = two['stops'][:2]; two['legs'] = [{'a': 0, 'b': 1, 'dir': 'both'}]
        r = self.w.add(two); self.assertEqual(r['status'], 'added'); self.assertIn('overlaps osprey', r['steps']['overlap']['detail'])

    def test_a_local_place_is_refused(self):
        pl = os.path.join(self.root, 'data', 'places', 'p3.json'); d = json.load(open(pl)); d['level'] = 'local'; json.dump(d, open(pl, 'w'))
        self.assertTrue(any('local' in e for e in self.w.add(self.draft())['errors']))

    def test_update_checks_the_journey_as_it_would_be(self):
        self.w.add(self.draft())
        self.assertEqual(self.w.update('osprey', {'text': 'New.'})['status'], 'updated')
        self.assertEqual(self.w.items['osprey']['text'], 'New.')
        self.assertEqual(self.w.update('osprey', {'text': 'New.'})['status'], 'unchanged')
        self.assertEqual(self.w.update('osprey', {'id': 'x'})['reason'], 'field')
        self.assertEqual(self.w.update('osprey', {'pos': 5})['reason'], 'field')
        self.assertEqual(self.w.update('osprey', {'stops': []})['status'], 'refused')
        r = self.w.update('osprey', {'species': 'S9'}); self.assertEqual(r['status'], 'refused')
        self.assertEqual(self.w.items['osprey']['species'], 'S1')
        self.assertEqual(self.w.update('nope', {'text': 'x'})['reason'], 'no such journey')

    def test_update_does_not_count_the_journey_as_its_own_duplicate_and_dry_writes_nothing(self):
        self.w.add(self.draft())
        self.assertEqual(self.w.update('osprey', {'text': 'Z.'}, dry=True)['status'], 'updated')
        self.assertNotIn('text', self.w.items['osprey'])

    def test_a_pair_is_rewritten_as_stops_when_updated(self):
        pair = {'id': 'pair', 'type': 'species', 'species': 'S1', 'sources': SRC, 'ends': [{'eco': 'p1', 'node': 'osprey'}, {'eco': 'p3', 'node': 'osprey'}]}
        json.dump(pair, open(self.w.path('pair'), 'w')); w = journeys.Journeys(self.root)
        self.assertEqual(w.update('pair', {'text': 'Hi.'})['status'], 'updated')
        j = json.load(open(w.path('pair'))); self.assertEqual((len(j['stops']), len(j['legs']), 'ends' in j), (2, 1, False))

    def test_delete_needs_a_reason_and_removes_the_file_and_its_ledger_row(self):
        led = Ledger('journey', self.root); self.w.add(self.draft(sources=[]), ledger=led, now=self.day); self.w.add(self.draft())
        self.assertEqual(self.w.delete('osprey')['reason'], 'reason')
        self.assertEqual(self.w.delete('osprey', 'wrong', dry=True)['status'], 'removed'); self.assertTrue(os.path.exists(self.w.path('osprey')))
        led.rows['osprey'] = {'reason': 'x'}
        self.assertEqual(self.w.delete('osprey', 'wrong', ledger=led)['status'], 'removed')
        self.assertFalse(os.path.exists(self.w.path('osprey'))); self.assertIsNone(Ledger('journey', self.root).get('osprey'))

    def test_delete_is_kept_while_a_list_names_it(self):
        self.w.add(self.draft()); json.dump({'order': ['osprey']}, open(os.path.join(self.root, 'data', 'journeys', 'links.json'), 'w'))
        r = self.w.delete('osprey', 'wrong'); self.assertEqual(r['status'], 'kept'); self.assertTrue(os.path.exists(self.w.path('osprey')))
        self.assertEqual(self.w.delete('nope', 'x')['reason'], 'no such journey')


class ResourceRowTests(unittest.TestCase):
    def test_a_node_takes_its_category_from_the_species_row(self):
        r = tempfile.mkdtemp()
        for d in ('data/places', 'data/journeys', 'data/species/rows/so'): os.makedirs(os.path.join(r, d))
        json.dump({'nodes': [{'id': 'soil', 'sp': 'soil-and-nutrients'}]}, open(os.path.join(r, 'data/places/p.json'), 'w'))
        json.dump({'cat': 'abiotic'}, open(os.path.join(r, 'data/species/rows/so/soil-and-nutrients.json'), 'w'))
        self.assertEqual(journeys.Journeys(r).node_of('p', 'soil')['cat'], 'abiotic')


class PilotJourneyTests(unittest.TestCase):
    """#1443: a journey may be `stage: pilot`: no stored picture needed, not drawn on main; a main journey stops in no pilot place."""
    def setUp(self):
        self.r = tempfile.mkdtemp()
        for d in ('data/places', 'data/journeys', 'photos'): os.makedirs(os.path.join(self.r, d))
        for pid, stage in (('p1', None), ('p2', None), ('pp', 'pilot')):
            p = {'id': pid, 'level': 'region', 'nodes': [{'id': 'osprey', 'sp': 'S1'}]}
            if stage: p['stage'] = stage
            json.dump(p, open(os.path.join(self.r, 'data/places', pid + '.json'), 'w'))
        self.src = [{'t': 'x', 'u': 'https://example.org/a'}]

    def tearDown(self): shutil.rmtree(self.r)

    def draft(self, jid, a, b, **kw):
        return {'id': jid, 'type': 'species', 'species': 'S1', 'title': 't', 'text': 'x', 'sources': self.src,
                'stops': [{'eco': a, 'node': 'osprey'}, {'eco': b, 'node': 'osprey'}], 'legs': [{'a': 0, 'b': 1, 'dir': 'both'}], **kw}

    def test_a_main_journey_may_not_stop_in_a_pilot_place(self):
        r = journeys.Journeys(self.r).add(self.draft('aa', 'p1', 'pp'), dry=True)
        self.assertEqual(r['status'], 'refused'); self.assertTrue(any('is pilot' in e for e in r['errors']))

    def test_a_pilot_journey_may_stop_in_a_pilot_place_and_needs_no_picture(self):
        w = journeys.Journeys(self.r); self.assertEqual(w.add(self.draft('aa', 'p1', 'pp', stage='pilot'))['status'], 'added')
        self.assertEqual(json.load(open(w.path('aa')))['stage'], 'pilot')

    def test_a_bad_stage_is_refused(self):
        self.assertEqual(journeys.Journeys(self.r).add(self.draft('aa', 'p1', 'p2', stage='draft'), dry=True)['status'], 'refused')

    def test_leaving_pilot_needs_a_stored_picture_and_main_places(self):
        w = journeys.Journeys(self.r); w.add(self.draft('aa', 'p1', 'p2', stage='pilot'))
        r = w.update('aa', {'stage': None}); self.assertEqual(r['status'], 'refused'); self.assertTrue(any('cover picture' in e for e in r['errors']))
        JF.put_journeys(self.r, {'aa': {'f': 'aa.webp'}})
        self.assertEqual(w.update('aa', {'stage': None})['status'], 'updated'); self.assertNotIn('stage', json.load(open(w.path('aa'))))

    def test_the_main_reader_leaves_a_pilot_journey_out(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "build"))
        import journeydata
        json.dump({'couple': None}, open(os.path.join(self.r, 'data/journeys/config.json'), 'w'))
        w = journeys.Journeys(self.r); w.add(self.draft('aa', 'p1', 'p2')); w.add(self.draft('bb', 'p1', 'pp', stage='pilot'))
        self.assertEqual([c['id'] for c in journeydata.journeys(self.r)], ['aa'])
        self.assertEqual(sorted(c['id'] for c in journeydata.journeys(self.r, pilot=True)), ['aa', 'bb'])


if __name__ == '__main__':
    unittest.main()
