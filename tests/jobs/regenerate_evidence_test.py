import json, os, sys, tempfile, unittest
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(H))
for d in ('lib', 'jobs', 'build'): sys.path.insert(0, os.path.join(R, d))
import regenerate

class EvidenceOnly(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(); os.makedirs(os.path.join(self.root, 'data', 'place_inputs'))
        json.dump({'area': {'a': 'search', 'b': 'gbif:1:outline:5', 'c': 'https://en.wikipedia.org/wiki/X'}}, open(os.path.join(self.root, 'data', 'place_inputs', 'pl.json'), 'w'))
        self.seen = {}
    def stub(self, place, rings, root, km=6.0, have=None):
        self.seen['have'] = dict(have or {}); return {'a': 'gbif:2:outline:9', 'd': 'gbif:3:outline:7'}, ['Rare sp.']

    def test_search_is_replaced_and_real_evidence_is_kept(self):
        out = regenerate.evidence_only({'id': 'pl', 'nodes': []}, None, self.root, evidence=self.stub)
        self.assertEqual(sorted(self.seen['have']), ['b', 'c'])           # `search` does not count as evidence
        self.assertEqual((out['status'], out['recorded'], out['replaced'], out['no_record']), ('recorded', 2, 1, ['Rare sp.']))
        area = json.load(open(os.path.join(self.root, 'data', 'place_inputs', 'pl.json')))['area']
        self.assertEqual(area, {'a': 'gbif:2:outline:9', 'b': 'gbif:1:outline:5', 'c': 'https://en.wikipedia.org/wiki/X', 'd': 'gbif:3:outline:7'})

    def test_a_dry_run_writes_nothing(self):
        before = open(os.path.join(self.root, 'data', 'place_inputs', 'pl.json')).read()
        regenerate.evidence_only({'id': 'pl', 'nodes': []}, None, self.root, dry=True, evidence=self.stub)
        self.assertEqual(open(os.path.join(self.root, 'data', 'place_inputs', 'pl.json')).read(), before)

    def test_the_id_token_is_accepted(self):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): regenerate.main(['--ids', 'nosuchplace:evidence', '--dry'])
        self.assertNotIn('not a radius', buf.getvalue())

class SubspeciesEvidence(unittest.TestCase):
    def test_a_subspecies_row_is_checked_by_its_own_key_and_a_genus_row_is_not(self):
        import place_inputs, species as _sp
        root = tempfile.mkdtemp(); os.makedirs(os.path.join(root, 'data', 'species'))
        tx = {'ursus-a': {'rank': 'SUBSPECIES', 'key': 77}, 'ursus': {'rank': 'GENUS', 'key': 5}, 'sp': {'rank': 'SPECIES', 'key': 9}}
        asked = []
        def getj(url):
            asked.append(url); return {'count': 1, 'results': [{'key': 555}]}
        o1, o2, o3 = place_inputs.species_of, regenerate._sp_rows, _sp.table
        place_inputs.species_of = lambda place, tab: ['ursus-a', 'ursus', 'sp']; regenerate._sp_rows = lambda r: {}; _sp.table = lambda r: {s: {'sid': s, 'sk': 'taxon', 'tax': t} for s, t in tx.items()}
        try: got, none = regenerate.gbif_evidence({'id': 'pl', 'lat': 40.0, 'lon': -100.0}, None, root, getj=getj, have={})
        finally: place_inputs.species_of, regenerate._sp_rows, _sp.table = o1, o2, o3
        self.assertEqual(sorted(got), ['sp', 'ursus-a'])
        self.assertEqual(got['ursus-a'], 'gbif:77:circle6:555')
        self.assertTrue(any('taxonKey=77' in u for u in asked) and not any('taxonKey=5&' in u for u in asked))

class Relicense(unittest.TestCase):   # #2453
    def test_only_non_allowed_records_are_replaced(self):
        import json, tempfile, place_inputs, regenerate as R
        root = tempfile.mkdtemp(); pi = place_inputs.PlaceInputs(root)
        pi.add_area('xp', {'a': 'gbif:1:outline:11', 'b': 'gbif:2:outline:22', 'c': 'gbif:3:outline:33', 'd': 'https://en.wikipedia.org/wiki/D'}); pi.commit()

        def getj(url):
            if url.endswith('/11'): return {'license': 'http://creativecommons.org/licenses/by/4.0/legalcode'}
            if url.endswith('/22') or url.endswith('/33'): return {'license': 'http://creativecommons.org/licenses/by-nc/4.0/legalcode'}
            return {'count': 1, 'results': [{'key': 99}]} if 'taxonKey=2&' in url else {'count': 0, 'results': []}

        r = R.relicense({'id': 'xp', 'lat': 1.0, 'lon': 2.0}, None, root, getj=getj)
        self.assertEqual((r['replaced'], r['allowed'], r['no_replacement'], r['failed']), (1, 1, 1, 0))
        area = place_inputs.area_of(root, 'xp')
        self.assertEqual((area['a'], area['b'], area['c']), ('gbif:1:outline:11', 'gbif:2:circle6:99', 'gbif:3:outline:33'))

    def test_a_deleted_record_is_an_answer_and_other_errors_are_not(self):
        import urllib.error, bounds_more as bm, regenerate as R
        old = bm.get
        def fail(code):
            def get(url): raise urllib.error.HTTPError(url, code, 'x', None, None)
            return get
        try:
            bm.get = fail(404)
            self.assertEqual(R._gbif_json('https://api.gbif.org/v1/occurrence/12'), {'gone': True})
            self.assertIsNone(R._gbif_json('https://api.gbif.org/v1/occurrence/search?taxonKey=1'))
            bm.get = fail(503)
            self.assertIsNone(R._gbif_json('https://api.gbif.org/v1/occurrence/12'))
        finally: bm.get = old


class WikiProof(unittest.TestCase):   # #2453
    def test_only_a_named_species_with_a_non_open_record_is_listed_and_nothing_is_written(self):
        import place_inputs, regenerate as R
        root = tempfile.mkdtemp(); pi = place_inputs.PlaceInputs(root)
        pi.add_area('xp', {'bear': 'gbif:1:outline:11', 'oak': 'gbif:2:outline:22', 'elk': 'gbif:3:outline:33'}); pi.commit()
        before = place_inputs.area_of(root, 'xp')
        tab = {'bear': {'name': 'Black bear', 'latin': 'Ursus americanus'}, 'oak': {'name': 'Bur oak'}, 'elk': {'name': 'Elk'}}

        def getj(url):
            if 'wikipedia' in url: return {'query': {'pages': {'1': {'extract': 'Black bears live in the park. Bur oaks grow there. Elkhorn ferns too.'}}}}
            return {'license': 'http://creativecommons.org/licenses/by-nc/4.0/' if url.endswith('/11') else 'http://creativecommons.org/licenses/by/4.0/'}

        r = R.wiki_proof({'id': 'xp', 'name': 'X Park'}, root, getj=getj, tab=tab)
        self.assertEqual([(x['species'], x['sentence']) for x in r['proof']], [('bear', 'Black bears live in the park.')])
        self.assertEqual(r['article'], 'https://en.wikipedia.org/wiki/X_Park')
        self.assertEqual(place_inputs.area_of(root, 'xp'), before)


if __name__ == '__main__': unittest.main()
