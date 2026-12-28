#!/usr/bin/env python3
"""jobs/linkcheck.py (#1958): a page that answers is dated, a dead one is reported and left unknown, a pilot place is checked too, other hosts are left alone."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import linkcheck

class LinkCheck(unittest.TestCase):
    def test_decide(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'places'))
        def w(pid, urls, stage=None):
            p = {'id': pid, 'name': pid, 'place': 'X, USA', 'lat': 1.0, 'lon': 1.0, 'nodes': [], 'sources': [{'title': 'S', 'url': u, 'at': 'unknown'} for u in urls]}
            if stage: p['stage'] = stage
            json.dump(p, open(os.path.join(d, 'data', 'places', pid + '.json'), 'w'))
        w('a', ['https://www.nps.gov/ok', 'https://www.nps.gov/gone', 'https://www.nature.org/x']); w('b', ['https://www.nps.gov/ok'], 'pilot'); w('c', ['https://www.nps.gov/blocked'])
        st = lambda u: {'ok': 200, 'gone': 404, 'blocked': None}[u.rsplit('/', 1)[1]]
        lines, rep = linkcheck.decide(d, st, '2026-12-21', {'www.nps.gov'})
        self.assertEqual([l['id'] for l in lines], ['a', 'b'])
        s = lines[0]['set']['sources']
        self.assertEqual([x['at'] for x in s], ['2026-12-21', 'unknown', 'unknown'])    # only the live page is dated; the dead and the other host are not
        self.assertNotIn('rev', s[0])
        self.assertEqual(sorted(r[1].rsplit('/', 1)[1] for r in rep), ['blocked', 'gone', 'ok', 'ok'])
        self.assertTrue(any(r[2].startswith('DEAD') for r in rep))

if __name__ == '__main__': unittest.main()
