#!/usr/bin/env python3
"""jobs/deadlinks.py (#1947): a place with a dead Wikipedia link gets the real article only when the search finds a close one."""
import json, os, sys, tempfile, unittest
from unittest import mock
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
        out, rep = deadlinks.lines(d, '2026-12-21', get, pages, lambda cur, st, la, lo, pgs, skip=(): wikinames.choose(cur, st, la, lo, pgs, skip) if pgs else (None, 'no close match'), rev, sp, wikinames.wurl, wikinames.base)
        self.assertEqual([x['id'] for x in out], ['a', 'b'])                                   # a gets the article, b loses its dead link; c is not US, p is pilot, d is dated
        s = out[0]['set']; self.assertEqual(s['imgwiki'], 'Sunapee State Park (New Hampshire)')
        self.assertEqual(s['sources'][0], {'title': 'Wikipedia: Sunapee State Park', 'url': 'https://en.wikipedia.org/wiki/Sunapee_State_Park_(New_Hampshire)', 'at': '2026-12-21', 'rev': 55})
        self.assertEqual(s['sources'][1]['title'], 'GBIF')                                  # the other entries stay as they were
        self.assertEqual([x['title'] for x in out[1]['set']['sources']], ['GBIF'])          # b has no close article: the dead entry is removed, GBIF stays
        self.assertTrue(any(r[0] == 'b' and r[1].startswith('REMOVED') for r in rep))
        self.assertEqual({r[0] for r in rep}, {'a', 'b', 'c'})

class FindMissingLast(unittest.TestCase):   # #2003: Cumberland Trail (a disambiguation page ranks first) and Steamboat Rock (the state is named after the 400 characters read)
    def run_one(self, name, state, lat, lon, pages, disamb):
        place = {'name': name, 'place': state + ', USA', 'lat': lat, 'lon': lon, 'sources': [{'title': 'GBIF', 'url': 'https://www.gbif.org', 'at': 'unknown'}]}
        get = lambda u: {'query': {'pages': {'1': {'title': t, 'pageprops': {'disambiguation': ''}} for t in disamb}}} if False else None
        dis = lambda g, titles: [x for x in titles if x in disamb]
        with mock.patch.object(deadlinks, 'disambiguation', dis):
            return deadlinks.find_missing(place, None, lambda n, s: pages, wikinames.choose, lambda g, t: 9, wikinames.wurl, wikinames.base, '2026-12-22')
    def test_a_disambiguation_page_is_skipped_for_the_next_close_page(self):
        pages = [{'title': 'Cumberland Trail', 'extract': 'may refer to: a trail in Tennessee', 'coords': [35.4, -85.1]}, {'title': 'Justin P. Wilson Cumberland Trail State Park', 'extract': 'is a Tennessee hiking trail', 'coords': [35.4, -85.1]}]
        ch, note = self.run_one('Cumberland Trail', 'Tennessee', 35.4, -85.1, pages, ['Cumberland Trail'])
        self.assertEqual(ch['imgwiki'], 'Justin P. Wilson Cumberland Trail State Park')
        ch, note = self.run_one('Cumberland Trail', 'Tennessee', 35.4, -85.1, pages[:1], ['Cumberland Trail'])
        self.assertIsNone(ch); self.assertIn('disambiguation', note)
    def test_a_page_with_coordinates_close_by_needs_no_state_word(self):
        pg = {'title': 'Steamboat Rock State Park', 'extract': 'is a 5,043-acre public recreation area located near the north end of the Grand Coulee', 'coords': [47.87, -119.09]}
        ch, note = self.run_one('Steamboat Rock', 'Washington', 47.8712, -119.0888, [pg], [])
        self.assertEqual(ch['imgwiki'], 'Steamboat Rock State Park')
        far = dict(pg, coords=[40.0, -100.0]); self.assertIsNone(self.run_one('Steamboat Rock', 'Washington', 47.87, -119.09, [far], [])[0])

class ListSources(unittest.TestCase):   # #1982: a place that cites "List of ..." as its Wikipedia source
    LIST = {'title': 'Wikipedia: List of Missouri state parks', 'url': 'https://en.wikipedia.org/wiki/List_of_Missouri_state_parks', 'at': '2026-12-20'}
    GBIF = {'title': 'GBIF: species occurrence records', 'url': 'https://www.gbif.org', 'at': 'unknown'}
    def place(self, **k): return dict({'id': 'mohawn', 'name': 'Hawn State Park', 'imgwiki': 'Hawn State Park', 'sources': [dict(self.LIST), dict(self.GBIF)]}, **k)
    def fix(self, p, rev):
        return deadlinks.fix_list(p, None, lambda g, t: rev, None, wikinames.wurl, wikinames.base, '2026-12-21')

    def test_the_place_gets_its_own_article_with_revision_and_day(self):
        ch, note = self.fix(self.place(), 77)
        self.assertEqual(ch['sources'][0], {'title': 'Wikipedia: Hawn State Park', 'url': 'https://en.wikipedia.org/wiki/Hawn_State_Park', 'at': '2026-12-21', 'rev': 77})
        self.assertEqual(ch['sources'][1]['title'], self.GBIF['title']); self.assertEqual(len(ch['sources']), 2); self.assertIn('replaced', note)

    def test_no_own_article_removes_the_entry_while_another_source_stays(self):
        ch, note = self.fix(self.place(), None)
        self.assertEqual([x['title'] for x in ch['sources']], [self.GBIF['title']]); self.assertIn('REMOVED', note)
        ch, note = self.fix(self.place(imgwiki='List of parks'), 88); self.assertIn('REMOVED', note)   # an imgwiki that is itself a list is no article of the place

    def test_a_place_with_nothing_else_is_left_alone_and_an_existing_own_entry_is_not_doubled(self):
        ch, note = self.fix(self.place(sources=[dict(self.LIST)]), None); self.assertIsNone(ch)
        own = {'title': 'Wikipedia: Hawn State Park', 'url': 'u', 'at': '2026-12-01', 'rev': 5}
        ch, _ = self.fix(self.place(sources=[dict(self.LIST), own]), 77); self.assertEqual([x['title'] for x in ch['sources']], ['Wikipedia: Hawn State Park'])

    def test_the_run_fixes_a_list_page_first_and_only_reports_a_place_without_a_wikipedia_source_it_cannot_look_up(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'places'))
        for p in (self.place(), self.place(id='other', sources=[dict(self.GBIF)])): json.dump(dict(p, lat=1, lon=1), open(os.path.join(d, 'data', 'places', p['id'] + '.json'), 'w'))
        out, rep = deadlinks.lines(d, '2026-12-21', None, None, None, lambda g, t: 9, None, wikinames.wurl, wikinames.base)
        self.assertEqual([x['id'] for x in out], ['mohawn']); self.assertEqual([r[0] for r in rep], ['mohawn', 'other'])   # 'other' has no Wikipedia source and no state to look in: reported, not changed

class DisambiguationSources(unittest.TestCase):   # #2003: a place that cites a disambiguation page as its Wikipedia source
    DIS = {'title': 'Wikipedia: Harriman State Park', 'url': 'https://en.wikipedia.org/wiki/Harriman_State_Park', 'at': '2026-12-20'}
    GBIF = {'title': 'GBIF: species occurrence records', 'url': 'https://www.gbif.org', 'at': 'unknown'}
    def place(self, **k): return dict({'id': 'idharriman', 'name': 'Harriman State Park', 'imgwiki': 'Harriman State Park (Idaho)', 'sources': [dict(self.DIS), dict(self.GBIF)]}, **k)

    def test_the_web_answer_names_the_disambiguation_titles_and_follows_redirects(self):
        q = {'normalized': [{'from': 'a b', 'to': 'A b'}], 'redirects': [{'from': 'Old', 'to': 'Harriman State Park'}], 'pages': {'1': {'title': 'Harriman State Park', 'pageprops': {'disambiguation': ''}}, '2': {'title': 'Real Park'}, '3': {'title': 'A b'}}}
        got = deadlinks.disambiguation(lambda u: {'query': q}, ['Old', 'Real Park', 'Harriman State Park', 'a b', ''])
        self.assertEqual(got, {'Old', 'Harriman State Park'})
        self.assertEqual(deadlinks.disambiguation(lambda u: None, ['X']), set())   # no answer: nothing is listed

    def test_the_own_article_replaces_the_disambiguation_page(self):
        ch, note = deadlinks.fix_list(self.place(), None, lambda g, t: 31, None, wikinames.wurl, wikinames.base, '2026-12-21', {'Harriman State Park'})
        self.assertEqual(ch['sources'][0], {'title': 'Wikipedia: Harriman State Park', 'url': 'https://en.wikipedia.org/wiki/Harriman_State_Park_(Idaho)', 'at': '2026-12-21', 'rev': 31}); self.assertEqual(len(ch['sources']), 2)

    def test_an_article_that_is_itself_a_disambiguation_page_is_no_article_and_the_entry_goes(self):
        ch, note = deadlinks.fix_list(self.place(imgwiki='Harriman State Park'), None, lambda g, t: 31, None, wikinames.wurl, wikinames.base, '2026-12-21', {'Harriman State Park'})
        self.assertEqual([x['title'] for x in ch['sources']], [self.GBIF['title']]); self.assertIn('REMOVED', note)

    def test_without_the_web_answer_a_place_is_not_touched(self):
        self.assertEqual(deadlinks.list_sources(self.place()), [])
        self.assertEqual(deadlinks.list_sources(self.place(), {'Harriman State Park'}), [0])
        fixed = self.place(sources=[{'title': 'Wikipedia: Harriman State Park', 'url': 'https://en.wikipedia.org/wiki/Harriman_State_Park_(Idaho)', 'at': '2026-12-21', 'rev': 31}])
        self.assertEqual(deadlinks.list_sources(fixed, {'Harriman State Park'}), [])   # the repaired entry has the same title but points at the article, so it is not flagged again


class FindMissing(unittest.TestCase):   # #2003, #1969: a place with no Wikipedia source gets its own article when a close one exists
    P = {'id': 'mawells', 'name': 'Wells State Park', 'place': 'Massachusetts, USA', 'lat': 42.1, 'lon': -72.1, 'sources': [{'title': 'GBIF: species occurrence records', 'url': 'https://www.gbif.org', 'at': '2026-12-21'}]}
    def run_it(self, pg, rev=31, dis=False, **k):
        get = lambda u: ({'query': {'pages': {'1': {'title': pg['title'], 'pageprops': {'disambiguation': ''}}}}} if dis else {'query': {'pages': {}}})
        return deadlinks.find_missing(dict(self.P, **k), get, lambda n, s: [pg], lambda n, s, la, lo, c, skip=(): (pg, None), lambda g, t: rev, wikinames.wurl, wikinames.base, '2026-12-21')

    def test_a_close_article_is_added_first_and_keeps_the_other_sources(self):
        ch, note = self.run_it({'title': 'Wells State Park'})
        self.assertEqual(ch['sources'][0], {'title': 'Wikipedia: Wells State Park', 'url': wikinames.wurl('Wells State Park'), 'at': '2026-12-21', 'rev': 31})
        self.assertEqual(ch['sources'][1]['title'], 'GBIF: species occurrence records'); self.assertEqual(ch['imgwiki'], 'Wells State Park')

    def test_nothing_is_added_without_a_revision_a_state_or_with_a_disambiguation_page(self):
        self.assertIsNone(self.run_it({'title': 'Wells State Park'}, rev=None)[0])
        self.assertIsNone(self.run_it({'title': 'Wells State Park'}, place='Canada')[0])
        ch, note = self.run_it({'title': 'Wells'}, dis=True); self.assertIsNone(ch); self.assertIn('disambiguation', note)

    def test_no_close_match_adds_nothing(self):
        ch, note = deadlinks.find_missing(dict(self.P), lambda u: None, lambda n, s: [], lambda n, s, la, lo, c, skip=(): (None, 'no close article'), lambda g, t: 1, wikinames.wurl, wikinames.base, '2026-12-21')
        self.assertIsNone(ch); self.assertIn('no close article', note)


if __name__ == '__main__': unittest.main()
