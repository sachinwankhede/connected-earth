#!/usr/bin/env python3
"""lib/places.py (#1214, docs/ADD-PLACE.md): the place writer. identify, add, update and delete each refuse what the rules forbid and write nothing when they refuse.
A deliberately bad candidate for each rule is refused here, so a rule cannot be dropped without a test failing."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib', 'tests/jobs'): sys.path.insert(0, os.path.join(ROOT, d))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import species_fixture as SF
import places as P, admission, creation_ledger as cl, contracts
import rows_test as RT


def nodes(n=14, sp=None):
    sp = sp or ['ss%02d-x' % i for i in range(10)]
    return [{'id': 'n%d' % i, 'sp': sp[i % len(sp)]} for i in range(n)]


LINKS = [['n%d' % i, 'n%d' % (i + 1)] for i in range(13)] + [['n0', 'n13'], ['n1', 'n13'], ['n2', 'n13']]   # 16 feeding links


def place(pid='newpark', **kw):
    """a place that meets DATA-RULES P7: 14 nodes (ss00 to ss04 are plants, so 9 nodes are producers), 16 links, each with a record that is not family-level"""
    p = {'id': pid, 'name': 'New Park', 'short': 'New Park', 'lat': 40.0, 'lon': -100.0, 'kind': 'Forest', 'imgwiki': 'New Park', 'nodes': nodes(), 'raw': [list(r) for r in LINKS],
         'ev': {'%s>%s' % (a, b): ['gs'] for a, b in LINKS}}
    p.update(kw); return p


def gather_ok(pl=None, committed=None):
    """a gather that finds every required step"""
    def g(cand, pid):
        steps = {s: {'result': 'found', 'detail': 'ok'} for s in tuple(contracts.PLACE_REQUIRED) + ('picture',)}   # a picture is not required (pilot) but a main place needs one (#1524)
        return steps, (pl if pl is not None else place(pid)), (lambda: (committed.append(pid) if committed is not None else None))
    return g




class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); RT.build(self.d)
        for i in range(5): RT.w(self.d, 'data/species/rows/ss/ss%02d-x.json' % i, RT.row('ss%02d-x' % i, 'Species %d' % i, 'Species page %d' % i, latin='Specius n%d' % i, tl=1), indent=1)   # five plants
        RT.w(self.d, 'data/places/p1.json', {'id': 'p1', 'name': 'Park One', 'short': 'Park One', 'lat': 41.0, 'lon': -90.0, 'kind': 'Forest', 'imgwiki': 'Park One Image',
                                            'nodes': [{'id': 'n%d' % i, 'sp': 'ss%02d-x' % i} for i in range(10)], 'raw': [['n%d' % i, 'n0'] for i in range(1, 10)]}, indent=1)
        self.pl = P.Places(self.d); self.ledger = cl.Ledger('place', self.d)

    def exists(self, rel): return os.path.exists(os.path.join(self.d, rel))


class Identify(Base):
    def test_the_same_article_is_the_same_place(self):
        r = self.pl.identify({'name': 'Anything', 'lat': 0, 'lon': 0, 'wiki': 'Park One Image'}); self.assertEqual((r['status'], r['id'], r['by']), ('exists', 'p1', 'article'))

    def test_same_distinctive_name_within_8_km_is_a_duplicate(self):
        r = self.pl.identify({'name': 'Park One Reservoir', 'lat': 41.02, 'lon': -90.02, 'wiki': 'Other'}); self.assertEqual((r['status'], r['ids']), ('conflict', ['p1']))

    def test_same_name_far_apart_is_a_different_place(self):
        self.assertEqual(self.pl.identify({'name': 'Park One', 'lat': 35.0, 'lon': -80.0, 'wiki': 'Park One Elsewhere'})['status'], 'new')

    def test_a_point_within_5_km_that_shares_a_word_is_a_duplicate(self):
        r = self.pl.identify({'name': 'Park Two', 'lat': 41.01, 'lon': -90.0, 'wiki': 'Park Two'}); self.assertEqual(r['status'], 'new')   # "park" is filler: no distinctive word shared
        r = self.pl.identify({'name': 'Park One Trail', 'lat': 41.01, 'lon': -90.0, 'wiki': 'Park One Trail'}); self.assertEqual(r['status'], 'conflict')

    def test_override_skips_the_distance_rules_but_not_the_article(self):
        c = {'name': 'Park One Trail', 'lat': 41.01, 'lon': -90.0, 'wiki': 'Park One Trail'}
        self.assertEqual(self.pl.identify(c, override=True)['status'], 'new')
        self.assertEqual(self.pl.identify(dict(c, wiki='Park One Image'), override=True)['status'], 'exists')

    def test_an_id_clash_with_a_different_place_gets_a_number(self):
        self.assertEqual(self.pl.new_id({'prefix': 'x', 'name': 'Fresh State Park'}), 'xfresh')
        self.assertEqual(self.pl.new_id({'prefix': '', 'name': 'Park One'}), 'parkone')
        RT.w(self.d, 'data/places/xfresh.json', place('xfresh')); self.pl = P.Places(self.d)
        self.assertEqual(self.pl.new_id({'prefix': 'x', 'name': 'Fresh State Park'}), 'xfresh2')


class CheckPlace(Base):
    def test_d6_an_eaten_link_to_an_obligate_scavenger_is_refused(self):   # owner 1 Dec: a vulture only scavenges
        RT.put_tax(self.d, {'ss01-x': {'family': 'Cathartidae', 'gname': 'Cathartes aura'}}); self.pl = P.Places(self.d)
        eaten = place(raw=[['n0', 'n1']]); scav = place(raw=[['n0', 'n1', 's']])
        self.assertTrue(any('D6' in e for e in self.pl.check_place(eaten))); self.assertEqual(self.pl.check_place(scav), [])
        RT.put_tax(self.d, {'ss01-x': {'family': 'Canidae', 'gname': 'Canis latrans'}}); self.pl = P.Places(self.d)
        self.assertEqual(self.pl.check_place(eaten), [], 'a facultative scavenger may be eaten-kind')

    def test_a_good_place_has_no_problems(self): self.assertEqual(self.pl.check_place(place()), [])

    def test_a_tip_must_name_a_node_of_the_place(self):
        ok = place(); ok['tip'] = {'id': ok['nodes'][0]['id'], 'title': 't', 'text': 'x'}
        self.assertEqual(self.pl.check_place(ok), [])
        bad = place(); bad['tip'] = {'id': 'not-a-node', 'title': 't', 'text': 'x'}
        self.assertTrue(any('tip.id not a node' in e for e in self.pl.check_place(bad)))

    def test_each_rule_has_a_bad_place(self):
        bad = {'id with capitals': place('NewPark'), 'no name': place(name=''), 'bad point': place(lat=200), 'no article': place(imgwiki=''),
               'too small': place(nodes=nodes(9)), 'no sp': place(nodes=[{'id': 'n%d' % i} for i in range(10)]),
               'not a row': place(nodes=nodes(10, ['nope'])), 'own name': place(nodes=[dict(n, name='x') for n in nodes()]),
               'dangling link': place(raw=[['n1', 'ghost']]), 'same node id': place(nodes=[dict(n, id='n0') for n in nodes()])}
        for label, p in bad.items(): self.assertTrue(self.pl.check_place(p), label)

    def test_1378_the_species_count_must_be_in_the_validators_range(self):   # build/validate.py: 10 to 34 nodes that are not resources; the writer refuses what the gate would
        errs = self.pl.check_place(place(nodes=nodes(35)))
        self.assertTrue(any('species count 35 outside 10-34' in e for e in errs), errs)
        self.assertFalse(any('species count' in e for e in self.pl.check_place(place())))


    def test_1600_a_species_node_may_not_carry_a_role_label(self):   # owner 13 Dec: "Keystone grazer" on a species node hid it from the species count and the concept-node count
        n = nodes(); n[0]['cat'] = 'Keystone grazer'
        self.pl.tab['ss00-x'] = {'sk': 'taxon'}
        errs = self.pl.check_place(place(nodes=n))
        self.assertTrue(any('role label' in e and 'n0' in e for e in errs), errs)
        self.pl.tab['ss00-x'] = {'sk': 'resource'}
        self.assertFalse(any('role label' in e for e in self.pl.check_place(place(nodes=n))))

    def test_a_pilot_place_may_be_small_but_a_main_place_may_not(self):   # owner 9 Dec: missing data is allowed in pilot
        small = nodes(4)
        self.assertEqual([e for e in self.pl.check_place(place(nodes=small, raw=[['n0', 'n1']], stage='pilot')) if 'too small' in e or 'species count' in e], [])
        self.assertTrue(any('too small' in e for e in self.pl.check_place(place(nodes=small, raw=[['n0', 'n1']]))))
        self.assertTrue(any('too small' in e for e in self.pl.check_place(place(nodes=nodes(3), raw=[['n0', 'n1']], stage='pilot'))))   # below the pilot minimum
        self.assertTrue(any('outside 2-34' in e for e in self.pl.check_place(place(nodes=nodes(35), stage='pilot'))))   # the upper limit stays


class Add(Base):
    def test_a_whole_place_is_written_after_its_files(self):
        done = []; r = self.pl.ensure({'id': 'newpark', 'name': 'New Park', 'lat': 40.0, 'lon': -100.0, 'wiki': 'New Park', 'prefix': '', 'pinsrc': 'https://en.wikipedia.org/wiki/New_Park'}, gather_ok(committed=done), self.ledger)
        self.assertEqual((r['status'], r['id']), ('added', 'newpark')); self.assertEqual(done, ['newpark']); self.assertTrue(self.exists('data/places/newpark.json'))
        self.assertEqual(self.pl.ensure({'id': 'newpark', 'name': 'New Park', 'lat': 40.0, 'lon': -100.0, 'wiki': 'New Park', 'pinsrc': 'https://en.wikipedia.org/wiki/New_Park'}, gather_ok(), self.ledger)['status'], 'exists')   # idempotent

    def test_a_dry_run_writes_nothing(self):
        r = self.pl.ensure({'id': 'newpark', 'name': 'New Park', 'lat': 40.0, 'lon': -100.0, 'wiki': 'New Park', 'pinsrc': 'https://en.wikipedia.org/wiki/New_Park'}, gather_ok(), self.ledger, dry=True)
        self.assertEqual(r['status'], 'added'); self.assertFalse(self.exists('data/places/newpark.json')); self.assertFalse(self.exists('data/ledger/place.json'))

    def test_every_required_step_refuses_when_it_is_missing(self):
        for step in contracts.PLACE_REQUIRED:
            d = tempfile.mkdtemp(); RT.build(d); pl = P.Places(d); led = cl.Ledger('place', d)
            def g(cand, pid, step=step):
                steps = {s: {'result': 'found', 'detail': 'ok'} for s in contracts.PLACE_REQUIRED}; steps[step] = {'result': 'missing', 'detail': 'none'}
                return steps, place(pid), (lambda: self.fail('commit must not run'))
            r = pl.ensure({'id': 'newpark', 'name': 'New Park', 'lat': 40.0, 'lon': -100.0, 'wiki': 'New Park', 'pinsrc': 'https://en.wikipedia.org/wiki/New_Park'}, g, led)
            self.assertEqual((r['status'], r['reason']), ('refused', step)); self.assertFalse(os.path.exists(os.path.join(d, 'data/places/newpark.json')))
            self.assertEqual(led.get('New Park')['reason'], step)

    def test_a_picture_is_not_required_to_add_a_place_to_pilot(self): self.assertNotIn('picture', contracts.PLACE_REQUIRED)   # owner 10 Dec: a missing picture is missing data, allowed in pilot and required for main (build/promote_check.py)

    def test_a_duplicate_is_refused_and_named(self):
        r = self.pl.ensure({'name': 'Park One Trail', 'lat': 41.01, 'lon': -90.0, 'wiki': 'Trail', 'pinsrc': 'https://example.org/x'}, gather_ok(), self.ledger)
        self.assertEqual((r['status'], r['reason']), ('refused', 'duplicate')); self.assertIn('p1', r['steps']['identity']['detail'])

    def test_a_place_that_breaks_a_rule_is_refused_whole(self):
        r = self.pl.ensure({'id': 'newpark', 'name': 'New Park', 'lat': 40.0, 'lon': -100.0, 'wiki': 'New Park', 'pinsrc': 'https://en.wikipedia.org/wiki/New_Park'}, gather_ok(place(nodes=nodes(3))), self.ledger)
        self.assertEqual((r['status'], r['reason']), ('refused', 'place')); self.assertFalse(self.exists('data/places/newpark.json'))

    def test_a_refusal_that_is_added_later_leaves_the_ledger(self):
        c = {'id': 'newpark', 'name': 'New Park', 'lat': 40.0, 'lon': -100.0, 'wiki': 'New Park', 'pinsrc': 'https://en.wikipedia.org/wiki/New_Park'}
        def g(cand, pid):
            steps = {s: {'result': 'found', 'detail': 'ok'} for s in contracts.PLACE_REQUIRED}; steps['outline'] = {'result': 'missing', 'detail': 'none'}; return steps, place(pid), (lambda: None)
        self.pl.ensure(c, g, self.ledger); self.assertIsNotNone(cl.Ledger('place', self.d).get('New Park'))
        self.pl.ensure(c, gather_ok(), self.ledger); self.assertIsNone(cl.Ledger('place', self.d).get('New Park'))


class Update(Base):
    def test_a_story_source_is_recorded_from_the_places_own_article(self):
        # #1898: `storysrc` records the place's Wikipedia article and the day as the source of its story; a place with no story is refused
        r = self.pl.update('p1', {'storysrc': 'yes'}); self.assertEqual((r['status'], r['reason']), ('refused', 'story'))
        e = json.load(open(self.pl.path('p1'))); e.update(story='A story.', matters='Why.'); json.dump(e, open(self.pl.path('p1'), 'w')); self.pl = P.Places(self.d)   # stories enter only through the pipeline, never through update
        r = self.pl.update('p1', {'storysrc': 'yes'}); self.assertEqual(r['status'], 'updated')
        import place_inputs; st = place_inputs.PlaceInputs(self.d).recs['p1']['story']['from']; self.assertEqual(st['src'], 'https://en.wikipedia.org/wiki/Park_One_Image')
        r = self.pl.update('p1', {'storysrc': 'yes'}, dry=True); self.assertEqual(r['status'], 'updated')

    def test_a_story_source_takes_the_version_and_day_of_the_places_own_source_entry(self):   # #1795: a pointer to the page version, no text
        e = json.load(open(self.pl.path('p1'))); e.update(story='A story.', matters='Why.', sources=[{'title': 'Park One Image', 'url': 'https://en.wikipedia.org/wiki/Park_One_Image', 'at': '2026-12-01', 'rev': 4242}] + list(e.get('sources') or []))
        json.dump(e, open(self.pl.path('p1'), 'w')); self.pl = P.Places(self.d)
        r = self.pl.update('p1', {'storysrc': 'yes'}); self.assertEqual(r['status'], 'updated')
        import place_inputs; f = place_inputs.PlaceInputs(self.d).recs['p1']['story']['from']; self.assertEqual((f['rev'], f['at']), (4242, '2026-12-01'))

    def test_a_story_source_uses_the_one_dated_wikipedia_entry_when_imgwiki_is_not_among_the_sources(self):   # #1795: 'Horshoe Lake' (typo) against the real 'Horseshoe Lake' entry
        e = json.load(open(self.pl.path('p1'))); e.update(story='A story.', matters='Why.', imgwiki='Horshoe Lake State Park', sources=[{'title': 'Horseshoe Lake', 'url': 'https://en.wikipedia.org/wiki/Horseshoe_Lake_State_Park', 'at': '2026-12-02', 'rev': 77}])
        json.dump(e, open(self.pl.path('p1'), 'w')); self.pl = P.Places(self.d)
        r = self.pl.update('p1', {'storysrc': 'yes'}); self.assertEqual(r['status'], 'updated')
        import place_inputs; f = place_inputs.PlaceInputs(self.d).recs['p1']['story']['from']; self.assertEqual((f['rev'], f['at'], f['src']), (77, '2026-12-02', 'https://en.wikipedia.org/wiki/Horseshoe_Lake_State_Park'))
        e = json.load(open(self.pl.path('p1'))); e['sources'].append({'title': 'Other', 'url': 'https://en.wikipedia.org/wiki/Other_Page', 'at': '2026-12-03', 'rev': 78}); json.dump(e, open(self.pl.path('p1'), 'w')); self.pl = P.Places(self.d)
        import places as PL; self.assertEqual(PL._source_read(e, 'Horshoe Lake State Park'), (None, None, None))   # two other entries: nothing is guessed

    def test_a_flagged_story_comes_off_with_its_record(self):
        # #1438: `dropstory` removes the story, its "why it matters" and its story record; a place with no story is unchanged
        e = json.load(open(self.pl.path('p1'))); e.update(story='A story.', matters='Why.'); json.dump(e, open(self.pl.path('p1'), 'w')); self.pl = P.Places(self.d)
        self.assertEqual(self.pl.update('p1', {'storysrc': 'yes'})['status'], 'updated')
        self.assertEqual(self.pl.update('p1', {'dropstory': 'yes'}, dry=True)['status'], 'updated'); self.assertIn('story', json.load(open(self.pl.path('p1'))))
        self.assertEqual(self.pl.update('p1', {'dropstory': 'yes'})['status'], 'updated')
        e = json.load(open(self.pl.path('p1'))); self.assertNotIn('story', e); self.assertNotIn('matters', e)
        import place_inputs; self.assertNotIn('story', place_inputs.PlaceInputs(self.d).recs.get('p1', {}))
        self.assertEqual(self.pl.update('p1', {'dropstory': 'yes'})['status'], 'unchanged')

    def test_a_source_entry_needs_the_day_it_was_read(self):
        # #1662: an entry added to the sources list with no `at` is refused; an old undated one may stay, a dated one may be added
        old = [{'title': 'Old page', 'url': 'https://example.org/old'}]   # an old entry with no date
        e = json.load(open(self.pl.path('p1'))); e['sources'] = old; json.dump(e, open(self.pl.path('p1'), 'w')); self.pl = P.Places(self.d)
        undated = len(self.pl.undated(self.pl.places['p1']))
        r = self.pl.update('p1', {'sources': old + [{'title': 'Atlas', 'url': 'https://example.org/a'}]}, dry=True); self.assertEqual(r['status'], 'refused'); self.assertIn('no date', ' '.join(r['errors']))
        r = self.pl.update('p1', {'sources': old + [{'title': 'Atlas', 'url': 'https://example.org/a', 'at': '2026-12-20'}]}, dry=True); self.assertEqual(r['status'], 'updated')
        r = self.pl.update('p1', {'sources': old, 'blurb': 'Other'}, dry=True); self.assertEqual(r['status'], 'updated'); self.assertEqual(len(self.pl.undated(self.pl.places['p1'])), undated)

    def test_a_change_is_checked_as_it_would_be_afterwards(self):
        self.assertEqual(self.pl.update('p1', {'blurb': 'New blurb'})['status'], 'updated'); self.assertEqual(json.load(open(self.pl.path('p1')))['blurb'], 'New blurb')
        self.assertEqual(self.pl.update('p1', {'blurb': 'New blurb'})['status'], 'unchanged')
        r = self.pl.update('p1', {'nodes': nodes(3)}); self.assertEqual((r['status'], r['reason']), ('refused', 'place'))

    def test_a_species_added_to_a_place_needs_evidence_it_is_in_the_area(self):
        RT.w(self.d, 'data/species/rows/sn/sn01-x.json', RT.row('sn01-x', 'Newcomer', 'Newcomer page', latin='Specius newcomer', tl=1), indent=1); self.pl = P.Places(self.d)
        ns = [dict(n) for n in json.load(open(self.pl.path('p1')))['nodes']]; ns[9]['sp'] = 'sn01-x'
        r = self.pl.update('p1', {'nodes': ns}, dry=True); self.assertEqual((r['status'], r['reason']), ('refused', 'area')); self.assertIn('sn01-x', r['errors'][0])
        self.assertEqual(self.pl.update('p1', {'nodes': ns}, dry=True, area={'sn01-x': 'blog'})['reason'], 'area')
        self.assertEqual(self.pl.update('p1', {'nodes': ns}, dry=True, area={'sn01-x': 'gbif'})['reason'], 'area')   # a bare `gbif` names no record (owner 13 Dec)
        self.assertEqual(self.pl.update('p1', {'nodes': ns}, dry=True, area={'sn01-x': 'gbif:1:outline:1'})['status'], 'updated')
        self.assertEqual(self.pl.update('p1', {'nodes': ns}, dry=True, area={'sn01-x': 'https://en.wikipedia.org/wiki/Specius'})['status'], 'updated')
        self.assertEqual(self.pl.update('p1', {'nodes': ns}, dry=True, area='search')['status'], 'updated')   # regenerate: the species came from a search of the area
        self.assertFalse(self.exists('data/place_inputs/p1.json'))   # a dry run records nothing
        self.assertEqual(self.pl.update('p1', {'nodes': ns}, area={'sn01-x': 'https://en.wikipedia.org/wiki/Specius'})['status'], 'updated')
        self.assertEqual(json.load(open(os.path.join(self.d, 'data/place_inputs/p1.json')))['area'], {'sn01-x': 'https://en.wikipedia.org/wiki/Specius'})   # the evidence is kept (#1453)

    def test_the_id_never_changes_and_unknown_places_are_refused(self):
        self.assertEqual(self.pl.update('p1', {'id': 'x'})['reason'], 'field'); self.assertEqual(self.pl.update('ghost', {'blurb': 'x'})['reason'], 'no such place')

    def test_an_article_another_place_holds_is_refused(self):
        RT.w(self.d, 'data/places/p2.json', place('p2', imgwiki='Second Article')); self.pl = P.Places(self.d)
        r = self.pl.update('p2', {'imgwiki': 'Park One Image'}); self.assertEqual(r['status'], 'refused'); self.assertIn('p1', r['errors'][0])

    def test_a_dry_update_writes_nothing(self):
        self.pl.update('p1', {'blurb': 'x'}, dry=True); self.assertNotIn('blurb', json.load(open(self.pl.path('p1'))))


    def test_a_new_place_needs_its_pin_source_and_it_is_stored_with_the_place(self):   # owner 15 Dec, #1662
        c = {'id': 'newpark', 'name': 'New Park', 'lat': 40.0, 'lon': -100.0, 'wiki': 'New Park'}
        r = self.pl.ensure(c, gather_ok(), self.ledger); self.assertEqual((r['status'], r['reason']), ('refused', 'pin'))
        self.assertFalse(os.path.exists(self.pl.path('newpark')))
        r = self.pl.ensure(dict(c, pinsrc=' https://en.wikipedia.org/wiki/New_Park '), gather_ok(), self.ledger); self.assertEqual(r['status'], 'added')
        rec = json.load(open(os.path.join(self.d, 'data', 'place_inputs', 'newpark.json')))['pin']; self.assertEqual((rec['src'], rec['lat'], rec['lon']), ('https://en.wikipedia.org/wiki/New_Park', 40.0, -100.0))

    def test_a_moved_point_needs_its_source_and_the_source_is_kept_beside_the_place(self):   # owner 14 Dec, #1662
        at = self.pl.places['p1']['lat'] + 0.001
        r = self.pl.update('p1', {'lat': at}); self.assertEqual((r['status'], r['reason']), ('refused', 'pin'))
        r = self.pl.update('p1', {'lat': at, 'pinsrc': 'https://en.wikipedia.org/wiki/X'}); self.assertEqual(r['status'], 'updated')
        rec = json.load(open(os.path.join(self.d, 'data', 'place_inputs', 'p1.json')))['pin']; self.assertEqual((rec['src'], rec['lat']), ('https://en.wikipedia.org/wiki/X', at))
        self.assertNotIn('pinsrc', json.load(open(self.pl.path('p1'))))


class AutoText(Base):   # #1941: where the text of an auto-built place came from
    def _auto(self, pid='ap', **kw):
        t = {'blurb': 'Species recorded near the park, linked by recorded feeding.', 'notes': 'Built automatically, not checked by a person. More.', 'auto': True}; t.update(kw)
        RT.w(self.d, 'data/places/%s.json' % pid, place(pid, imgwiki='Auto Article', **t)); self.pl = P.Places(self.d)

    def test_a_change_to_the_text_of_an_auto_place_needs_textfrom(self):
        self._auto()
        r = self.pl.update('ap', {'blurb': 'Written by hand.'}, dry=True); self.assertEqual(r['status'], 'refused'); self.assertIn('textFrom', r['errors'][0])
        self.assertEqual(self.pl.update('ap', {'blurb': 'Written by hand.', 'textFrom': {'rule': 'written', 'at': '2026-12-21'}}, dry=True)['status'], 'updated')

    def test_an_update_that_leaves_the_text_alone_is_not_held_up_by_the_missing_record(self):
        self._auto(); self.assertNotEqual(self.pl.update('ap', {'short': 'Auto'}, dry=True)['status'], 'refused')

    def test_textfrom_says_autogen_only_when_the_text_is(self):
        import placetext
        ok = place('x', auto=True, blurb='Species recorded near the park, linked by recorded feeding.', notes='Built automatically, not checked by a person. X', textFrom={'rule': 'autogen-v1', 'at': '2026-12-21'})
        self.assertEqual(placetext.problems(ok), [])
        self.assertTrue(placetext.problems(dict(ok, blurb='Hand written.')))                       # not the template
        self.assertTrue(placetext.problems(dict(ok, textFrom={'rule': 'autogen-v1'})))             # no day
        self.assertTrue(placetext.problems(dict(ok, textFrom={'rule': 'made-up', 'at': '2026-12-21'})))
        self.assertTrue(placetext.problems(dict(ok, auto=False)))                                    # autogen-v1 is only for an auto place
        self.assertEqual(placetext.problems(dict(ok, blurb='Hand written.', textFrom={'rule': 'written'})), [])
        self.assertEqual(placetext.problems(dict(ok, auto=False, blurb='By hand.', textFrom={'rule': 'written', 'at': '2026-12-22'})), [])   # a hand-written place records `written` too (#2117)

    def test_the_count_skips_places_that_have_a_record_and_places_that_are_not_auto(self):
        import placetext
        RT.w(self.d, 'data/places/a1.json', place('a1', auto=True, blurb='b')); RT.w(self.d, 'data/places/a2.json', place('a2', auto=True, blurb='b', textFrom={'rule': 'written'})); RT.w(self.d, 'data/places/a3.json', place('a3', blurb='b'))
        self.assertEqual(placetext.counts(self.d), (1, 0))

class Delete(Base):
    def test_a_journey_that_ends_in_the_place_keeps_it(self):
        RT.w(self.d, 'data/journeys/j2.json', {'id': 'j2', 'ends': [{'eco': 'p1', 'node': 'n0'}]})
        r = self.pl.delete('p1', 'test'); self.assertEqual((r['status'], r['reason']), ('kept', 'journey')); self.assertTrue(self.exists('data/places/p1.json'))

    def test_a_place_where_a_main_journey_stops_cannot_move_to_pilot(self):   # #1617
        RT.w(self.d, 'data/journeys/j2.json', {'id': 'j2', 'ends': [{'eco': 'p1', 'node': 'n0'}]})
        r = self.pl.update('p1', {'stage': 'pilot'}); self.assertEqual((r['status'], r['reason']), ('refused', 'journey'))
        RT.w(self.d, 'data/journeys/j2.json', {'id': 'j2', 'stage': 'pilot', 'ends': [{'eco': 'p1', 'node': 'n0'}]})
        self.assertEqual(self.pl.update('p1', {'stage': 'pilot'})['status'], 'updated')

    def test_a_delete_needs_a_reason_and_a_dry_run_removes_nothing(self):
        self.assertEqual(self.pl.delete('p1', '')['reason'], 'reason')
        self.assertEqual(self.pl.delete('p1', 'dup', dry=True)['status'], 'removed'); self.assertTrue(self.exists('data/places/p1.json'))

    def test_the_place_and_its_records_go_together(self):
        RT.w(self.d, 'data/order/0000-main.json', ['p1', 'p2']); RT.w(self.d, 'data/outlines/p1.json', {'n': 'x', 'r': []})
        RT.w(self.d, 'data/outline-records/p1/p1.json', {'a': 1}); RT.w(self.d, 'data/outline-records/p2/p2.json', {'a': 2}); RT.w(self.d, 'photos/places/places.json', {'p1': {'f': 'p1.jpg'}})
        r = self.pl.delete('p1', 'duplicate of p2'); self.assertEqual(r['status'], 'removed')
        self.assertFalse(self.exists('data/places/p1.json')); self.assertFalse(self.exists('data/outlines/p1.json'))
        self.assertEqual(json.load(open(os.path.join(self.d, 'data/order/0000-main.json'))), ['p2'])
        self.assertFalse(self.exists('data/outline-records/p1/p1.json')); self.assertTrue(self.exists('data/outline-records/p2/p2.json')); self.assertEqual(json.load(open(os.path.join(self.d, 'photos/places/places.json'))), {})

    def test_1383_the_species_rows_only_the_deleted_place_used_go_with_it(self):
        import deleteplaces as DP
        RT.w(self.d, 'data/places/p2.json', {'id': 'p2', 'name': 'Park Two', 'short': 'Park Two', 'lat': 42.0, 'lon': -91.0, 'kind': 'Forest', 'imgwiki': 'Park Two Image', 'nodes': [{'id': 'n%d' % i, 'sp': 'ss%02d-x' % i} for i in range(3)], 'raw': [['n1', 'n0'], ['n2', 'n0']]}, indent=1)   # another place keeps ss00 to ss02
        self.assertTrue(self.exists('data/species/rows/ss/ss03-x.json'))
        res = DP.run(self.d, [{'id': 'p1', 'reason': 'test'}]); self.assertEqual([r['status'] for r in res], ['removed'])
        out = DP.cleanup(self.d, 'only p1 used it'); self.assertIn('ss03-x', out['rows']); self.assertFalse(self.exists('data/species/rows/ss/ss03-x.json'))


class UpdateCleansNodePictures(unittest.TestCase):
    def test_1600_an_update_drops_the_node_pictures_it_leaves_orphaned_and_a_dry_run_reports_only(self):   # as a delete does (#1383)
        import io, contextlib
        from unittest import mock
        import updateplaces as UP, deleteplaces as DP
        res = [{'id': 'p', 'status': 'updated'}]
        import place_inputs
        for dry in (False, True):
            with mock.patch.object(place_inputs, 'stamp') as st, mock.patch.object(UP, 'run', return_value=res), mock.patch.object(DP, 'drop_orphan_node_pictures', return_value=['x:y']) as m, contextlib.redirect_stdout(io.StringIO()) as out:
                UP.main(['--changes', '[{"id":"p","set":{"blurb":"b"}}]'] + (['--dry'] if dry else []))
            self.assertEqual(st.call_count, 0 if dry else 1)   # the web record follows a live change (#1617)
            m.assert_called_once_with('.', dry); self.assertIn('"node_pictures": ["x:y"]', out.getvalue())
        with mock.patch.object(UP, 'run', return_value=[{'id': 'p', 'status': 'refused'}]), mock.patch.object(DP, 'drop_orphan_node_pictures') as m, contextlib.redirect_stdout(io.StringIO()):
            UP.main(['--changes', '[{"id":"p","set":{"blurb":"b"}}]'])
        m.assert_not_called()


class RealData(unittest.TestCase):
    def test_every_existing_place_passes_the_checks_and_no_two_share_an_article(self):
        pl = P.Places(ROOT)
        bad = {i: pl.check_place(p) for i, p in pl.places.items() if pl.check_place(p)}; self.assertEqual(bad, {})
        self.assertEqual(sum(1 for v in pl.by_article.values() if len(v) > 1) <= 1, True)


class Admission(Base):
    """DATA-RULES P7: a place is added only when it meets the floors and has a record behind every link; an update never adds a problem."""
    CAND = {'id': 'newpark', 'name': 'New Park', 'lat': 40.0, 'lon': -100.0, 'wiki': 'New Park', 'pinsrc': 'https://en.wikipedia.org/wiki/New_Park'}

    def refused(self, pl):
        r = self.pl.ensure(self.CAND, gather_ok(pl), self.ledger)
        self.assertEqual((r['status'], r['reason']), ('refused', 'admission'), r)
        self.assertFalse(self.exists('data/places/newpark.json')); self.assertEqual(cl.Ledger('place', self.d).get('New Park')['reason'], 'admission')
        return r

    def test_too_few_links_species_or_plants_is_refused_and_recorded(self):
        r = self.refused(place(raw=[list(x) for x in LINKS[:5]], ev={'%s>%s' % (a, b): ['gs'] for a, b in LINKS[:5]}))
        self.assertTrue(any(e.startswith('links 5<15') for e in r['errors']), r['errors'])
        r = self.refused(place(nodes=[dict(n, sp='ss05-x') for n in nodes()]))
        self.assertTrue(any(e.startswith('plants 0<3') for e in r['errors']), r['errors'])

    def test_a_place_mostly_on_family_level_records_is_added(self):   # owner 6 Dec 2026: Rule 4 removed
        ev = {'%s>%s' % (a, b): ['gf' if i < 11 else 'gs'] for i, (a, b) in enumerate(LINKS)}
        self.assertEqual(self.pl.ensure(self.CAND, gather_ok(place(ev=ev)), self.ledger, dry=True)['status'], 'added')

    def test_a_link_with_no_record_is_refused(self):
        self.assertTrue(any('without evidence' in e for e in self.refused(place(ev={}))['errors']))

    def test_a_place_that_already_falls_short_may_be_edited_but_not_made_worse(self):
        self.assertEqual(self.pl.update('p1', {'blurb': 'x'})['status'], 'updated')   # p1 has 10 species, 9 links and no records: held, not blocked
        r = self.pl.update('p1', {'raw': json.load(open(self.pl.path('p1')))['raw'] + [['n8', 'n2']]}); self.assertEqual((r['status'], r['reason']), ('refused', 'admission'))   # one more link with no record: worse
        self.assertEqual(len(json.load(open(self.pl.path('p1')))['raw']), 9)
        ev = {'n%d>n0' % i: ['gs'] for i in range(1, 10)}
        self.assertEqual(self.pl.update('p1', {'ev': ev})['status'], 'updated')   # fixing one of its problems is fine

    def test_removing_links_that_have_no_source_is_allowed_even_below_the_floor(self):
        r = self.pl.update('p1', {'raw': [['n1', 'n0']]}); self.assertEqual(r['status'], 'updated')   # p1: 9 links, none with a record; dropping 8 of them leaves 1 link, below the floor, and that is not "worse" (#1326)
        self.assertEqual(len(json.load(open(self.pl.path('p1')))['raw']), 1)

    def test_a_node_left_with_no_link_may_be_dropped_with_its_unsourced_links_but_a_linked_one_may_not(self):
        old = json.load(open(self.pl.path('p1'))); keep = [n for n in old['nodes'] if n['id'] in ('n0', 'n1')]
        new = dict(old, raw=[['n1', 'n0']], nodes=keep)
        self.assertTrue(self.pl._only_drops_unsourced_links(old, new))                      # the other eight have no link left
        self.assertFalse(self.pl._only_drops_unsourced_links(old, dict(new, nodes=keep[:1])))   # n1 still has a link
        self.assertFalse(self.pl._only_drops_unsourced_links(old, dict(old)))               # nothing removed

    def test_an_update_that_breaks_a_good_place_is_refused(self):
        RT.w(self.d, 'data/places/p3.json', place('p3', imgwiki='Third Article')); RT.w(self.d, 'photos/places/places.json', {'p3': {'f': 'p3.jpg'}}); self.pl = P.Places(self.d)
        self.assertEqual(self.pl.admission(self.pl.places['p3']), [])
        r = self.pl.update('p3', {'ev': {}}); self.assertEqual((r['status'], r['reason']), ('refused', 'admission'))

    def test_a_place_without_a_stored_picture_may_be_pilot_but_may_not_be_main(self):   # owner 11 Dec, #1524: the plain icon no longer counts for main
        RT.w(self.d, 'data/places/p4.json', place('p4', imgwiki='Fourth Article', stage='pilot')); self.pl = P.Places(self.d)
        self.assertEqual(self.pl.admission(self.pl.places['p4']), [])   # pilot: missing data is allowed
        r = self.pl.update('p4', {'stage': None}); self.assertEqual((r['status'], r['reason']), ('refused', 'admission')); self.assertIn('no stored picture', ' '.join(r['errors']))
        RT.w(self.d, 'photos/places/places.json', {'p4': {'f': 'p4.jpg'}}); RT.w(self.d, 'data/place_inputs/p4.json', {'area': {'ss%02d-x' % i: 'gbif:%d:outline:%d' % (i + 1, i + 7) for i in range(10)}}); self.pl = P.Places(self.d)   # every species has its area record (owner 17 Dec, #1599)
        r = self.pl.update('p4', {'stage': None}, dry=True); self.assertEqual((r['status'], r['reason']), ('refused', 'outline'))   # #1617
        RT.w(self.d, 'data/outlines/p4.json', {'n': 'x', 'r': []}); self.pl = P.Places(self.d)
        r = self.pl.update('p4', {'stage': None}, dry=True); self.assertEqual((r['status'], r['reason']), ('refused', 'admission'))   # owner 22 Dec, #2122: the writer also refuses an unsourced move
        self.assertTrue(all(e.startswith('not sourced: ') for e in r['errors']), r['errors'])
        RT.w(self.d, 'photos/place-records/p4/p4.json', {'pic': {'f': 'p4.jpg', 'a': 'A. Author', 'l': 'CC BY 4.0', 'p': 'https://commons.wikimedia.org/wiki/File:X.jpg'}})
        RT.w(self.d, 'data/outline-records/p4.json', {'source': 'OSM', 'licence': 'ODbL', 'licence link': 'https://opendatacommons.org/licenses/odbl/'})
        sourced = {'stage': None, 'sources': [{'title': 'Wikipedia', 'url': 'https://en.wikipedia.org/wiki/X', 'at': '2026-12-25'}], 'textFrom': {'rule': 'written', 'at': '2026-12-25'}}
        r = self.pl.update('p4', sourced, dry=True); self.assertEqual(r['status'], 'updated', r)

    def test_unsupported_listings_are_held_not_thrown_away(self):   # owner 14 Dec, #1601
        import place_inputs
        sids = place_inputs.species_of(self.pl.places['p1'], self.pl.tab); lost = sids[-1]
        RT.w(self.d, 'data/place_inputs/p1.json', {'area': {x: 'gbif:1:outline:1' for x in sids if x != lost}}); self.pl = P.Places(self.d)
        self.assertEqual(self.pl.hold_unsupported('p1')['reason'], 'outline')
        RT.w(self.d, 'data/places/p1.json', dict(self.pl.places['p1'], stage='pilot')); self.pl = P.Places(self.d)
        RT.w(self.d, 'data/outlines/p1.json', {'n': 'x', 'r': []})
        self.assertEqual(self.pl.hold_unsupported('p1', keep={lost})['status'], 'unchanged')   # #2476: its search failed or found it
        r = self.pl.hold_unsupported('p1')
        if r['status'] == 'updated':
            kept = json.load(open(os.path.join(self.d, 'data/held/p1.json')))
            self.assertEqual([n['sp'] for n in kept['nodes']], [lost]); self.assertTrue(kept['raw'])
            self.assertNotIn(lost, [n['sp'] for n in self.pl.places['p1']['nodes']])
        else:
            self.assertFalse(os.path.exists(os.path.join(self.d, 'data/held/p1.json')))
            self.fail('not held: %s' % r)

    def test_taking_out_species_may_not_take_the_last_sun_or_decomposer_node_with_them(self):   # 16 Dec, #1138: a resource whose only links were to the dropped plants went with them and the place failed the gate
        self.pl.tab['sun-x'] = {'sk': 'resource', 'cat': 'abiotic'}; self.pl.tab['dec-x'] = {'sk': 'resource', 'cat': 'decomp'}
        e = {'id': 'pz', 'nodes': [{'id': 'sun', 'sp': 'sun-x'}, {'id': 'dec', 'sp': 'dec-x'}, {'id': 'a', 'sp': 'ss00-x'}, {'id': 'b', 'sp': 'ss01-x'}, {'id': 'c', 'sp': 'ss02-x'}],
             'raw': [['sun', 'a'], ['a', 'b'], ['b', 'dec'], ['b', 'c'], ['c', 'dec']]}
        self.pl.places['pz'] = e
        ch, err = self.pl.without('pz', ['ss00-x']); self.assertIsNone(ch); self.assertIn('abiotic', err)   # sun only fed a
        ch, err = self.pl.without('pz', ['ss02-x']); self.assertIsNone(err); self.assertIn('dec', {n['id'] for n in ch['nodes']})   # dec still has a link to b

    def test_a_main_place_may_not_use_a_pilot_species_row(self):   # owner 12 Dec (#1443)
        row = dict(RT.row('ss00-x', 'Species 0', 'Species page 0', latin='Specius n0', tl=1), stage='pilot'); RT.w(self.d, 'data/species/rows/ss/ss00-x.json', row, indent=1); self.pl = P.Places(self.d)
        main = dict(self.pl.places['p1'], stage=None); main.pop('stage')
        self.assertTrue(any('pilot species rows' in e for e in self.pl.check_place(main)))
        self.assertFalse(any('pilot species rows' in e for e in self.pl.check_place(dict(main, stage='pilot'))))

    def _pilot_row(self, **have):   # a pilot row for ss00 with the pieces a main row needs, each one switched on or off
        row = dict(RT.row('ss00-x', 'Species 0', 'Species page 0', latin='Specius n0', tl=1), stage='pilot', about=have.get('about', 'A plant.'))
        RT.w(self.d, 'data/species/rows/ss/ss00-x.json', row, indent=1)
        SF.put_list(self.d, 'pic', {'ss00-x': {'file': 'x', 'author': 'A'}} if have.get('picture', True) else {})
        if have.get('taxonomy', True): RT.put_tax(self.d, {'ss00-x': {'key': 1, 'rank': 'SPECIES'}})   # the row's own match (#1802)
        self.pl = P.Places(self.d)

    def test_a_pilot_row_that_meets_every_main_rule_is_promoted_with_the_place(self):   # owner 13 Dec: one definition, rows.main_problems
        self._pilot_row(); self.assertEqual(self.pl.rows.main_problems('ss00-x'), [])
        main = dict(self.pl.places['p1']); main.pop('stage', None)
        self.assertFalse(any('pilot species rows' in e for e in self.pl.check_place(main)))
        self.pl._promote_used(main)
        self.assertNotIn('stage', json.load(open(os.path.join(self.d, 'data/species/rows/ss/ss00-x.json'))))

    def test_a_resource_row_keeps_its_summary_in_desc(self):   # soil, sun and water rows have `desc`, not `about` (13 Dec, #1600); and `cached=True` gives the same answer
        self._pilot_row(); tab = self.pl.rows.tab
        tab['rs-a'] = {'sk': 'resource', 'wiki': 'Soil', 'desc': 'Needle litter makes acidic soil.'}; tab['rs-b'] = {'sk': 'resource', 'wiki': 'Sun'}
        self.assertNotIn('no summary', self.pl.rows.main_problems('rs-a')); self.assertIn('no summary', self.pl.rows.main_problems('rs-b'))
        self.assertEqual(self.pl.rows.main_problems('rs-a', cached=True), self.pl.rows.main_problems('rs-a'))

    def test_a_pilot_row_missing_any_main_step_blocks_the_place_and_says_which(self):
        for missing, text in (('picture', 'no picture'), ('taxonomy', 'no taxonomy'), ('about', 'no summary')):
            self._pilot_row(**{missing: False if missing != 'about' else ''}); self.assertEqual(self.pl.rows.main_problems('ss00-x'), [text])
            main = dict(self.pl.places['p1']); main.pop('stage', None)
            self.assertTrue(any('ss00-x (%s)' % text in e for e in self.pl.check_place(main)), missing)

    def test_a_short_place_may_be_pilot_but_may_not_become_main_and_moving_to_pilot_is_allowed(self):   # owner 8 Dec: missing data is allowed in pilot, required for main; bad data never
        pl = self.pl; ids = sorted(pl.places)
        short = next((i for i in ids if pl.admission(pl.places[i])), None)
        if short is None: self.skipTest('no short place in the fixture')
        r = pl.update(short, {'stage': 'pilot'}); self.assertEqual(r['status'], 'updated', r)      # main to pilot: fine
        self.assertEqual([w for w in pl.admission(pl.places[short]) if 'without evidence' not in w], [])   # as pilot it only has to be free of bad data
        r = pl.update(short, {'stage': 'main'}); self.assertEqual((r['status'], r['reason']), ('refused', 'admission'))   # pilot to main while short


class Improved(unittest.TestCase):
    """A problem the place already had, only smaller, is progress and not a new problem (#1326): a top-up that takes a place from 8 to 9 links is not refused."""
    before = ['links 8<15', 'plants 0<3', '5 links without evidence']

    def test_a_smaller_problem_of_the_same_kind_is_progress(self):
        for w in ('links 9<15', 'plants 0<3', '4 links without evidence'): self.assertTrue(P._improved(w, self.before), w)

    def test_a_bigger_or_new_problem_is_not(self):
        for w in ('links 7<15', '6 links without evidence', 'species 9<12'): self.assertFalse(P._improved(w, self.before), w)


class MainNeedsAreaEvidence(Base):   # owner 17 Dec (#1599): a place enters main only when each of its species has a record that it occurs in the area; a genus row with none is one of them; pilot may lack them
    def count(self): return admission.unevidenced(self.pl.places['p1'], self.d, self.pl.tab)

    def test_the_count_ignores_resource_rows_and_bare_words_and_counts_a_wikipedia_address_or_a_full_record(self):
        self.assertEqual(self.count(), 10)   # p1 has ten species nodes and no record for any
        ids = ['ss%02d-x' % i for i in range(10)]
        RT.w(self.d, 'data/place_inputs/p1.json', {'area': {ids[0]: 'https://en.wikipedia.org/wiki/S0', ids[1]: 'gbif:1:outline:7', ids[2]: 'gbif', ids[3]: 'search'}}, indent=1)
        self.assertEqual(self.count(), 8)   # the bare words name no record
        self.assertEqual(admission.unevidenced(self.pl.places['p1'], self.d, self.pl.tab, extra=ids[2:4]), 6)   # species added in this very change bring their record with them
        self.assertIn('8 species without area evidence', admission.missing(self.pl.places['p1'], lambda n: 1, unevidenced=8)); self.assertNotIn('area evidence', ' '.join(admission.missing(self.pl.places['p1'], lambda n: 1, unevidenced=0)))

    def test_a_pilot_place_with_species_that_have_no_area_record_cannot_enter_main_until_they_do(self):
        pl = self.pl; r = pl.update('p1', {'stage': 'pilot'}); self.assertEqual(r['status'], 'updated', r)
        r = pl.update('p1', {'stage': 'main'}); self.assertEqual((r['status'], r['reason']), ('refused', 'admission')); self.assertIn('10 species without area evidence', r['errors'])
        RT.w(self.d, 'data/place_inputs/p1.json', {'area': {'ss%02d-x' % i: 'gbif:%d:outline:%d' % (i + 1, i + 7) for i in range(10)}}, indent=1)
        r = pl.update('p1', {'stage': 'main'}); self.assertNotIn('10 species without area evidence', r.get('errors') or [])   # (it may still miss a floor or a picture: those are other rules)

    def test_evidence_that_comes_with_the_change_counts_for_a_species_it_adds(self):
        RT.w(self.d, 'data/species/rows/sn/sn01-x.json', RT.row('sn01-x', 'Newcomer', 'Newcomer page', latin='Specius newcomer', tl=1), indent=1); self.pl = P.Places(self.d)
        self.assertEqual(self.pl.update('p1', {'stage': 'pilot'})['status'], 'updated')
        RT.w(self.d, 'data/place_inputs/p1.json', {'area': {'ss%02d-x' % i: 'gbif:%d:outline:%d' % (i + 1, i + 7) for i in range(10)}}, indent=1)
        ns = [dict(n) for n in self.pl.places['p1']['nodes']]; ns[9]['sp'] = 'sn01-x'
        r = self.pl.update('p1', {'nodes': ns, 'stage': 'main'}, dry=True, area={'sn01-x': 'gbif:1:outline:1'})
        self.assertNotIn('area evidence', ' '.join(r.get('errors') or []))

    def test_a_place_that_is_already_main_is_not_stopped_by_this_rule(self):
        r = self.pl.update('p1', {'name': 'Park One Renamed'}); self.assertNotIn('area evidence', ' '.join(r.get('errors') or []))


class FarPinMove(Base):   # #2390: a point moved far is another place on the ground
    def setUp(self):
        super().setUp()
        p = json.load(open(os.path.join(self.d, 'data/places/p1.json'))); p['stage'] = 'pilot'; RT.w(self.d, 'data/places/p1.json', p, indent=1)
        import place_inputs; pi = place_inputs.PlaceInputs(self.d); pi.add_area('p1', {'ss00-x': 'gbif:1:circle6:1'}); pi.commit()
        self.pl = P.Places(self.d); self.move = {'lat': 45.0, 'lon': -90.0, 'pinsrc': 'https://en.wikipedia.org/wiki/Park_One'}

    def test_old_records_do_not_count_after_a_far_move(self):
        r = self.pl.update('p1', dict(self.move), area='search'); self.assertEqual((r['status'], r['reason']), ('refused', 'area'))
        self.assertEqual(json.load(open(os.path.join(self.d, 'data/places/p1.json')))['lat'], 41.0)

    def test_a_far_move_with_new_records_replaces_the_old_ones(self):
        import place_inputs
        sp = sorted(set(place_inputs.species_of(self.pl.places['p1'], self.pl.tab)))
        r = self.pl.update('p1', dict(self.move), area={s: 'gbif:2:circle6:9' for s in sp}); self.assertEqual(r['status'], 'updated', r)
        self.assertEqual(set(place_inputs.PlaceInputs(self.d).recs['p1']['area'].values()), {'gbif:2:circle6:9'})

    def test_a_small_move_keeps_them(self):
        r = self.pl.update('p1', dict(self.move, lat=41.01)); self.assertEqual(r['status'], 'updated', r)

    def test_a_main_place_goes_to_pilot_when_moved_far(self):
        p = json.load(open(os.path.join(self.d, 'data/places/p1.json'))); del p['stage']; RT.w(self.d, 'data/places/p1.json', p, indent=1)
        r = P.Places(self.d).update('p1', dict(self.move), area='search'); self.assertEqual((r['status'], r['reason']), ('refused', 'pin'))


    def test_a_far_move_into_the_places_own_outline_is_the_same_place(self):   # #1443
        import place_inputs
        RT.w(self.d, 'data/outlines/p1.json', {'n': 'p', 'r': [[-90.1, 44.9, -89.9, 44.9, -89.9, 45.1, -90.1, 45.1, -90.1, 44.9]], 's': 'osm'})
        r = P.Places(self.d).update('p1', dict(self.move)); self.assertEqual(r['status'], 'updated', r)
        self.assertNotIn('area', place_inputs.PlaceInputs(self.d).recs['p1'])   # the old point's records do not carry over: the evidence step reads them again from the outline


class PinSourceIsALink(Base):   # #2395
    def test_a_sentence_is_refused_for_a_new_and_a_moved_point(self):
        said = 'Wikidata coordinate of the item'
        c = {'id': 'newpark', 'name': 'New Park', 'lat': 40.0, 'lon': -100.0, 'wiki': 'New Park', 'pinsrc': said}
        r = self.pl.ensure(c, gather_ok(), self.ledger); self.assertEqual((r['status'], r['reason']), ('refused', 'pin'))
        r = self.pl.update('p1', {'lat': 41.01, 'pinsrc': said}); self.assertEqual((r['status'], r['reason']), ('refused', 'pin'))


if __name__ == '__main__':
    unittest.main()
