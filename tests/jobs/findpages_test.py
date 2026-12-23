import os, sys, unittest
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', d))
import wikinames as W, deadlinks as D


class Names(unittest.TestCase):
    def pick(self, name, title, state='Maryland'):
        pg, _ = W.choose(name, state, 39.0, -77.0, [dict(title=title, extract='A park in %s.' % state, coords=[39.0, -77.0])])
        return pg and pg['title']

    def test_short_types_nicknames_and_slashes_find_the_article(self):
        self.assertEqual(self.pick('Rocky Gap Sp', 'Rocky Gap State Park'), 'Rocky Gap State Park')
        self.assertEqual(self.pick('Merkle Nrma', 'Merkle Natural Resources Management Area'), 'Merkle Natural Resources Management Area')
        self.assertEqual(self.pick('Edward "ted" and Pat Jones-confluence Point State Park', 'Jones-Confluence Point State Park', 'Missouri'), 'Jones-Confluence Point State Park')
        self.assertEqual(self.pick('Andy Guest/Shenandoah River State Park', 'Shenandoah River State Park', 'Virginia'), 'Shenandoah River State Park')

    def test_another_park_is_still_not_matched(self):
        self.assertIsNone(self.pick('Rocky Gap Sp', 'Cunningham Falls State Park'))


class Wrong(unittest.TestCase):
    PLACE = {'park': True, 'imgwiki': 'Raymond', 'sources': [{'title': 'Wikipedia: Raymond', 'url': 'https://en.wikipedia.org/wiki/Raymond'}, {'title': 'GBIF: x'}]}

    def test_a_page_about_something_else_is_wrong(self):
        self.assertEqual(D.wrong_sources(self.PLACE, lambda t: 'Raymond is a male given name.'), [0])
        self.assertEqual(D.wrong_sources(self.PLACE, lambda t: 'Raymond is a lake and park.'), [])
        self.assertEqual(D.wrong_sources(self.PLACE, lambda t: None), [])


if __name__ == '__main__': unittest.main()
