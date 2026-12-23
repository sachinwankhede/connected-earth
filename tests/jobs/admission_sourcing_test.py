import json, os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'lib')); sys.path.insert(0, os.path.join(ROOT, 'jobs'))
import admission, regenerate


def put(root, rel, d):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(d, open(p, 'w'))


def good(root, pid='ab1'):
    put(root, 'photos/place-records/ab/%s.json' % pid, {'pic': {'a': 'A', 'l': 'CC0', 'p': 'https://x'}})
    put(root, 'data/outline-records/ab/%s.json' % pid, {'source': 's', 'licence': 'l', 'licence link': 'https://l'})
    return {'id': pid, 'stage': 'pilot', 'sources': [{'at': '2026-12-01'}], 'textFrom': {'rule': 'written', 'at': '2026-12-01'},
            'story': 'It is a place.'}, {pid: {'story': {'at': '2026-12-01', 'from': {'src': 'https://en.wikipedia.org/wiki/P', 'at': '2026-12-01'}}}}


class Unsourced(unittest.TestCase):
    def test_complete_place_has_no_gap(self):
        with tempfile.TemporaryDirectory() as r:
            p, recs = good(r); self.assertEqual(admission.unsourced(p, r, recs), [])

    def test_each_gap_is_named(self):
        with tempfile.TemporaryDirectory() as r:
            p, recs = good(r)
            self.assertIn('a source without its read day', admission.unsourced(dict(p, sources=[{}]), r, recs))
            self.assertIn('place text without its rule and day', admission.unsourced({k: v for k, v in p.items() if k != 'textFrom'}, r, recs))
            self.assertIn('story without its source page record', admission.unsourced(p, r, {}))
            self.assertIn('picture without its credit', admission.unsourced(dict(p, id='zz9'), r, recs))
            self.assertIn('park without a story or a valid summary', admission.unsourced(dict({k: v for k, v in p.items() if k != 'story'}, park=True), r, recs))


class Promote(unittest.TestCase):
    def test_unsourced_pilot_place_stays_pilot(self):
        class W:
            root = tempfile.mkdtemp(); tab = {}
            def admission(self, p): return []   # floors and bad data are fine
        w = W(); w._srecs = {}
        self.assertEqual(regenerate.promote(w, {'id': 'q', 'stage': 'pilot', 'nodes': []}, {'tip': 1}), {'tip': 1})
        p, recs = good(w.root, 'q'); w._srecs = recs
        self.assertEqual(regenerate.promote(w, dict(p, nodes=[]), {})['stage'], 'main')


if __name__ == '__main__': unittest.main()
