"""#887 step 5b: lib/place_inputs.py records the food web (and story) inputs of a place; a web that changed without a new stamp fails."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'jobs'))   # rows_test.put_tax (fixture helper)
sys.path.insert(0, os.path.join(ROOT, 'lib'))
import place_inputs as pi

def tree(places):
    r = tempfile.mkdtemp(); os.makedirs(os.path.join(r, 'data', 'places'))
    for k, v in places.items(): json.dump(v, open(os.path.join(r, 'data', 'places', k + '.json'), 'w'))
    return r

def place(extra=None, links=(('a', 'b'),)):
    return dict({'id': 'p', 'nodes': [{'id': 'a', 'sp': 'sa'}, {'id': 'b', 'sp': 'sb'}], 'raw': [list(x) for x in links]}, **(extra or {}))

class T(unittest.TestCase):
    def test_stamp_then_check_is_clean_and_idempotent(self):
        r = tree({'p': place()}); self.assertEqual(pi.stamp(r), ['p']); self.assertEqual(pi.PlaceInputs(r).check(), ([], [])); self.assertEqual(pi.stamp(r), [])
        w = pi.PlaceInputs(r).recs['p']['web']; self.assertEqual((w['n'], w['l']), (2, 1))

    def test_a_changed_web_fails_until_stamped(self):
        r = tree({'p': place()}); pi.stamp(r)
        json.dump(place(links=(('a', 'b'), ('b', 'a'))), open(os.path.join(r, 'data', 'places', 'p.json'), 'w'))
        errs, _ = pi.PlaceInputs(r).check(); self.assertEqual(len(errs), 1); self.assertIn('links changed', errs[0]); self.assertIn('pack', errs[0])
        self.assertEqual(pi.stamp(r), ['p']); self.assertEqual(pi.PlaceInputs(r).check()[0], [])
        json.dump(place(extra={'nodes': [{'id': 'a', 'sp': 'sa'}, {'id': 'c', 'sp': 'sc'}]}), open(os.path.join(r, 'data', 'places', 'p.json'), 'w'))
        self.assertIn('nodes changed', pi.PlaceInputs(r).check()[0][0])

    def test_a_species_added_after_the_baseline_needs_area_evidence(self):   # Rule 1 (#1453)
        r = tree({'p': place()}); pi.stamp(r); self.assertEqual(pi.PlaceInputs(r).recs['p']['species'], ['sa', 'sb'])
        json.dump(place(extra={'nodes': [{'id': 'a', 'sp': 'sa'}, {'id': 'b', 'sp': 'sb'}, {'id': 'c', 'sp': 'sc'}]}), open(os.path.join(r, 'data', 'places', 'p.json'), 'w')); pi.stamp(r)
        self.assertEqual(pi.PlaceInputs(r).recs['p']['species'], ['sa', 'sb'])   # the baseline does not move
        errs = pi.PlaceInputs(r).check()[0]; self.assertEqual(len(errs), 1); self.assertIn('sc', errs[0])
        x = pi.PlaceInputs(r); x.add_area('p', {'sc': 'gbif'}); x.commit(); self.assertTrue(any('evidence is not' in e for e in pi.PlaceInputs(r).check()[0]))   # a bare `gbif` names no record (owner 13 Dec)
        x = pi.PlaceInputs(r); x.add_area('p', {'sc': 'https://en.wikipedia.org/wiki/Sc'}); x.commit(); self.assertEqual(pi.PlaceInputs(r).check()[0], [])
        x = pi.PlaceInputs(r); x.add_area('p', {'sc': 'a blog'}); x.commit(); self.assertTrue(any('evidence is not' in e for e in pi.PlaceInputs(r).check()[0]))

    def test_bare_search_evidence_and_unrecorded_baseline_species_only_fall(self):   # owner 13 Dec: ratchets
        r = tree({'p': place()}); pi.stamp(r)   # baseline sa, sb with no evidence: 2 unrecorded
        old = (pi.NO_EVIDENCE_LIMIT, pi.BARE_EVIDENCE_LIMIT)
        try:
            pi.NO_EVIDENCE_LIMIT = 2; self.assertEqual(pi.PlaceInputs(r).check()[0], [])
            pi.NO_EVIDENCE_LIMIT = 1; self.assertTrue(any('no evidence that they occur' in e for e in pi.PlaceInputs(r).check()[0]))
            pi.NO_EVIDENCE_LIMIT = 2; x = pi.PlaceInputs(r); x.add_area('p', {'sa': 'search'}); x.commit()
            pi.BARE_EVIDENCE_LIMIT = 1; self.assertEqual(pi.PlaceInputs(r).check()[0], [])
            pi.BARE_EVIDENCE_LIMIT = 0; self.assertTrue(any('bare word `search`' in e for e in pi.PlaceInputs(r).check()[0]))
        finally: pi.NO_EVIDENCE_LIMIT, pi.BARE_EVIDENCE_LIMIT = old

    def test_no_bare_search_evidence_is_left_anywhere(self):
        import importlib; self.assertEqual(importlib.reload(pi).BARE_EVIDENCE_LIMIT, 0)

    def test_evidence_counts_each_species_in_a_place_once_by_its_best_evidence(self):   # the dashboard's evidence tiles; `none` is the count NO_EVIDENCE_LIMIT limits
        r = tree({'p': place()}); pi.stamp(r); self.assertEqual(pi.evidence_counts(r), {'pairs': 2, 'species': 2, 'gbif': 0, 'wikipedia': 0, 'search': 0, 'none': 2, 'no_outline': 2})
        x = pi.PlaceInputs(r); x.add_area('p', {'sa': 'search', 'sb': 'https://en.wikipedia.org/wiki/Sb'}); x.commit()
        self.assertEqual(pi.evidence_counts(r), {'pairs': 2, 'species': 2, 'gbif': 0, 'wikipedia': 1, 'search': 1, 'none': 0, 'no_outline': 0}); self.assertEqual(pi.evidence_counts(r, only={'other'})['pairs'], 0)

    def test_unknown_pin_sources_are_counted_and_limited(self):   # #1662
        r = tree({'p': place()}); pi.stamp(r); x = pi.PlaceInputs(r); x.set_pin('p', 'unknown', 1, 2); x.commit(); old = pi.PIN_UNKNOWN_LIMIT
        try:
            pi.PIN_UNKNOWN_LIMIT = 0; self.assertTrue(any('recorded as `unknown`' in e for e in pi.PlaceInputs(r).check()[0]))
            pi.PIN_UNKNOWN_LIMIT = 1; self.assertFalse(any('recorded as `unknown`' in e for e in pi.PlaceInputs(r).check()[0]))
        finally: pi.PIN_UNKNOWN_LIMIT = old
        r = tree({'p': place()}); pi.stamp(r); x = pi.PlaceInputs(r); x.set_pin('p', 'inside its padus outline (a check, not a source)', 1, 2); x.commit()
        self.assertTrue(any('not a link we can follow' in e for e in pi.PlaceInputs(r).check()[0]))   # a check is not a source (#1793)
        x = pi.PlaceInputs(r); x.set_pin('p', 'https://example.org/record (the point lies inside)', 1, 2); x.commit(); self.assertFalse(any('not a link we can follow' in e for e in pi.PlaceInputs(r).check()[0]))

    def test_a_region_pin_is_its_own_source_and_limited(self):   # #1845
        r = tree({'p': place()}); pi.stamp(r); x = pi.PlaceInputs(r); x.set_pin('p', 'region', 1, 2); x.commit(); old = pi.PIN_REGION_LIMIT
        try:
            pi.PIN_REGION_LIMIT = 1; e = pi.PlaceInputs(r).check()[0]; self.assertFalse(any('not a link we can follow' in m or '`region`' in m for m in e))
            pi.PIN_REGION_LIMIT = 0; self.assertTrue(any('`region`' in m for m in pi.PlaceInputs(r).check()[0]))
        finally: pi.PIN_REGION_LIMIT = old

    def test_area_evidence_of_a_species_the_place_no_longer_has_is_pruned_when_records_are_written(self):   # #1519
        r = tree({'p': place()}); pi.stamp(r); x = pi.PlaceInputs(r); x.add_area('p', {'sa': 'search', 'old-slug': 'search'}); x.commit()
        pi.stamp(r); self.assertEqual(pi.PlaceInputs(r).recs['p']['area'], {'sa': 'search'})

    def test_gbif_evidence_needs_an_occurrence_id(self):   # #1456
        r = tree({'p': place()}); pi.stamp(r); import rows_test as RT; RT.put_tax(r, {'sa': {'rank': 'SPECIES', 'key': 5}})   # the row's own match (#1802)
        x = pi.PlaceInputs(r); x.add_area('p', {'sa': 'gbif:6:outline:123'}); x.commit(); self.assertTrue(any('own key' in e for e in pi.PlaceInputs(r).check()[0]))
        x = pi.PlaceInputs(r); x.add_area('p', {'sa': 'gbif:5:outline:123'}); x.commit(); self.assertEqual(pi.PlaceInputs(r).check()[0], [])
        RT.put_tax(r, {'sa': {'rank': 'SPECIES', 'key': 9}})   # renamed: the key moved to 9, a record under the old key 5 still counts only once the old key is on file (#1760)
        self.assertTrue(any('own key' in e for e in pi.PlaceInputs(r).check()[0]))
        json.dump({'sa': [5]}, open(os.path.join(r, 'data', 'species', 'taxonomy_renamed.json'), 'w')); self.assertEqual(pi.PlaceInputs(r).check()[0], [])
        x = pi.PlaceInputs(r); x.add_area('p', {'sa': 'gbif:5:outline:'}); x.commit(); self.assertTrue(any('evidence is not' in e for e in pi.PlaceInputs(r).check()[0]))

    def test_a_place_with_no_baseline_is_not_checked(self):
        r = tree({'p': place()}); x = pi.PlaceInputs(r); x.recs['p'] = {'web': pi.web_inputs(place()) | {'at': 'd'}}; x.commit()
        self.assertEqual(pi.PlaceInputs(r).check()[0], [])

    def test_order_does_not_matter_and_other_fields_do_not_count(self):
        a = place(); b = place(extra={'story': 'new words', 'name': 'x'}); b['nodes'].reverse()
        self.assertEqual(pi.web_inputs(a), pi.web_inputs(b))

    def test_record_for_no_place_and_missing_story_record(self):
        r = tree({'p': place({'story': 'A story.'})}); pi.stamp(r); x = pi.PlaceInputs(r); x.recs['gone'] = {'web': {}}; x.commit()
        errs, warns = pi.PlaceInputs(r).check(); self.assertTrue(any('gone' in e for e in errs)); self.assertTrue(any('story' in w for w in warns))
        x = pi.PlaceInputs(r); x.recs.pop('gone'); x.set_story('p', 'w', 'j', title='P'); x.commit()
        self.assertEqual(pi.PlaceInputs(r).check(), ([], []))
        st = pi.PlaceInputs(r).recs['p']['story']; self.assertEqual((st['writer'], st['judge']), ('w', 'j')); self.assertNotIn('research', st)   # no research text or hash is kept (#1301)
        x = pi.PlaceInputs(r); x.recs['p']['story'] = {'at': 'd', 'writer': 'w'}; x.commit(); self.assertTrue(any('incomplete' in e for e in pi.PlaceInputs(r).check()[0]))   # a record needs at, writer and judge
        x = pi.PlaceInputs(r); x.recs['p']['story'] = {'at': 'd', 'research': 'h', 'from': {'src': 'https://en.wikipedia.org/wiki/P', 'at': '2026-12-20'}}; x.commit(); self.assertEqual(pi.PlaceInputs(r).check()[0], [])   # the one older record with a hash stays valid

    def test_a_story_with_no_record_fails_once_over_the_limit(self):
        # P6 (a ratchet): the older stories without a record stay allowed up to the limit; one more fails the gate, and stamping one brings the count down
        r = tree({'p': place({'story': 'A story.'}), 'q': place({'story': 'Another.'})}); pi.stamp(r)
        old = pi.STORY_RECORD_LIMIT; old_src = pi.STORY_SOURCE_LIMIT; pi.STORY_SOURCE_LIMIT = 99   # this test is about the record, not the source page
        try:
            pi.STORY_RECORD_LIMIT = 2; errs, warns = pi.PlaceInputs(r).check(); self.assertEqual(errs, []); self.assertEqual(len(warns), 1)
            pi.STORY_RECORD_LIMIT = 1; errs, _ = pi.PlaceInputs(r).check(); self.assertEqual(len(errs), 1); self.assertIn('P6', errs[0]); self.assertIn('over the limit of 1', errs[0])
            x = pi.PlaceInputs(r); x.set_story('p', 'w', 'j'); x.commit(); self.assertEqual(pi.PlaceInputs(r).check()[0], [])
        finally: pi.STORY_RECORD_LIMIT = old; pi.STORY_SOURCE_LIMIT = old_src

    def test_a_story_source_is_the_wikipedia_page_and_a_day(self):
        # #1898: a story names the Wikipedia article it can be checked against; a record with only that still has no record of how it was made (P6)
        r = tree({'p': place({'story': 'A story.'})}); pi.stamp(r)
        x = pi.PlaceInputs(r); self.assertTrue(x.set_story_from('p', 'Indio Maíz Biological Reserve')); x.commit()
        st = pi.PlaceInputs(r).recs['p']['story']; self.assertEqual(set(st), {'from'}); self.assertTrue(st['from']['src'].startswith('https://en.wikipedia.org/wiki/Indio_Ma')); self.assertRegex(st['from']['at'], r'^\d{4}-\d{2}-\d{2}$')
        errs, warns = pi.PlaceInputs(r).check(); self.assertEqual(errs, []); self.assertTrue(any('how it was made' in w for w in warns))
        x = pi.PlaceInputs(r); x.set_story('p', 'w', 'j', title='Some Park'); x.commit()   # a new story gets both
        st = pi.PlaceInputs(r).recs['p']['story']; self.assertEqual((st['writer'], st['judge']), ('w', 'j')); self.assertIn('Some_Park', st['from']['src'])
        x = pi.PlaceInputs(r); x.recs['p']['story']['from'] = {'src': 'https://example.com/x', 'at': '2026-12-20'}; x.commit()
        self.assertTrue(any('story source' in e for e in pi.PlaceInputs(r).check()[0]))   # only a Wikipedia link with a day counts
        x = pi.PlaceInputs(r); self.assertFalse(x.set_story_from('p', None))   # no article: no invented source

    def test_a_story_source_keeps_the_revision_read_and_no_text(self):   # #1795: a pointer to the exact page version
        r = tree({'p': place({'story': 'A story.'})}); pi.stamp(r)
        x = pi.PlaceInputs(r); x.set_story('p', 'w', 'j', title='Some Park', rev=1234567); x.commit()
        f = pi.PlaceInputs(r).recs['p']['story']['from']; self.assertEqual(f['rev'], 1234567); self.assertEqual(set(f), {'src', 'at', 'rev'})
        self.assertEqual(pi.PlaceInputs(r).check()[0], [])
        x = pi.PlaceInputs(r); x.set_story_from('p', 'Some Park', rev='12'); self.assertNotIn('rev', x.recs['p']['story']['from'])   # not a number: not stored
        x.recs['p']['story']['from']['rev'] = 'abc'; x.commit(); self.assertTrue(any('story source' in e for e in pi.PlaceInputs(r).check()[0]))

    def test_a_story_with_no_source_fails_once_over_the_limit(self):
        r = tree({'p': place({'story': 'A story.'}), 'q': place({'story': 'Another.'})}); pi.stamp(r)
        x = pi.PlaceInputs(r); x.set_story('p', 'w', 'j'); x.set_story('q', 'w', 'j'); x.commit()
        old = pi.STORY_SOURCE_LIMIT
        try:
            pi.STORY_SOURCE_LIMIT = 2; self.assertEqual(pi.PlaceInputs(r).check()[0], [])
            pi.STORY_SOURCE_LIMIT = 1; errs, _ = pi.PlaceInputs(r).check(); self.assertEqual(len(errs), 1); self.assertIn('over the limit of 1', errs[0])
            x = pi.PlaceInputs(r); x.set_story_from('p', 'Park'); x.commit(); self.assertEqual(pi.PlaceInputs(r).check()[0], [])
        finally: pi.STORY_SOURCE_LIMIT = old

    def test_a_wikipedia_list_page_as_a_place_source_fails_once_over_the_limit(self):   # #1982
        r = tree({'p': place({'sources': [{'title': 'Wikipedia: List of Missouri state parks', 'url': 'https://en.wikipedia.org/wiki/List_of_Missouri_state_parks', 'at': '2026-12-20'}, {'title': 'Wikipedia: Hawn State Park', 'url': 'https://en.wikipedia.org/wiki/Hawn_State_Park', 'at': '2026-12-20'}]})}); pi.stamp(r)
        old = pi.PLACE_LIST_SOURCE_LIMIT
        try:
            pi.PLACE_LIST_SOURCE_LIMIT = 1; self.assertEqual([e for e in pi.PlaceInputs(r).check()[0] if 'list page' in e], [])
            pi.PLACE_LIST_SOURCE_LIMIT = 0; errs = [e for e in pi.PlaceInputs(r).check()[0] if 'list page' in e]; self.assertEqual(len(errs), 1); self.assertIn('over the limit of 0', errs[0])
        finally: pi.PLACE_LIST_SOURCE_LIMIT = old

    def test_a_source_entry_with_no_date_fails_once_over_the_limit(self):
        r = tree({'p': place({'sources': [{'title': 'T', 'url': 'https://example.org/'}, {'title': 'U', 'url': 'https://example.org/u', 'at': '2026-12-20'}]})}); pi.stamp(r)
        old = pi.PLACE_SOURCE_UNDATED_LIMIT
        try:
            pi.PLACE_SOURCE_UNDATED_LIMIT = 1; self.assertEqual([e for e in pi.PlaceInputs(r).check()[0] if 'no date' in e], [])
            pi.PLACE_SOURCE_UNDATED_LIMIT = 0; errs = [e for e in pi.PlaceInputs(r).check()[0] if 'no date' in e]; self.assertEqual(len(errs), 1); self.assertIn('over the limit of 0', errs[0])
        finally: pi.PLACE_SOURCE_UNDATED_LIMIT = old

    def test_a_main_park_with_no_story_and_no_summary_warns_once_over_the_limit(self):   # #1969
        r = tree({'p': place({'park': True})}); pi.stamp(r)
        old = pi.PARK_SUMMARY_LIMIT
        try:
            pi.PARK_SUMMARY_LIMIT = 1; self.assertEqual([w for w in pi.PlaceInputs(r).check()[1] if 'no summary' in w], [])
            pi.PARK_SUMMARY_LIMIT = 0; self.assertEqual(len([w for w in pi.PlaceInputs(r).check()[1] if 'no summary' in w]), 1)
        finally: pi.PARK_SUMMARY_LIMIT = old

    def test_a_place_that_is_gone_leaves_no_record(self):
        r = tree({'p': place(), 'q': place()}); pi.stamp(r); os.remove(os.path.join(r, 'data', 'places', 'q.json')); pi.stamp(r); self.assertEqual(sorted(pi.PlaceInputs(r).recs), ['p'])

    def test_one_file_per_place_and_only_changed_places_are_written(self):   # #1562: two branches that change different places never clash
        r = tree({'p': place(), 'q': place()}); pi.stamp(r); d = os.path.join(r, 'data', 'place_inputs')
        self.assertEqual(sorted(os.listdir(d)), ['p.json', 'q.json']); self.assertFalse(os.path.exists(os.path.join(r, 'data', 'place_inputs.json')))
        q = open(os.path.join(d, 'q.json')).read(); os.utime(os.path.join(d, 'q.json'), (1, 1))
        x = pi.PlaceInputs(r); x.add_area('p', {'sa': 'gbif'}); x.commit()
        self.assertEqual(json.load(open(os.path.join(d, 'p.json')))['area'], {'sa': 'gbif'}); self.assertEqual(os.stat(os.path.join(d, 'q.json')).st_mtime, 1); self.assertEqual(open(os.path.join(d, 'q.json')).read(), q)

    def test_split_moves_the_old_file_into_one_file_per_place(self):
        r = tree({'p': place()}); pi.stamp(r); recs = pi.PlaceInputs(r).recs
        import shutil; shutil.rmtree(os.path.join(r, 'data', 'place_inputs')); json.dump(recs, open(os.path.join(r, 'data', 'place_inputs.json'), 'w'))
        self.assertEqual(pi.split(r), 1); self.assertFalse(os.path.exists(os.path.join(r, 'data', 'place_inputs.json')))
        self.assertEqual(pi.PlaceInputs(r).recs, recs); self.assertEqual(pi.split(r), 0)

if __name__ == '__main__': unittest.main()

def test_a_source_that_says_inside_must_be_true():
    """#1928: a pin source that says the point lies inside the boundary is checked with the same inside test the writer uses; a point in a hole fails."""
    import json, os, sys, tempfile
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'lib'))
    import place_inputs as pi
    d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'outlines'))
    sq = [0, 0, 0, 4, 4, 4, 4, 0, 0, 0]; hole = [1, 1, 3, 1, 3, 3, 1, 3, 1, 1]   # the hole is wound the other way
    json.dump({'r': [sq, hole]}, open(os.path.join(d, 'data', 'outlines', 'a.json'), 'w')); json.dump({'r': [sq]}, open(os.path.join(d, 'data', 'outlines', 'b.json'), 'w'))
    said = 'https://x (the point lies inside the padus boundary recorded there)'
    pins = [('a', {'lat': 2, 'lon': 2, 'src': said}), ('b', {'lat': 2, 'lon': 2, 'src': said}), ('a2', {'lat': 2, 'lon': 2, 'src': 'https://x (the unit\'s point)'})]
    assert pi.false_inside(d, pins) == ['a']   # in the hole; a place with no outline file or no inside claim is left alone

