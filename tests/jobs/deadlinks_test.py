#!/usr/bin/env python3
"""jobs/deadlinks.py (#1947): a place with a dead Wikipedia link gets the real article only when the search finds a close one."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import deadlinks, speciessource, wikinames

def get(url):   # a Wikipedia that has only 'Real Park' and says every other page is missing
    return {'query': {'pages': {'1': {'revisions': [{'revid': 55}]}}}} if 'Real' in url else {'query': {'pages': {'2': {'missing': ''}}}}

class DeadLinks(unittest.TestCase):
    def test_lines(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'places'))
        def w(pid, name, place='New Hampshire, USA', stage=None, at='unknown'):
            p = {'id': pid, 'name': name, 'place': place, 'lat': 43.0, 'lon': -72.0, 'sources': [{'title': 'Wikipedia: ' + name, 'url': 'https://en.wikipedia.org/wiki/' + name.replace(' ', '_'), 'at': at}, {'title': 'GBIF', 'url': 'https://www.gbif.org/', 'at': 'unknown'}]}
            if stage: p['stage'] = stage
            json.dump(p, open(os.path.join(d, 'data', 'places', pid + '.json'), 'w'))
        w('a', 'Sunapee State Park'); w('b', 'Nowhere State Park'); w('c', 'Old Park', place='Ontario, Canada'); w('p', 'Pilot Park', stage='pilot'); w('d', 'Dated State Park', at='2026-12-01')
        pages = lambda name, state: [{'title': 'Sunapee State Park (New Hampshire)', 'extract': 'in New Hampshire', 'coords': [43.1, -72.0]}] if 'Sunapee' in name else []
        rev = lambda g, t: 55 if 'Sunapee' in t else None
        pm = speciessource.page_missing
        sp = type('S', (), {'page_missing': staticmethod(lambda g, t: True)})
        out, rep = deadlinks.lines(d, '2026-12-21', get, pages, lambda cur, st, la, lo, pgs: wikinames.choose(cur, st, la, lo, pgs) if pgs else (None, 'no close match'), rev, sp, wikinames.wurl, wikinames.base)
        self.assertEqual([x['id'] for x in out], ['a', 'b'])                                   # a gets the article, b loses its dead link; c is not US, p is pilot, d is dated
        s = out[0]['set']; self.assertEqual(s['imgwiki'], 'Sunapee State Park (New Hampshire)')
        self.assertEqual(s['sources'][0], {'title': 'Wikipedia: Sunapee State Park', 'url': 'https://en.wikipedia.org/wiki/Sunapee_State_Park_(New_Hampshire)', 'at': '2026-12-21', 'rev': 55})
        self.assertEqual(s['sources'][1]['title'], 'GBIF')                                  # the other entries stay as they were
        self.assertEqual([x['title'] for x in out[1]['set']['sources']], ['GBIF'])          # b has no close article: the dead entry is removed, GBIF stays
        self.assertTrue(any(r[0] == 'b' and r[1].startswith('REMOVED') for r in rep))
        self.assertEqual({r[0] for r in rep}, {'a', 'b', 'c'})

if __name__ == '__main__': unittest.main()
