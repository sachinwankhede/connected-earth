#!/usr/bin/env python3
"""lib/place_sources.py: the contract every place picture source must meet (#887). Stubbed network only: no request leaves this test.
Every source registered in place_sources.SOURCES must, for a place it can find a picture for, yield a found Res whose row carries the same things (file page, licence, author, licence link, written by
the source) and whose picture bytes were downloaded from the thumbnail; and, run through placepictures.acquire, a CC BY / CC BY-SA picture with no author to be found must never be stored
(the author rule, `vet`), while one with an author is stored through PlacePhotos.put as <id>.jpg with the lists consistent.
Adding a source = a function and a line in SOURCES + one entry in WORLDS below: test_every_registered_source_has_a_stub fails until the stub exists."""
import io, os, sys, tempfile, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'jobs')); sys.path.insert(0, os.path.join(HERE, '..', '..', 'lib'))
import place_sources as ps, placepictures as pj, place_photos as pp, author_lookup as al

def jpeg(size=(300, 250)):
    from PIL import Image
    b = io.BytesIO(); Image.new('RGB', size, (20, 90, 40)).save(b, 'JPEG'); return b.getvalue()

PICTURE = jpeg()
FILE = 'Alpha_Gorge_view.jpg'
THUMB = 'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/%s/330px-%s' % (FILE, FILE)
LU = 'https://creativecommons.org/licenses/by-sa/4.0/'
OV_ID = '0123456789abcdef0123456789abcdef0123'[:36]
UNIT = dict(id='aa', title='Alpha Gorge State Park', name='Alpha Gorge State Park', short='Alpha Gorge', lat=45.0, lon=-90.0, place='Maine, USA', region='Maine, USA')
UNKNOWN = ('Unknown author', 'Unknown', '')

def stub_wikipedia(author):
    def one(pid, title, out, man, where=''):
        with open(os.path.join(out, pid + '.jpg'), 'wb') as f: f.write(PICTURE)
        man[title] = dict(f=pid + '.jpg', a=author or 'Unknown author', l='CC BY-SA 4.0', lu=LU, p='https://commons.wikimedia.org/wiki/File:' + FILE, w='https://en.wikipedia.org/wiki/Alpha', checkedAt='x', fetchedAt='x')
        return 'ok'
    return [mock.patch.object(ps.ph, 'one', one)]

def commons_rows(author): return {FILE: ('CC BY-SA 4.0', author, LU, THUMB, 'image/jpeg')}

def stub_commons(author):
    return [mock.patch.object(ps.cs, 'resolve', lambda ts: {t: t for t in ts}), mock.patch.object(ps.cs, 'wikidata_images', lambda ts: {t: [FILE] for t in ts}),
            mock.patch.object(ps.cs, 'commons_info', lambda fs: commons_rows(author))]

def stub_nearby(author):
    return [mock.patch.object(ps, 'nearby', lambda lat, lon: [(FILE, 120)]), mock.patch.object(ps.cs, 'commons_info', lambda fs: commons_rows(author))]

def stub_category(author):
    return [mock.patch.object(ps, 'categories', lambda name: ['Alpha Gorge State Park']), mock.patch.object(ps, 'category_files', lambda c: [FILE]),
            mock.patch.object(ps.cs, 'commons_info', lambda fs: commons_rows(author))]

def stub_openverse(author):
    r = {'id': OV_ID, 'title': 'Alpha Gorge Maine', 'tags': [], 'license': 'by-sa', 'license_version': '4.0', 'creator': author, 'provider': 'flickr'}
    return [mock.patch.object(ps, 'openverse_search', lambda name, state='': [r])]

def stub_inaturalist(author):
    return [mock.patch.object(ps, 'inat_lookup', lambda u: (321, [(777, 'https://inaturalist-open-data.s3.amazonaws.com/photos/777/medium.jpg', author, 'CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0', 888, 'Ursus americanus')]))]

WORLDS = {'wikipedia': stub_wikipedia, 'commons': stub_commons, 'nearby': stub_nearby, 'category': stub_category, 'openverse': stub_openverse, 'inaturalist': stub_inaturalist}

class World:
    """The stubbed network of one source: every download answers with PICTURE; Commons is asked for no author."""
    def __init__(self, name, author): self.patches = WORLDS[name](author) + [mock.patch.object(ps.wm, 'get', lambda u, raw=False, **k: PICTURE)]
    def __enter__(self):
        for p in self.patches: p.start()
        return self
    def __exit__(self, *a):
        for p in self.patches: p.stop()

def source(name): return [s for s in ps.SOURCES if s[0] == name][0]

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.w = pp.PlacePhotos(self.d); self.log = []; self._lookup = al.lookup; al.lookup = lambda fn: ('none', '')
    def tearDown(self): al.lookup = self._lookup
    def fresh(self): return pp.PlacePhotos(self.d)
    def acquire(self, name):
        if name != 'wikipedia' and not self.w.is_missing('aa'): self.w.miss('aa', 'nophoto', 'wikipedia')   # the later sources only try places Wikipedia gave nothing for
        return pj.acquire(self.w, [dict(UNIT)], [source(name)], log=self.log.append)

    def test_every_registered_source_has_a_stub(self):
        self.assertEqual([s[0] for s in ps.SOURCES], ['wikipedia', 'commons', 'nearby', 'category', 'openverse', 'inaturalist'], 'the order they are tried in')
        self.assertEqual(sorted(s[0] for s in ps.SOURCES), sorted(WORLDS), 'a source without a stub in WORLDS is not held to the contract')
        for name, find, applies, days in ps.SOURCES: self.assertTrue(callable(find) and callable(applies) and (days is None or days > 0), name)
        self.assertIs(pj.STRATEGIES, ps.SOURCES, 'placepictures runs exactly the registered sources')

    def test_a_found_candidate_has_the_same_shape_from_every_source(self):
        for name, find, applies, days in ps.SOURCES:
            with self.subTest(source=name), World(name, 'Jane Doe'):
                out = list(find([dict(UNIT)]))
                self.assertEqual(len(out), 1); u, r = out[0]; self.assertEqual((u['id'], r.kind), ('aa', 'found'), r.why)
                e = r.entry
                for k in ('f', 'a', 'l', 'lu', 'p', 'w', 'checkedAt', 'fetchedAt'): self.assertTrue(e.get(k), '%s: row has no %s' % (name, k))
                self.assertEqual((e['a'], e['f']), ('Jane Doe', 'aa.jpg'))
                self.assertTrue(e['p'].startswith('https://'), 'file page'); self.assertTrue(e['lu'].startswith('https://'), 'licence link'); self.assertTrue(e['l'].upper().startswith('CC'), 'licence')
                from PIL import Image
                self.assertEqual(Image.open(io.BytesIO(r.jpg)).format, 'JPEG', 'the thumbnail was downloaded')   # openverse re-encodes it to 330 px wide, the rest keep the bytes

    def test_the_author_rule_and_the_writer_apply_to_every_source(self):
        for name, find, applies, days in ps.SOURCES:
            for author in UNKNOWN:
                with self.subTest(source=name, author=author):
                    self.setUp()
                    with World(name, author): stats, stopped = self.acquire(name)
                    w = self.fresh()
                    self.assertFalse(w.has('aa'), 'a CC BY-SA picture with no author to be found is never stored'); self.assertEqual(stats[name]['found'], 0); self.assertEqual(stopped, [])
                    self.assertEqual(w.pics, {}); self.assertEqual(w.check(), [])
            with self.subTest(source=name, author='named'):
                self.setUp()
                with World(name, 'Jane Doe'): stats, _ = self.acquire(name)
                w = self.fresh(); self.assertTrue(w.has('aa')); self.assertEqual(stats[name]['found'], 1)
                r = w.pics['aa']; self.assertEqual((r['f'], r['a'], r['wiki']), ('aa.jpg', 'Jane Doe', UNIT['title'])); self.assertEqual(w.check(), [])
                self.assertTrue(os.path.exists(os.path.join(self.d, 'photos/places/aa.jpg')))

    def test_commons_sources_ask_commons_once_for_a_missing_author_and_use_the_name(self):
        for name in ('commons', 'nearby', 'category'):
            with self.subTest(source=name):
                self.setUp(); al.lookup = lambda fn: ('artist', 'Pat Smith')
                with World(name, 'Unknown author'): self.acquire(name)
                self.assertEqual(self.fresh().pics['aa']['a'], 'Pat Smith')

    def test_a_refused_picture_is_noted_so_the_source_does_not_ask_again_at_once(self):
        for name in ('commons', 'nearby', 'category'):
            with self.subTest(source=name):
                self.setUp()
                with World(name, 'Unknown author'): self.acquire(name)
                w = self.fresh(); self.assertIn(name, w.tried['aa'], 'noted in the ledger'); self.assertFalse(w.has('aa'))

    def test_the_writer_refuses_what_it_must_for_any_source(self):
        # PlacePhotos.put names the file <id>.jpg whatever the row says; a larger copy needs a picture; a place with a picture cannot be recorded missing
        with World('commons', 'Jane Doe'):
            (u, r), = list(source('commons')[1]([dict(UNIT)]))
        self.w.put('aa', dict(r.entry, f='other.jpg', wiki=UNIT['title']), r.jpg); self.assertEqual(self.w.pics['aa']['f'], 'aa.jpg')
        with self.assertRaises(ValueError): self.w.put_large('zz', b'x')
        with self.assertRaises(ValueError): self.w.miss('aa', 'nophoto', 'commons')
        with self.assertRaises(ValueError): self.w.note_tried('aa', 'commons')

class INaturalistTests(unittest.TestCase):
    """The identity check and the candidate filter of the iNaturalist source (pure functions; the network is not touched)."""
    BOX = {'coordinates': [[[-90.2, 44.8], [-89.8, 44.8], [-89.8, 45.2], [-90.2, 45.2], [-90.2, 44.8]]]}
    def pl(self, i, name, loc, box=None): return {'id': i, 'name': name, 'location': loc, 'bounding_box_geojson': box}

    def test_a_place_is_accepted_only_by_name_and_location(self):
        f = lambda rs: ps.inat_place_id(rs, ['Alpha Gorge State Park', 'Alpha Gorge'], 45.0, -90.0)
        self.assertEqual(f([self.pl(1, 'Alpha Gorge State Park', '45.01,-90.02')]), 1)
        self.assertEqual(f([self.pl(1, 'Alpha Gorge', '45.01,-90.02')]), 1, 'the short name counts')
        self.assertIsNone(f([self.pl(2, 'Alpha Gorge State Park', '48.5,-95.0')]), 'same name, another state: refused (Crawford, Shell Mound)')
        self.assertIsNone(f([self.pl(3, 'Alpha Gorge State Park Annex', '45.0,-90.0')]), 'a different name is not a match')
        self.assertEqual(f([self.pl(4, 'Alpha Gorge', '46.0,-90.0', self.BOX)]), 4, 'the centre is far but the point is inside its box')
        self.assertEqual(f([self.pl(5, 'Alpha Gorge', '45.3,-90.0'), self.pl(6, 'Alpha Gorge', '45.02,-90.0')]), 6, 'the nearest of two wins')
        self.assertIsNone(f([self.pl(7, 'Alpha Gorge', 'nonsense')])); self.assertIsNone(f([]))

    def ob(self, **k):
        d = {'id': 9, 'taxon': {'name': 'Ursus americanus', 'iconic_taxon_name': 'Mammalia'}, 'user': {'login': 'jdoe', 'name': 'Jane Doe'}, 'photos': [{'id': 5, 'license_code': 'cc-by'}]}
        d.update(k); return d

    def test_only_open_named_public_photos_of_organisms_are_candidates(self):
        c = ps.inat_candidates([self.ob()])
        self.assertEqual(c, [(5, 'https://inaturalist-open-data.s3.amazonaws.com/photos/5/medium.jpg', 'Jane Doe', 'CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0', 9, 'Ursus americanus')])
        self.assertEqual(ps.inat_candidates([self.ob(user={'login': 'jdoe'})])[0][2], 'jdoe', 'the login names the observer when there is no name')
        for bad in (self.ob(photos=[{'id': 5, 'license_code': 'cc-by-nc'}]), self.ob(photos=[{'id': 5, 'license_code': None}]), self.ob(photos=[{'id': 5, 'license_code': 'cc-by', 'flags': [1]}]),
                    self.ob(user={}), self.ob(user={'login': 'Unknown'}), self.ob(taxon={'name': 'Homo sapiens'}), self.ob(taxon={'name': 'Homo sapiens sapiens', 'iconic_taxon_name': 'Human'}),
                    self.ob(taxon={}), self.ob(obscured=True), self.ob(geoprivacy='obscured'), self.ob(taxon_geoprivacy='obscured')):
            self.assertEqual(ps.inat_candidates([bad]), [], bad)
        self.assertEqual(len(ps.inat_candidates([self.ob(id=i) for i in range(1, 9)])), ps.INAT_TRY, 'at most INAT_TRY candidates')


class OpenverseOutsideTheUS(unittest.TestCase):
    def test_wants(self):
        self.assertEqual(ps.openverse_wants({'name': 'Alpha State Park', 'short': 'Alpha', 'place': 'Maine, USA'}), ('Alpha', 'Maine'))
        self.assertEqual(ps.openverse_wants({'name': 'Kerguelen Islands (reserve)', 'short': 'Kerguelen', 'place': 'Zimbabwe, Zambia'}), ('Kerguelen Islands', ('Zimbabwe', 'Zambia')))
        self.assertEqual(ps.openverse_wants({'name': 'Alpha', 'short': 'Alpha', 'place': ''})[1], ())

    def test_name_and_one_country(self):
        r = {'title': 'Elephants, Hwange National Park', 'tags': [{'name': 'Zimbabwe'}]}
        self.assertTrue(ps.names_place(r, 'Hwange National Park', ('Zambia', 'Zimbabwe')))
        self.assertFalse(ps.names_place(r, 'Hwange National Park', ('Kenya',)))
        self.assertFalse(ps.names_place(r, 'Hwange National Park', ()))


class OpenverseOrder(unittest.TestCase):
    def test_places_outside_the_us_are_asked_first(self):
        asked = []
        us = {'id': 'us', 'name': 'Alpha', 'short': 'Alpha', 'place': 'Maine, USA'}; far = {'id': 'far', 'name': 'Beta', 'short': 'Beta', 'place': 'Kenya'}
        with mock.patch.object(ps, 'openverse_search', lambda name, state='': asked.append(name) or []):
            list(ps.find_openverse([us, far]))
        self.assertEqual(asked, ['Beta', 'Alpha'])


if __name__ == '__main__':
    unittest.main()
