#!/usr/bin/env python3
"""lib/journeys.py (#1080): the network of a journey in either shape, and the rules that refuse one."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "lib"))
import journeys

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


if __name__ == '__main__':
    unittest.main()
