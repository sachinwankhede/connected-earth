import os, sys, unittest, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import deadlinks as D


class T(unittest.TestCase):
    def test_twenty_titles_a_request_and_redirects_map_back(self):
        calls = []
        def get(url):
            ts = urllib.parse.unquote(url.split('titles=')[1]).split('|'); calls.append(len(ts))
            pages = {str(i): ({'title': 'Real', 'extract': 'x' * 500} if t == 'Old' else {'title': t, 'missing': ''} if t == 'Gone' else {'title': t, 'extract': t}) for i, t in enumerate(ts)}
            return {'query': {'redirects': [{'from': 'Old', 'to': 'Real'}] if 'Old' in ts else [], 'pages': pages}}
        out = D.opening_texts(get, ['Old', 'Gone'] + ['T%d' % i for i in range(30)])
        self.assertEqual(calls, [20, 12])
        self.assertEqual(out['Old'], 'x' * 400); self.assertNotIn('Gone', out); self.assertEqual(out['T29'], 'T29')


if __name__ == '__main__':
    unittest.main()
