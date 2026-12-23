#!/usr/bin/env python3
"""A known article becomes the place's source and its article-less story comes off (23 Dec)."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import deadlinks as D


class Test(unittest.TestCase):
    def test_only_marked_places_get_a_line(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'places')); os.makedirs(os.path.join(d, 'data', 'place_inputs'))
        for pid, mark in (('mdrockssp', True), ('nhsunapee', False)):
            json.dump({'id': pid, 'name': 'X', 'story': 's', 'sources': [{'title': 'GBIF'}]}, open(os.path.join(d, 'data', 'places', pid + '.json'), 'w'))
            json.dump({'story': {'noArticle': True} if mark else {}}, open(os.path.join(d, 'data', 'place_inputs', pid + '.json'), 'w'))
        ls, _ = D.known_lines(d, '2026-12-23', None, lambda get, t: 7, lambda t: 'https://en.wikipedia.org/wiki/' + t, lambda t: t, 'main')
        self.assertEqual([x['id'] for x in ls], ['mdrockssp'])
        self.assertEqual((ls[0]['set']['imgwiki'], ls[0]['set']['dropstory'], ls[0]['set']['sources'][0]['rev']), ('Rocks State Park', 'yes', 7))


if __name__ == '__main__': unittest.main()
