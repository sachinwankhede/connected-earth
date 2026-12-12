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

if __name__ == '__main__': unittest.main()
