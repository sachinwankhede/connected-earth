"""jobs/addjourney.py, updatejourney.py, deletejourney.py (#1080): thin jobs over lib/journeys.py, checked on a small tree (no network)."""
import datetime, json, os, shutil, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'build', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import addjourney as A, updatejourney as U, deletejourney as D

NODES = {'p1': ['osprey'], 'p2': ['osprey'], 'p3': ['osprey']}
SRC = [{'t': 'Wikipedia: Osprey', 'u': 'https://en.wikipedia.org/wiki/Osprey'}]
DAY = datetime.date(2026, 12, 3)


def draft(**kw):
    d = {'id': 'osprey', 'type': 'species', 'species': 'S1', 'title': 'Osprey', 'text': 'Ospreys migrate.', 'sources': SRC,
         'stops': [{'eco': 'p1', 'node': 'osprey'}, {'eco': 'p3', 'node': 'osprey'}], 'legs': [{'a': 0, 'b': 1, 'dir': 'both'}]}
    d.update(kw); return d


class Jobs(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        for p in ('data/places', 'data/journeys', 'data/ledger', 'photos/journeys', 'photos/journeys-lg'): os.makedirs(os.path.join(self.root, p))
        for eco, nodes in NODES.items(): json.dump({'id': eco, 'nodes': [{'id': n, 'sp': 'S1'} for n in nodes]}, open(os.path.join(self.root, 'data', 'places', eco + '.json'), 'w'))
        for f in ('journey_pictures', 'journey_large', 'journey_missing', 'journey_tried'): json.dump({}, open(os.path.join(self.root, 'photos', f + '.json'), 'w'))
    def tearDown(self): shutil.rmtree(self.root)
    def path(self, jid): return os.path.join(self.root, 'data', 'journeys', jid + '.json')

    def test_add_writes_the_journey_and_dry_writes_nothing(self):
        self.assertEqual(A.run(self.root, [draft()], dry=True, now=DAY)[0]['status'], 'added'); self.assertFalse(os.path.exists(self.path('osprey')))
        self.assertEqual(A.run(self.root, [draft()], now=DAY)[0]['status'], 'added'); self.assertTrue(os.path.exists(self.path('osprey')))
        self.assertEqual(A.run(self.root, [draft()], now=DAY)[0]['status'], 'exists')

    def test_add_refuses_one_bad_draft_and_still_writes_the_good_one(self):
        res = A.run(self.root, [draft(id='bad', sources=[]), draft(id='good')], now=DAY)
        self.assertEqual([r['status'] for r in res], ['refused', 'added'])
        self.assertFalse(os.path.exists(self.path('bad'))); self.assertTrue(os.path.exists(self.path('good')))

    def test_update_changes_a_field_and_refuses_the_id(self):
        A.run(self.root, [draft()], now=DAY)
        self.assertEqual(U.run(self.root, [{'id': 'osprey', 'set': {'when': 'Autumn.'}}])[0]['status'], 'updated')
        self.assertEqual(json.load(open(self.path('osprey')))['when'], 'Autumn.')
        self.assertEqual(U.run(self.root, [{'id': 'osprey', 'set': {'id': 'x'}}])[0]['status'], 'refused')
        self.assertEqual(U.run(self.root, [{'id': 'nope', 'set': {'when': 'x'}}])[0]['status'], 'refused')

    def test_parse_rejects_bad_input(self):
        for mod, bad in ((A, '[]'), (A, '[{"x": 1}]'), (U, '[{"id": "a"}]'), (D, '[{}]')):
            with self.assertRaises(ValueError): mod.parse(bad)

    def test_delete_is_all_or_nothing_and_removes_the_pictures(self):
        A.run(self.root, [draft(), draft(id='other', stops=[{'eco': 'p2', 'node': 'osprey'}, {'eco': 'p3', 'node': 'osprey'}])], now=DAY)
        for name, d in (('journey_pictures', {'osprey': {'f': 'osprey.webp'}}), ('journey_large', {'osprey': 'osprey.webp'})): json.dump(d, open(os.path.join(self.root, 'photos', name + '.json'), 'w'))
        open(os.path.join(self.root, 'photos', 'journeys', 'osprey.webp'), 'wb').write(b'x'); open(os.path.join(self.root, 'photos', 'journeys-lg', 'osprey.webp'), 'wb').write(b'x')
        res = D.run(self.root, [{'id': 'osprey', 'reason': 'test'}, {'id': 'nope', 'reason': 'test'}])
        self.assertTrue(any(r['status'] == 'refused' for r in res)); self.assertTrue(os.path.exists(self.path('osprey')))
        self.assertEqual(D.run(self.root, [{'id': 'osprey', 'reason': ''}])[0]['status'], 'refused')
        self.assertEqual(D.run(self.root, [{'id': 'osprey', 'reason': 'test'}], dry=True)[0]['status'], 'removed'); self.assertTrue(os.path.exists(self.path('osprey')))
        self.assertEqual(D.run(self.root, [{'id': 'osprey', 'reason': 'test'}])[0]['status'], 'removed')
        self.assertFalse(os.path.exists(self.path('osprey'))); self.assertTrue(os.path.exists(self.path('other')))
        self.assertEqual(json.load(open(os.path.join(self.root, 'photos', 'journey_pictures.json'))), {})
        self.assertEqual(json.load(open(os.path.join(self.root, 'photos', 'journey_large.json'))), {})
        self.assertFalse(os.path.exists(os.path.join(self.root, 'photos', 'journeys', 'osprey.webp')))
        self.assertFalse(os.path.exists(os.path.join(self.root, 'photos', 'journeys-lg', 'osprey.webp')))


if __name__ == '__main__': unittest.main()
