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
    PLACE = {'park': True, 'name': 'Raymond State Park', 'imgwiki': 'Raymond', 'sources': [{'title': 'Wikipedia: Raymond', 'url': 'https://en.wikipedia.org/wiki/Raymond'}, {'title': 'GBIF: x'}]}

    def test_a_page_about_something_else_is_wrong(self):
        self.assertEqual(D.wrong_sources(self.PLACE, lambda t: 'Raymond is a male given name.'), [0])
        self.assertEqual(D.wrong_sources(self.PLACE, lambda t: 'Raymond is a lake and park.'), [])
        self.assertEqual(D.wrong_sources(self.PLACE, lambda t: None), [])

    def test_a_page_with_exactly_the_name_can_still_be_wrong(self):
        place = {'park': True, 'name': 'Pickett', 'sources': [{'title': 'Wikipedia: Pickett', 'url': 'https://en.wikipedia.org/wiki/Pickett'}]}
        self.assertEqual(D.wrong_sources(place, lambda t: 'Pickett is a surname.'), [0])

    def test_species_and_own_articles_are_kept(self):
        for name, title, text in (('Bandelier National Monument', 'Bandelier National Monument', 'A United States national monument.'),
                                  ('Monarch Butterfly Biosphere Reserve', 'Monarch butterfly', 'The monarch is a milkweed butterfly species.'),
                                  ('Kruger National Park', 'Impala', 'The impala is a medium-sized antelope.'),
                                  ('Western Caucasus', 'Western Caucasus', 'A World Heritage site.'),
                                  ('Independence Rock', 'Independence Rock', 'A large granite rock.')):
            place = {'park': True, 'name': name, 'sources': [{'title': 'Wikipedia: ' + title, 'url': 'https://en.wikipedia.org/wiki/' + title.replace(' ', '_')}]}
            self.assertEqual(D.wrong_sources(place, lambda t: text), [], title)


if __name__ == '__main__': unittest.main()
