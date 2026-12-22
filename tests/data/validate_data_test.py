"""The data format check catches the mistakes it exists for, on a tiny throwaway tree."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'build'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import species_fixture as SF, journey_fixture as JF
from validate_data import check

def put(root, rel, obj):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    if isinstance(obj, bytes): open(p, 'wb').write(obj)
    else: json.dump(obj, open(p, 'w'))

SP = {'a b': {'latin': 'A b', 'name': 'AB', 'tl': 2, 'wiki': 'A b', 'desc': 'd', 'descFrom': {'rule': 'legacy'}, 'ic': 'x', 'sid': 'a-b', 'sk': 'taxon', 'about': 'A b is a plant.', 'aboutFrom': {'title': 'A b', 'rev': 1, 'at': '2026-12-19'}, 'nameFrom': {'src': 'wikipedia-title', 'at': '2026-12-20'}, 'tlFrom': {'rule': 'plant', 'at': '2026-12-20'}, 'tax': {'kingdom': 'Plantae', 'rank': 'SPECIES', 'key': 1, 'match': 'exact', 'conf': 99, 'gname': 'A b', 'src': 'gbif', 'at': '2026-12-17'}}}

def ready(r, sid='a-b'):
    """what a main species row needs besides its fields (#1600): a stored picture (its taxonomy match is the row's own `tax`, in SP, #1802)"""
    rec = os.path.join(r, 'photos/species-records', sid[:2], sid + '.json')
    if not os.path.exists(rec): SF.add(r, 'pic', sid, {'f': sid + '.webp', 'a': 'A', 'l': 'CC0', 'wiki': 'A b'})   # only when the test has not stored this species' picture itself
    pf = os.path.join(r, 'photos/species', sid + '.webp')
    if json.load(open(rec))['pic'].get('f') == sid + '.webp': os.makedirs(os.path.dirname(pf), exist_ok=True); open(pf, 'wb').write(b'x')

class DataFormat(unittest.TestCase):
    def test_a_species_sid_need_not_be_the_slug_of_its_name(self):   # an id is a uid (#1706)
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', {'a b': dict(SP['a b'], sid='a-b-2'), 'soil': {'name': 'Soil', 'tl': 0, 'ic': 'x', 'sid': 'soil-2', 'sk': 'resource', 'cat': 'rock'}}); put(r, 'data/places/p.json', {})
            errs, _ = check(r); text = '\n'.join(errs)
            self.assertEqual(sum('slug of its name' in e for e in errs), 0)   # neither row is reported for its id
    def test_former_names_committed_in_the_search_vocabulary_are_an_error(self):   # #2016: they live in each species row
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {})
            put(r, 'data/species/search_vocabulary.json', {'also_called': {}}); self.assertEqual(sum('former name' in e for e in check(r)[0]), 0)
            put(r, 'data/species/search_vocabulary.json', {'also_called': {'a-b': ['Old name']}}); self.assertEqual(sum('former name' in e for e in check(r)[0]), 1)
    def test_clean_tree_has_no_problems(self):
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {})
            put(r, 'data/journeys/links.json', {'order': ['p'], 'cross': [{'id': 'j', 'type': 'species', 'title': 'T', 'text': 'x', 'ends': [{'eco': 'p', 'node': 'n'}]}]})
            SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': 'Someone', 'l': 'CC BY 4.0', 'wiki': 'A b'}}); put(r, 'photos/species/f.webp', b'x')
            ready(r)
            self.assertEqual(check(r), ([], []))
    def test_a_combined_species_picture_list_is_an_error_once_the_pictures_are_records(self):   # #2017
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {}); put(r, 'data/journeys/links.json', {'order': ['p'], 'cross': []})
            put(r, 'photos/species_pictures.json', {}); self.assertTrue([e for e in check(r)[0] if 'must not exist' in e])

    def test_larger_and_tile_species_copies_are_checked(self):
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {})
            SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': 'S', 'l': 'CC BY 4.0', 'wiki': 'A b'}}); put(r, 'photos/species/f.webp', b'x')
            SF.put_list(r, 'large', {'a-b': 'f.webp'}); put(r, 'photos/species-lg/f.webp', b'x'); put(r, 'photos/species-lg/orphan.webp', b'x')
            SF.put_list(r, 'medium', {'a-b': 'f.webp'}); put(r, 'photos/species-md/f.webp', b'x'); put(r, 'photos/species-md/orphan2.webp', b'x')
            text = ' | '.join(check(r)[0])
            self.assertIn('species-lg/orphan.webp is not named by any species record', text); self.assertIn('species-md/orphan2.webp is not named by any species record', text); self.assertNotIn('is missing', text)
            os.remove(os.path.join(r, 'photos/species-lg/f.webp')); self.assertIn('f.webp but the file is missing', ' | '.join(check(r)[0]))
    def test_a_species_copy_of_another_file_than_its_picture_is_found(self):
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {})
            SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': 'S', 'l': 'CC0', 'wiki': 'A b'}}); put(r, 'photos/species/f.webp', b'x')
            SF.put_list(r, 'medium', {'a-b': 'g.webp'}); put(r, 'photos/species-md/g.webp', b'x')
            self.assertTrue([e for e in check(r)[0] if 'medium copy' in e and 'not the file of its picture' in e])
    def test_species_with_both_a_picture_and_a_miss_and_unknown_sids_are_found(self):
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {})
            miss = {'status': 'nophoto', 'checkedAt': '2026-11-15T12:00:00+00:00', 'expiresAt': '2027-05-14T12:00:00+00:00', 'attempts': 1}
            SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': 'S', 'l': 'CC0', 'wiki': 'A b'}, 'zz': {'f': 'f.webp', 'a': 'S', 'l': 'CC0'}}); put(r, 'photos/species/f.webp', b'x')
            put(r, 'photos/species_missing.json', {'a-b': miss, 'yy': miss}); put(r, 'photos/species_tried.json', {'xx': {'commons': '2026-11-15'}})
            text = ' | '.join(check(r)[0])
            self.assertIn('a-b: has a picture and is also in species_missing.json', text)
            for sid, f in (('zz', 'species-records (picture)'), ('yy', 'species_missing.json'), ('xx', 'species_tried.json')): self.assertIn("photos/%s: '%s' is not a species row" % (f, sid), text)
    def test_a_species_cc_by_picture_with_no_author_fails_and_so_does_a_dirty_author(self):
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {}); put(r, 'photos/species/f.webp', b'x')
            for lic in ('CC BY 4.0', 'CC BY-SA 3.0'):
                SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': 'Unknown author', 'l': lic, 'wiki': 'A b'}}); self.assertTrue([e for e in check(r)[0] if 'no named author' in e])
            SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': 'Unknown author', 'l': 'CC0', 'wiki': 'A b'}}); self.assertTrue([e for e in check(r)[0] if 'no named author' in e])   # every licence needs a named author (owner, 25 Nov, #887)
            SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': 'Beeblebrox (talk) 06:06, 13 January 2009 (UTC)', 'l': 'CC BY 4.0', 'wiki': 'A b'}})
            errs, warns = check(r); self.assertTrue([e for e in errs if 'species-records' in e and 'need cleaning' in e]); self.assertEqual([w for w in warns if 'need cleaning' in w], [])   # an error since the 15 Nov cleanauthors data (#964)
    def test_a_stray_non_webp_file_in_a_species_folder_is_found(self):
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {}); put(r, 'photos/species/x.jpg', b'x')
            self.assertTrue([e for e in check(r)[0] if 'x.jpg is not a .webp' in e])
    def test_larger_place_pictures_are_checked_the_same_way_when_the_list_is_keyed_by_place_id(self):   # the new shape (#887): key = place id, the title in `wiki`
        with tempfile.TemporaryDirectory() as r:
            put(r, 'photos/places/places.json', {'okpark': {'f': 'okpark.jpg', 'wiki': 'Park', 'a': 'Someone', 'l': 'CC BY 4.0'}}); put(r, 'photos/places_large.json', {'okpark': 'okpark.webp'}); put(r, 'photos/places-lg/okpark.webp', b'x')
            self.assertEqual([e for e in check(r)[0] if 'larger place' in e or 'places-lg' in e], [])
            put(r, 'photos/places-lg/stray.webp', b'x'); self.assertTrue([e for e in check(r)[0] if 'stray.webp is not named by any place record' in e])
            os.remove(os.path.join(r, 'photos/places-lg/stray.webp')); put(r, 'photos/places/okpark.jpg', b'x'); put(r, 'photos/places/places.json', {})   # the picture is gone, its larger copy is not: the Arrowhead case
            self.assertTrue([e for e in check(r)[0] if 'larger copy but no stored picture' in e])
    def test_a_stored_place_picture_with_no_author_is_found(self):   # CC BY needs a named author (#887)
        with tempfile.TemporaryDirectory() as r:
            put(r, 'photos/places/places.json', {'okpark': {'f': 'okpark.jpg', 'a': 'Unknown author', 'l': 'CC BY-SA 4.0'}}); put(r, 'photos/places/okpark.jpg', b'x')
            self.assertTrue([e for e in check(r)[0] if 'no named author' in e])
            put(r, 'photos/places/places.json', {'okpark': {'f': 'okpark.jpg', 'a': 'Unknown author', 'l': 'CC0'}})
            self.assertTrue([e for e in check(r)[0] if 'okpark' in e and 'no named author' in e])   # every licence needs a named author (owner, 25 Nov, #887)
    def test_a_stored_place_author_that_needs_cleaning_is_an_error(self):   # an email, a talk stamp, a web address or an uploader sentence is not the stored form (lib/author_clean.py)
        import validate_data
        self.assertTrue(validate_data.DIRTY_AUTHOR_IS_ERROR)
        with tempfile.TemporaryDirectory() as r:
            put(r, 'photos/places/places.json', {'okpark': {'f': 'okpark.jpg', 'a': 'Beeblebrox (talk) 06:06, 13 January 2009 (UTC)', 'l': 'CC BY 4.0'}}); put(r, 'photos/places/okpark.jpg', b'x')
            errs, warns = check(r); self.assertTrue([e for e in errs if 'need cleaning' in e and 'okpark' in e]); self.assertEqual([w for w in warns if 'need cleaning' in w], [])
            put(r, 'photos/places/places.json', {'okpark': {'f': 'okpark.jpg', 'a': 'Beeblebrox', 'l': 'CC BY 4.0'}})
            self.assertEqual([e for e in check(r)[0] if 'need cleaning' in e], [])
    def test_species_pictures_by_species_id_are_checked_by_their_writer(self):   # the new shape (#934): files, rows, copies, authors agree
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', dict(SP, **{'c d': dict(SP['a b'], latin='C d', sid='c-d', wiki='C d')})); put(r, 'data/places/p.json', {})
            put(r, 'data/journeys/links.json', {'order': ['p'], 'cross': [{'id': 'j', 'type': 'species', 'title': 'T', 'text': 'x', 'ends': [{'eco': 'p', 'node': 'n'}]}]})
            SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': 'Someone', 'l': 'CC BY 4.0', 'wiki': 'A b'}}); put(r, 'photos/species/f.webp', b'x')
            ready(r); ready(r, 'c-d')
            self.assertEqual(check(r), ([], []))
            SF.put_list(r, 'large', {'a-b': 'f.webp'}); self.assertTrue([e for e in check(r)[0] if 'large copy' in e and 'missing' in e])
            put(r, 'photos/species-lg/f.webp', b'x'); put(r, 'photos/species/stray.webp', b'x')
            self.assertEqual([e for e in check(r)[0] if 'large' in e], []); self.assertTrue([e for e in check(r)[0] if 'stray.webp' in e])
            SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': '', 'l': 'CC BY 4.0', 'wiki': 'A b'}})
            self.assertTrue([e for e in check(r)[0] if 'no named author' in e])
            SF.put_list(r, 'pic', {'a-b': {'f': 'f.webp', 'a': 'Someone', 'l': 'CC BY 4.0', 'wiki': 'A b'}})
            put(r, 'photos/species_missing.json', {'c-d': {'status': 'nophoto', 'checkedAt': '2026-11-15T12:00:00+00:00', 'expiresAt': '2027-05-14T12:00:00+00:00', 'attempts': 1}})   # a miss by species id is a record, not a word
            self.assertEqual([e for e in check(r)[0] if 'species_missing' in e], [])
            put(r, 'photos/species_missing.json', {'c-d': 'nophoto'}); self.assertTrue([e for e in check(r)[0] if 'species_missing' in e])
    def test_journey_pictures_by_journey_id_are_checked_by_their_writer_and_absent_files_change_nothing(self):   # phase 2 of the journey pictures (#945)
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {})
            put(r, 'data/journeys/links.json', {'order': ['p'], 'cross': [{'id': 'j', 'type': 'species', 'title': 'T', 'text': 'x', 'ends': [{'eco': 'p', 'node': 'n'}]}]})
            self.assertEqual([e for e in check(r)[0] if 'journey' in e.lower() and 'picture' in e.lower()], [])   # no photos/journey-records: nothing to check
            JF.put_journeys(r, {'j': {'f': 'j.webp', 'a': 'Someone', 'l': 'CC BY 4.0', 'wiki': 'T'}}); put(r, 'photos/journeys/j.webp', b'x')
            self.assertEqual([e for e in check(r)[0] if 'journey' in e], [])
            put(r, 'photos/journeys/stray.webp', b'x'); JF.put_journeys(r, {'j': {'f': 'j.webp', 'a': 'Someone', 'l': 'CC BY 4.0'}, 'zz': {'f': 'zz.webp', 'a': 'S', 'l': 'CC0'}})
            text = ' | '.join(check(r)[0])
            self.assertIn('stray.webp is not listed', text); self.assertIn('zz is not a journey id', text); self.assertIn('zz.webp is missing', text)
            JF.put_journeys(r, {'j': {'f': 'j.webp', 'a': '', 'l': 'CC BY 4.0'}}); self.assertIn('no named author', ' | '.join(check(r)[0]))
    def test_a_food_web_node_naming_a_species_row_that_is_not_there_is_found(self):   # #973 phase 4
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP)
            put(r, 'data/places/p.json', {'nodes': [{'id': 'n1', 'sp': 'a-b', 'xh': 0.5}]})
            self.assertEqual([e for e in check(r)[0] if 'names species id' in e], [])
            put(r, 'data/places/p.json', {'nodes': [{'id': 'n1', 'sp': 'a-b', 'xh': 0.5}, {'id': 'n2', 'sp': 'gone', 'xh': 0.5}]})
            self.assertEqual(len([e for e in check(r)[0] if "node 'n2' names species id 'gone'" in e]), 1)
    def test_problems_are_found(self):
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', {'x': {'latin': 'Y y', 'name': 'n', 'tl': '2', 'wiki': 'w', 'desc': 'd', 'descFrom': {'rule': 'legacy'}}})
            put(r, 'data/places/p.json', {})
            put(r, 'data/journeys/links.json', {'order': ['p', 'p', 'gone'], 'cross': [{'id': 'j', 'type': 'species', 'title': 'T', 'text': 'x', 'ends': [{'eco': 'zz'}]}]})
            put(r, 'data/outlines/stray.json', {})
            SF.put_list(r, 'pic', {'zz': {'f': 'missing.webp', 'a': '', 'l': 'CC BY 4.0'}}); put(r, 'photos/species/orphan.webp', b'x')
            errs, warns = check(r); text = ' | '.join(errs + warns)
            for want in ("'ic' is a required property", 'own sid', "'sk' is a required property", "'2' is not of type 'integer'", 'duplicates', "'gone' has no file", "'zz' has no file", 'stray.json has no place', 'missing.webp but the file is missing', 'no named author', 'orphan.webp is not named by any species record', "'zz' is not a species row"):
                self.assertIn(want, text)

class PageIdentity(unittest.TestCase):
    def test_a_page_held_twice_or_by_a_place_is_over_the_limit_only_beyond_the_limits(self):   # I3, I4 (docs/NODE-IDENTITY.md)
        import validate_data as v
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data/places'))
        json.dump({'id': 'x', 'name': 'Lake Tana', 'imgwiki': 'Lake Tana'}, open(os.path.join(d, 'data/places/x.json'), 'w'))
        sp = {'a': {'sid': 'a', 'wiki': 'Rain'}, 'b': {'sid': 'b', 'wiki': 'rain'}, 'c': {'sid': 'c', 'wiki': 'Lake_Tana'}}
        old = (v.PAGE_SHARED_LIMIT, v.PAGE_PLACE_LIMIT)
        try:
            v.PAGE_SHARED_LIMIT = v.PAGE_PLACE_LIMIT = 1; self.assertEqual(v.page_errors(d, sp), [])
            v.PAGE_SHARED_LIMIT = v.PAGE_PLACE_LIMIT = 0; self.assertEqual(len(v.page_errors(d, sp)), 2)
        finally: v.PAGE_SHARED_LIMIT, v.PAGE_PLACE_LIMIT = old

class PlacePictureIsNotItsArticle(unittest.TestCase):
    def test_a_row_on_the_page_a_place_takes_its_picture_from_is_not_a_place_article(self):   # I4: the place's name only
        import validate_data as v
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data/places'))
        json.dump({'id': 'x', 'name': 'Issyk-Kul Biosphere Reserve', 'imgwiki': 'Issyk-Kul'}, open(os.path.join(d, 'data/places/x.json'), 'w'))
        old = v.PAGE_PLACE_LIMIT
        try:
            v.PAGE_PLACE_LIMIT = 0
            self.assertEqual(v.page_errors(d, {'a': {'sid': 'a', 'wiki': 'Issyk-Kul'}}), [])
            self.assertEqual(len(v.page_errors(d, {'a': {'sid': 'a', 'wiki': 'Issyk-Kul Biosphere Reserve'}})), 1)
        finally: v.PAGE_PLACE_LIMIT = old

class PlaceRules(unittest.TestCase):
    """P1 the id is the file name; P3 no two places are the same place (the same rules lib/places.py refuses at add)."""
    def tree(self, places):
        import validate_data as v
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data/places'))
        for f, e in places.items(): json.dump(e, open(os.path.join(d, 'data/places/%s.json' % f), 'w'))
        return v, d

    def test_a_link_the_taxonomy_shows_cannot_be_right_fails(self):
        v, d = self.tree({'a': {'id': 'a', 'name': 'Alpha Park', 'lat': 1, 'lon': 1, 'nodes': [{'id': 'rose', 'sp': 'rosa'}, {'id': 'dolphin', 'sp': 'tursiops'}, {'id': 'fish', 'sp': 'clupea'}], 'raw': [['rose', 'dolphin'], ['fish', 'dolphin']]}})
        os.makedirs(os.path.join(d, 'data/species'))
        import rows_test as RT; RT.put_tax(d, {'rosa': {'kingdom': 'Plantae'}, 'tursiops': {'order': 'Cetacea', 'kingdom': 'Animalia'}, 'clupea': {'kingdom': 'Animalia'}})
        out = v.implausible_links(d); self.assertEqual(len(out), 1); self.assertIn('a: rose -> dolphin', out[0])

    def test_a_main_place_missing_a_base_node_is_counted_and_a_specific_soil_counts(self):   # N7 (#1544)
        base = [{'id': 'sun', 'sp': 'sunlight'}, {'id': 'rain', 'sp': 'rainfall'}, {'id': 'soil', 'sp': 'soil-and-nutrients'}, {'id': 'decomp', 'sp': 'decomposer-community'}]
        v, d = self.tree({'a': {'id': 'a', 'nodes': base}, 'b': {'id': 'b', 'nodes': [n for n in base if n['id'] != 'rain']}, 'c': {'id': 'c', 'nodes': [dict(base[2], sp='thin-alpine-soil')] + [n for n in base if n['id'] != 'soil']},
                          'd': {'id': 'd', 'stage': 'pilot', 'nodes': base[:1]}, 'e': {'id': 'e'}})
        self.assertEqual(v.base_node_gaps(d), [('b', ['rainfall'])])   # a pilot place and one with no nodes are not counted

    def test_a_place_whose_id_is_not_its_file_name_fails(self):
        v, d = self.tree({'a': {'id': 'b', 'name': 'Alpha Park', 'lat': 1, 'lon': 1}})
        self.assertEqual(len(v.place_errors(d)), 1); self.assertIn('id', v.place_errors(d)[0])

    def test_two_places_that_are_one_place_are_counted_and_over_the_limit_fail(self):
        v, d = self.tree({'a': {'id': 'a', 'name': 'Cutler Bend State Park', 'lat': 40.0, 'lon': -90.0}, 'b': {'id': 'b', 'name': 'Cutler Bend Reservoir', 'lat': 40.01, 'lon': -90.01},
                          'c': {'id': 'c', 'name': 'Cutler Bend State Park', 'lat': 30.0, 'lon': -80.0}})
        self.assertEqual(v.place_pairs(d), [('a', 'b')])   # the same name far away is another place
        old = v.PLACE_DUPLICATE_LIMIT
        try:
            v.PLACE_DUPLICATE_LIMIT = 0; self.assertEqual(len(v.place_errors(d)), 1)
            v.PLACE_DUPLICATE_LIMIT = 1; self.assertEqual(v.place_errors(d), [])
        finally: v.PLACE_DUPLICATE_LIMIT = old

    def test_a_thin_pilot_place_is_missing_data_and_not_counted_but_a_pilot_place_with_a_link_with_no_record_is(self):
        thin = {'id': 'a', 'name': 'Alpha Park', 'lat': 1, 'lon': 1, 'stage': 'pilot', 'nodes': [{'id': 'n%d' % i, 'tl': 2} for i in range(3)], 'raw': [['n0', 'n1']], 'ev': {'n0>n1': ['g', 'x', 'y']}}
        v, d = self.tree({'a': thin, 'b': dict(thin, id='b', name='Beta Park', lat=50, lon=50, ev={}), 'c': dict(thin, id='c', name='Gamma Park', lat=80, lon=80, stage='main')})
        self.assertEqual([i for i, _ in v.place_admission(d)], ['b', 'c'])   # a: pilot, short, every link sourced (allowed); b: pilot with a link that has no record (bad data); c: main and short

    def test_any_place_pilot_included_that_misses_the_admission_rules_is_counted_and_over_the_limit_fails_p7(self):
        thin = {'id': 'a', 'name': 'Alpha Park', 'lat': 1, 'lon': 1, 'nodes': [{'id': 'n%d' % i, 'tl': 2} for i in range(3)], 'raw': [['n0', 'n1']], 'ev': {}}
        v, d = self.tree({'a': thin, 'b': dict(thin, id='b', name='Beta Park', lat=50, lon=50, stage='pilot')})   # a pilot place is counted too (owner 6 Dec: the rules are for all places)
        self.assertEqual([i for i, _ in v.place_admission(d)], ['a', 'b'])
        old, old_u = v.PLACE_ADMISSION_LIMIT, v.PLACE_UNSOURCED_LIMIT
        try:
            v.PLACE_ADMISSION_LIMIT = 0; self.assertTrue(any('miss the floors' in e for e in v.place_errors(d)))
            v.PLACE_ADMISSION_LIMIT = 2; v.PLACE_UNSOURCED_LIMIT = 2; self.assertEqual([e for e in v.place_errors(d) if 'P7' in e], [])
            v.PLACE_UNSOURCED_LIMIT = 0; self.assertTrue(any('no record' in e and 'place rule 2' in e for e in v.place_errors(d)))   # place rule 2 on its own: both thin places have a link with no evidence
        finally: v.PLACE_ADMISSION_LIMIT, v.PLACE_UNSOURCED_LIMIT = old, old_u

    def test_a_place_id_with_capitals_or_a_dash_fails_p2(self):
        v, d = self.tree({'Bad-Id': {'id': 'Bad-Id', 'name': 'Alpha Park', 'lat': 1, 'lon': 1}, 'ok1': {'id': 'ok1', 'name': 'Beta Park', 'lat': 50, 'lon': 50}})
        errs = v.place_errors(d); self.assertEqual(len(errs), 1); self.assertIn('P2', errs[0])

    def test_node_orphan_limit_exists_and_is_not_raised_n6(self):
        import validate_data as v
        self.assertLessEqual(v.NODE_ORPHAN_LIMIT, 1)   # 1 Dec: lake-titicaca; a pull request may lower it, never raise it

    def test_an_empty_validate_run_fails_q2(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'places'))
        for n in ('build', 'lib', 'src'): os.symlink(os.path.join(root, n), os.path.join(d, n))
        os.symlink(os.path.join(root, 'data', 'geo'), os.path.join(d, 'data', 'geo'))
        r = subprocess.run([sys.executable, os.path.join(d, 'build', 'validate.py')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1); self.assertIn('no place files', r.stdout)   # no arguments and no places: a run that checked nothing is not a pass

    def test_filler_words_alone_do_not_make_two_places_one(self):
        v, d = self.tree({'a': {'id': 'a', 'name': 'Fort Alpha State Park', 'lat': 40.0, 'lon': -90.0}, 'b': {'id': 'b', 'name': 'Fort Beta State Park', 'lat': 40.01, 'lon': -90.0}})
        self.assertEqual(v.place_pairs(d), [])

    def test_the_data_in_the_repository_is_within_the_limits(self):
        import validate_data as v
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
        self.assertEqual(v.place_errors(root), [])

class UnusedRows(unittest.TestCase):
    def test_r10_a_row_no_place_uses_fails_the_gate(self):
        import validate_data as v
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data/places'))
        json.dump({'id': 'x', 'nodes': [{'id': 'n', 'sp': 'a'}]}, open(os.path.join(d, 'data/places/x.json'), 'w'))
        self.assertEqual(v.unused_row_errors(d, {'a': {'sid': 'a'}}), [])
        errs = v.unused_row_errors(d, {'a': {'sid': 'a'}, 'lonely': {'sid': 'lonely'}})
        self.assertEqual(len(errs), 1); self.assertIn('lonely', errs[0])
        self.assertEqual(v.unused_row_errors(tempfile.mkdtemp(), {'a': {'sid': 'a'}}), [])   # a tree with no places judges nothing

    def test_a_new_row_may_wait_14_days_for_a_place_and_not_longer(self):
        import datetime, validate_data as v
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data/places'))
        json.dump({'id': 'x', 'nodes': [{'id': 'n', 'sp': 'a'}]}, open(os.path.join(d, 'data/places/x.json'), 'w'))
        today = datetime.date(2026, 11, 30)
        sp = {'a': {'sid': 'a'}, 'fresh': {'sid': 'fresh', 'at': '2026-11-20'}, 'edge': {'sid': 'edge', 'at': '2026-11-16'}, 'old': {'sid': 'old', 'at': '2026-11-15'}, 'noat': {'sid': 'noat'}}
        over, wait = v.unused_rows(d, sp, today)
        self.assertEqual(wait, ['edge', 'fresh']); self.assertEqual(over, ['noat', 'old'])
        self.assertEqual(len(v.unused_row_errors(d, sp, today)), 1)

    def test_a_pilot_row_may_be_used_by_no_place_but_a_main_place_may_not_use_one(self):   # owner 12 Dec (#1443)
        import datetime, validate_data as v
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data/places'))
        json.dump({'id': 'x', 'nodes': [{'id': 'n', 'sp': 'a'}]}, open(os.path.join(d, 'data/places/x.json'), 'w'))
        sp = {'a': {'sid': 'a'}, 'lonely': {'sid': 'lonely', 'stage': 'pilot', 'at': '2020-01-01'}}
        self.assertEqual(v.unused_row_errors(d, sp, datetime.date(2026, 12, 12)), [])   # an unused pilot row is not overdue
        self.assertEqual(v.pilot_row_errors(d, sp), [])
        json.dump({'id': 'y', 'nodes': [{'id': 'n', 'sp': 'lonely'}]}, open(os.path.join(d, 'data/places/y.json'), 'w'))
        self.assertIn('place y is on main', ' '.join(v.pilot_row_errors(d, sp)))
        json.dump({'id': 'y', 'stage': 'pilot', 'nodes': [{'id': 'n', 'sp': 'lonely'}]}, open(os.path.join(d, 'data/places/y.json'), 'w'))
        self.assertEqual(v.pilot_row_errors(d, sp), [])   # a pilot place may use it

class MainRows(unittest.TestCase):   # owner 13 Dec, #1600: every row that is not pilot meets the main criteria (Rows.main_problems), and a pilot row may miss them
    def test_a_main_row_missing_a_main_step_is_an_error_and_a_pilot_row_is_not(self):
        import validate_data as v
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'jobs')); import rows_test as RT
        d = tempfile.mkdtemp(); RT.build(d)
        RT.w(d, 'data/species/rows/ss/ss00-x.json', RT.row('ss00-x', 'Species 0', 'Species page 0', latin='Specius n0', tl=1), indent=1)
        SF.put_list(d, 'pic', {'ss00-x': {'file': 'x', 'author': 'A'}}); RT.put_tax(d, {'ss00-x': {'key': 1, 'rank': 'SPECIES'}})
        import species; sp = species.table(d)
        self.assertEqual(v.main_row_errors(d, {'ss00-x': sp['ss00-x']}), [])
        RT.w(d, 'data/species/rows/ss/ss00-x.json', RT.row('ss00-x', 'Species 0', 'Species page 0', latin='Specius n0', tl=1), indent=1); sp = species.table(d)   # the row without its match
        self.assertIn('row ss00-x (Species 0) is on main but misses: no taxonomy', ' '.join(v.main_row_errors(d, {'ss00-x': sp['ss00-x']})))
        self.assertEqual(v.main_row_errors(d, {'ss00-x': dict(sp['ss00-x'], stage='pilot')}), [])   # a pilot row may miss it
        RT.w(d, 'data/species/rows/ss/ss00-x.json', {k: v for k, v in RT.row('ss00-x', 'Species 0', 'Species page 0', latin='Specius n0', tl=1).items() if k != 'about'}, indent=1); RT.put_tax(d, {'ss00-x': {'key': 1}})
        self.assertIn('no summary', ' '.join(v.main_row_errors(d, species.table(d))))

class IdentityRule(unittest.TestCase):   # owner 17 Dec, #1738: a species row's Latin name is the accepted name of its GBIF match
    def test_gbif_name_cuts_the_author_by_rank_and_ignores_higher_rank_matches(self):
        import validate_data as v
        g = v.gbif_name
        self.assertEqual(g({'rank': 'SPECIES', 'match': 'exact', 'gname': 'Sturnira tildae de la Torre, 1959'}), 'sturnira tildae')
        self.assertEqual(g({'rank': 'SPECIES', 'match': 'exact', 'gname': 'Helianthus \u00d7 laetiflorus Pers.'}), 'helianthus laetiflorus')
        self.assertEqual(g({'rank': 'SUBSPECIES', 'match': 'exact', 'gname': 'Ursus arctos lasiotus Gray, 1867'}), 'ursus arctos lasiotus')
        self.assertIsNone(g({'rank': 'GENUS', 'match': 'higher-rank', 'gname': 'Giraffa Brisson, 1762'}))   # GBIF matched only the genus of a subspecies row
        self.assertIsNone(g({'rank': 'SPECIES', 'match': 'exact', 'gname': 'Artemisia spec Linnaeus, 1753'}))
        self.assertIsNone(g(None))

    def test_a_row_whose_latin_name_is_not_the_accepted_name_is_an_error_beyond_the_limit(self):
        import validate_data as v
        d = tempfile.mkdtemp()
        tx = {'a': {'rank': 'SPECIES', 'match': 'fuzzy', 'gname': 'Gyps rueppellii (A.E.Brehm, 1852)'}, 'b': {'rank': 'SPECIES', 'match': 'exact', 'gname': 'Canis lupus Linnaeus'}}
        sp = {'a': {'sk': 'taxon', 'latin': 'Gyps rueppelli', 'name': 'Vulture', 'tax': tx['a']}, 'b': {'sk': 'taxon', 'latin': 'Canis lupus', 'name': 'Wolf', 'tax': tx['b']}, 'c': {'sk': 'group', 'latin': 'Termitoidae'}}
        old = v.IDENTITY_LIMIT
        try:
            v.IDENTITY_LIMIT = 0; out = v.identity_errors(d, sp)
            self.assertEqual(len(out), 1); self.assertIn("'Gyps rueppelli' but GBIF accepts 'Gyps rueppellii'", out[0])
            v.IDENTITY_LIMIT = 1; self.assertEqual(v.identity_errors(d, sp), [])
        finally: v.IDENTITY_LIMIT = old

class JourneyEnds(unittest.TestCase):
    def test_a_journey_may_not_end_at_a_local_place(self):
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/species/species.json', SP); put(r, 'data/places/p.json', {'level': 'local'}); put(r, 'data/places/q.json', {})
            put(r, 'data/journeys/links.json', {'order': ['p'], 'cross': [{'id': 'j', 'type': 'species', 'title': 'T', 'text': 'x', 'ends': [{'eco': 'p', 'node': 'n'}, {'eco': 'q', 'node': 'n'}]}]})
            errs, _ = check(r); text = ' | '.join(errs)
            self.assertIn("journey 'j': place 'p' is local", text); self.assertNotIn("place 'q' is local", text)

class SchemasAndCrossFileRules(unittest.TestCase):
    """The schema files (build/schemas/) and the rules that look across files (#255)."""
    def tree(self, r):
        put(r, 'data/places/p.json', {}); put(r, 'data/order/0000-main.json', ['p'])
        put(r, 'data/species/rows/a-/a-b.json', SP['a b'])
    def test_clean_rows_layout(self):
        with tempfile.TemporaryDirectory() as r:
            ready(r)
            self.tree(r); self.assertEqual(check(r), ([], []))
    def test_species_row_problems(self):
        with tempfile.TemporaryDirectory() as r:
            self.tree(r)
            put(r, 'data/species/rows/zz/a-b.json', {**SP['a b'], 'sid': 'a-b', 'name': 'AB again'})   # wrong folder, same table key as ab/a-b.json
            put(r, 'data/species/rows/c-/c-d.json', {**SP['a b'], 'latin': 'C d', 'sid': 'c-d', 'sk': 'taxon', 'at': 'yesterday', 'extra': 1, 'cat': 'rock'})
            errs, _ = check(r); text = ' | '.join(errs)
            for want in ('belongs in a-/a-b.json', 'same table key', "'yesterday' does not match", "Additional properties are not allowed ('extra'", "'rock' is not one of"):
                self.assertIn(want, text)
    def test_outline_problems(self):
        with tempfile.TemporaryDirectory() as r:
            self.tree(r)
            put(r, 'data/outlines/p.json', {'n': 'P', 'r': [[0, 0, 1, 1, 2, 2, 3], [0, 0, 1, 1, 2, 95]], 's': 'google'})
            put(r, 'data/outlines/stray.json', {'n': 'S', 'r': [[0, 0, 1, 1, 2, 2]]})
            errs, _ = check(r); text = ' | '.join(errs)
            for want in ('ring 0 has an odd number', 'ring 1 has a point outside', "'google' is not one of", 'outline stray.json has no place'):
                self.assertIn(want, text)
    def test_job_written_lists(self):
        with tempfile.TemporaryDirectory() as r:
            self.tree(r)
            put(r, 'jobs/names.json', {'A b': None, 'C d': 'Cee', 'E f': 7})
            put(r, 'photos/species_missing.json', {'a-b': {'status': 'gone', 'checkedAt': '2026-01-01T00:00:00', 'expiresAt': '2026-02-01T00:00:00', 'attempts': 1}})
            put(r, 'photos/places/missing.json', {'Old': 'nophoto', 'New': {'status': 'nophoto', 'checkedAt': '2026-01-02T00:00:00', 'expiresAt': '2026-01-01T00:00:00', 'attempts': 0}})
            errs, warns = check(r); text = ' | '.join(errs); wtext = ' | '.join(warns)
            for want in ("7 is not of type", "'gone' is not one of", "0 is less than the minimum", 'expiresAt is not after checkedAt'):
                self.assertIn(want, text)
            self.assertIn('1 old-format record', wtext)
    def test_geo_files(self):
        with tempfile.TemporaryDirectory() as r:
            self.tree(r)
            sq = {'type': 'Polygon', 'coordinates': [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
            put(r, 'data/geo/geo.json', {'countries': [{'id': '001', 'name': 'A', 'cont': 'X', 'g': sq}, {'id': '001', 'name': 'B', 'cont': 'X', 'g': sq},
                                                      {'id': 'undefined', 'name': 'C', 'cont': 'X', 'g': sq}, {'id': 'undefined', 'name': 'D', 'cont': 'X', 'g': sq}],
                                         'states': [{'id': '01', 'name': 'S', 'g': {'type': 'Point', 'coordinates': [0, 0]}}]})
            put(r, 'data/geo/land.json', {'type': 'Polygon', 'coordinates': []})
            errs, warns = check(r); text = ' | '.join(errs)
            for want in ("id '001' is repeated", "'Point' is not one of", "'MultiPolygon' was expected"):
                self.assertIn(want, text)
            self.assertIn("'undefined' is repeated", text); self.assertIn("should not be valid under", text)
    def test_journey_files_and_config(self):
        with tempfile.TemporaryDirectory() as r:
            self.tree(r)
            put(r, 'data/journeys/config.json', {'couple': 'half'})
            put(r, 'data/journeys/f.json', {'pos': 0, 'id': 'f', 'type': 'flow', 'title': 'F', 'text': 't', 'to': {'eco': 'p', 'node': 'n'}})
            errs, _ = check(r); text = ' | '.join(errs)
            for want in ("'from' is a required property", "'half' is not of type 'number'"):
                self.assertIn(want, text)
    def shared_tree(self, r):
        put(r, 'data/places/a.json', {'imgwiki': 'Same'}); put(r, 'data/places/b.json', {'imgwiki': 'Same'})
        put(r, 'data/places/c.json', {'imgwiki': 'Own'}); put(r, 'data/places/d.json', {})
    def test_shared_imgwiki_is_an_error(self):
        import validate_data
        self.assertTrue(validate_data.SHARED_IMGWIKI_IS_ERROR)
        with tempfile.TemporaryDirectory() as r:
            self.shared_tree(r); errs, warns = check(r)
            e = [x for x in errs if 'imgwiki' in x]
            self.assertEqual(len(e), 1); self.assertIn('1 imgwiki title(s) shared by 2 places', e[0]); self.assertIn('Same (a, b)', e[0]); self.assertNotIn('Own', e[0])
            self.assertEqual([x for x in warns if 'imgwiki' in x], [])
    def test_unique_imgwiki_is_silent(self):
        with tempfile.TemporaryDirectory() as r:
            put(r, 'data/places/a.json', {'imgwiki': 'A'}); put(r, 'data/places/b.json', {'imgwiki': 'B'})
            self.assertEqual([x for x in check(r)[1] if 'imgwiki' in x], [])

class ObligateScavenger(unittest.TestCase):
    """D6: a link whose consumer is an obligate scavenger must be scavenged; the number of eaten ones may not grow past the limit."""
    def tree(self, r, link):
        sp = {'cathartes aura': {'latin': 'Cathartes aura', 'name': 'Turkey Vulture', 'tl': 3, 'wiki': 'Cathartes aura', 'desc': 'd', 'descFrom': {'rule': 'legacy'}, 'ic': 'x', 'sid': 'cathartes-aura', 'sk': 'taxon'},
              'odocoileus virginianus': {'latin': 'Odocoileus virginianus', 'name': 'Deer', 'tl': 2, 'wiki': 'Odocoileus virginianus', 'desc': 'd', 'descFrom': {'rule': 'legacy'}, 'ic': 'x', 'sid': 'odocoileus-virginianus', 'sk': 'taxon'}}
        sp['cathartes aura']['tax'] = {'family': 'Cathartidae', 'gname': 'Cathartes aura (Linnaeus, 1758)', 'class': 'Aves', 'order': 'Cathartiformes', 'kingdom': 'Animalia', 'phylum': 'Chordata', 'rank': 'SPECIES', 'key': 1, 'conf': 100, 'match': 'exact', 'src': 'gbif', 'at': '2026-12-01'}   # the match is the row's own (#1802)
        put(r, 'data/species/species.json', sp)
        put(r, 'data/places/p.json', {'id': 'p', 'nodes': [{'id': 'deer', 'sp': 'odocoileus-virginianus'}, {'id': 'vul', 'sp': 'cathartes-aura'}], 'raw': [link]})
    def errors(self, link, limit):
        import validate_data
        old = validate_data.OBLIGATE_EATEN_LIMIT; validate_data.OBLIGATE_EATEN_LIMIT = limit
        try:
            with tempfile.TemporaryDirectory() as r:
                self.tree(r, link); return [e for e in check(r)[0] if 'D6' in e]
        finally: validate_data.OBLIGATE_EATEN_LIMIT = old
    def test_an_eaten_link_to_a_vulture_is_over_a_limit_of_zero(self): self.assertEqual(len(self.errors(['deer', 'vul'], 0)), 1)
    def test_a_scavenged_link_is_fine(self): self.assertEqual(self.errors(['deer', 'vul', 's'], 0), [])
    def test_the_limit_lets_todays_links_through(self): self.assertEqual(self.errors(['deer', 'vul'], 1), [])

if __name__ == '__main__': unittest.main()
