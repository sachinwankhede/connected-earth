import json, os, sys, tempfile, unittest
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(H))
for d in ('lib', 'jobs', 'build'): sys.path.insert(0, os.path.join(R, d))
import regenerate

class GenusCandidates(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, 'data', 'species')); os.makedirs(os.path.join(self.root, 'data', 'place_inputs'))
        json.dump({'salix': {'rank': 'GENUS', 'key': 10}, 'poaceae': {'rank': 'FAMILY', 'key': 11}, 'salix-nigra': {'rank': 'SPECIES', 'key': 101, 'gname': 'Salix nigra Marshall'}, 'ficus': {'rank': 'GENUS', 'key': 12}},
                  open(os.path.join(self.root, 'data', 'species', 'taxonomy.json'), 'w'))
        self.calls = []
    def getj(self, url):
        self.calls.append(url)
        if '/species/102' in url: return {'canonicalName': 'Salix exigua'}
        if 'taxonKey=10&' in url: return {'facets': [{'counts': [{'name': '101', 'count': 7}, {'name': '102', 'count': 3}]}]}
        return {'facets': [{'counts': []}]}
    def run_it(self, have):
        import place_inputs
        orig = place_inputs.species_of; place_inputs.species_of = lambda place, tab: ['salix', 'poaceae', 'ficus', 'salix-nigra']
        try: return regenerate.genus_candidates({'id': 'pl', 'lat': 40.0, 'lon': -100.0}, None, self.root, getj=self.getj, have=have)
        finally: place_inputs.species_of = orig

    def test_candidates_come_with_row_or_none(self):
        out, other = self.run_it({})
        self.assertEqual(out['salix'], [{'key': 101, 'records': 7, 'name': 'Salix nigra Marshall', 'row': 'salix-nigra'}, {'key': 102, 'records': 3, 'name': 'Salix exigua', 'row': None}])
        self.assertEqual(out['ficus'], [])          # a genus GBIF has no species of in the shape
        self.assertEqual(other, 2)                  # the family row and the species row are not genus rank

    def test_a_genus_with_real_evidence_is_skipped_and_nothing_is_written(self):
        out, _ = self.run_it({'salix': 'gbif:10:outline:5'})
        self.assertNotIn('salix', out)

    def test_the_id_token_is_accepted(self):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): regenerate.main(['--ids', 'nosuchplace:genus', '--dry'])
        self.assertNotIn('not a radius', buf.getvalue())

if __name__ == '__main__': unittest.main()
