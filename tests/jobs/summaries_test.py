#!/usr/bin/env python3
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import summaries as S, placesummary as PS

def tree(*places):
    r = tempfile.mkdtemp(); os.makedirs(os.path.join(r, 'data', 'places'))
    for p in places: json.dump(p, open(os.path.join(r, 'data', 'places', p['id'] + '.json'), 'w'))
    return r
def park(i, title, **k): return dict({'id': i, 'park': True, 'sources': [{'title': 'Wikipedia: ' + title, 'url': 'https://en.wikipedia.org/wiki/' + title.replace(' ', '_')}]}, **k)
def api(pages, redirects=()):
    q = {'pages': {str(n): {'title': t, 'extract': e, 'revisions': [{'revid': r}]} for n, (t, e, r) in enumerate(pages)}}
    if redirects: q['redirects'] = [{'from': a, 'to': b} for a, b in redirects]
    return lambda url: {'query': q}
SENT = 'Sunapee State Park is a state park on the shore of Lake Sunapee in New Hampshire.'

class T(unittest.TestCase):
    def test_a_park_without_a_story_or_summary_gets_the_sentence_with_its_source(self):
        r = tree(park('a', 'Sunapee State Park'), park('b', 'Other Park', story='x'), park('c', 'Done Park', summary={'text': SENT, 'from': {'title': 'Done Park', 'rev': 1, 'at': '2026-12-01'}}), {'id': 'd', 'sources': []})
        ls = S.lines(r, api([('Sunapee State Park', SENT, 55)]), '2026-12-21')
        self.assertEqual(ls, [{'id': 'a', 'set': {'summary': {'text': SENT, 'from': {'title': 'Sunapee State Park', 'rev': 55, 'at': '2026-12-21'}}}}])
    def test_a_redirect_is_followed_and_the_requested_title_is_recorded(self):
        r = tree(park('a', 'Sunapee SP'))
        ls = S.lines(r, api([('Sunapee State Park', SENT, 9)], [('Sunapee SP', 'Sunapee State Park')]), '2026-12-21')
        self.assertEqual(ls[0]['set']['summary']['from'], {'title': 'Sunapee SP', 'rev': 9, 'at': '2026-12-21'})
    def test_a_missing_page_no_answer_or_a_broken_sentence_gives_nothing(self):
        r = tree(park('a', 'Gone'), park('b', 'Cut'))
        self.assertEqual(S.lines(r, lambda u: None, '2026-12-21'), [])
        self.assertEqual(S.lines(r, api([('Cut', 'It is a park (est.', 3)]), '2026-12-21'), [])
    def test_the_place_check_wants_text_and_a_followable_source(self):
        ok = {'text': SENT, 'from': {'title': 'T', 'rev': 5, 'at': '2026-12-21'}}
        self.assertEqual(PS.problems({'summary': ok}), []); self.assertEqual(PS.problems({}), [])
        self.assertEqual(len(PS.problems({'summary': {'text': SENT}})), 1); self.assertEqual(len(PS.problems({'summary': 'just text'})), 1)
        self.assertEqual(len(PS.problems({'summary': dict(ok, text='w ' * 41)})), 1)
    def test_the_old_combined_file_is_retired(self):
        r = tree(); os.makedirs(os.path.join(r, 'data', 'text')); f = os.path.join(r, 'data', 'text', 'summaries.json'); open(f, 'w').write('{}')
        self.assertTrue(S.retire_old_file(r)); self.assertFalse(os.path.exists(f)); self.assertFalse(S.retire_old_file(r))
    def test_each_place_without_a_summary_is_listed_with_its_cause(self):   # #1969
        r = tree(park('a', 'Gone'), park('b', 'Cut'), park('c', 'Listy'), park('d', 'Fine'))
        why = []
        ls = S.lines(r, api([('Cut', 'It is a park (est.', 3), ('Listy', 'This is a list of parks in Missouri that are open to the public every day.', 4), ('Fine', SENT, 5)]), '2026-12-21', why=why)
        self.assertEqual([x['id'] for x in ls], ['d'])
        self.assertEqual({w[0]: w[2] for w in why}, {'a': 'Wikipedia has no page under this title', 'b': 'the extract is cut inside a bracket or is not a whole sentence', 'c': 'the sentence is about a list'})
    def test_the_first_whole_sentence_is_read_past_st_and_initials(self):   # #1969: Wikipedia's one-sentence extract stops at "St."
        t = 'Castlewood State Park is a public recreation area (1,818 acres) which straddles the Meramec River in St. Louis County, Missouri. It opened in 1974.'
        self.assertEqual(S.clean(t), 'Castlewood State Park is a public recreation area which straddles the Meramec River in St. Louis County, Missouri.')
        self.assertEqual(S.clean('St. Mary\'s River State Park is a state park in Maryland, United States. It has a lake.'), "St. Mary's River State Park is a state park in Maryland, United States.")
        self.assertEqual(S.first_sentence('J. R. Smith Park is a city park in Texas. More text.'), 'J. R. Smith Park is a city park in Texas.')
    def test_a_dotted_acronym_does_not_end_the_sentence(self):   # #1969: "off U.S.", "a former U.S.", "the G.W."
        for t, cut in (('Bald Point State Park is a state park on St. James Island, off U.S. Highway 98 near Panacea.', 'off U.S.'), ('Fort Robinson is a former U.S. Army fort in Nebraska.', 'former U.S.'), ('The George Washington Memorial Parkway, colloquially the G.W. Parkway, is a road in Virginia.', 'G.W.')):
            got = S.first_sentence(t + ' More text follows here.'); self.assertEqual(got, t, cut)
    def test_a_disambiguation_page_is_named_as_the_cause(self):
        for t in ('Harriman State Park may refer to:\n\nHarriman State Park (Idaho)\nHarriman State Park (New York)', 'Village Creek State Park can refer to either of two state parks in the United States:'):
            self.assertEqual(S.clean_why(t), ('', 'the page is a disambiguation page, not an article'))
    def test_a_real_article_that_says_may_refer_to_later_is_kept(self):
        t = 'Sunapee State Park is a state park on the shore of Lake Sunapee in New Hampshire.\n\nThe name may refer to the lake.'
        self.assertEqual(S.clean(t), 'Sunapee State Park is a state park on the shore of Lake Sunapee in New Hampshire.')
    def test_clean_gives_the_same_sentence_as_before(self):
        self.assertEqual(S.clean(SENT), SENT); self.assertEqual(S.clean('x'), '')


class Nearby(unittest.TestCase):
    def test_a_park_near_an_unincorporated_community_is_still_about_the_park(self):
        t = 'Negwegon State Park is a public recreation area southeast of the unincorporated community of Ossineke, Michigan.'
        self.assertEqual(S.clean(t), t)
        self.assertEqual(S.clean('Raymond is an unincorporated community in Smith County, United States.'), '')


if __name__ == '__main__': unittest.main()
