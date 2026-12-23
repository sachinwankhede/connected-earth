import os, sys, unittest
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', d))
import identity, identitycheck, rowtitles

PAGE = lambda text: (lambda url: {'query': {'pages': {'1': {'extract': text}}}})


class Genus(unittest.TestCase):
    rows = [{'sid': 'a', 'latin': 'Coula edulis', 'wiki': 'Coula'}]
    res = {'a': ['Q1', 'G', 'Coula', 'taxon', '']}

    def test_the_only_species_of_its_genus_keeps_the_genus_page(self):
        got = identity.single_species(self.rows, self.res, {'G': 'genus'}, PAGE('Coula is a monotypic genus of trees.'))
        self.assertEqual(got, ['a'])
        ident = {'ranks': {'G': 'genus'}, 'rows': self.res, 'single': got}
        self.assertEqual(identitycheck.mismatches({'a': self.rows[0]}, ident), {})

    def test_a_genus_with_more_species_is_still_listed(self):
        self.assertEqual(identity.single_species(self.rows, self.res, {'G': 'genus'}, PAGE('Coula is a genus in a monotypic family.')), [])


class Names(unittest.TestCase):
    def test_a_database_code_is_not_a_name(self): self.assertFalse(rowtitles.usable('Species code: Aa'))

    def test_a_redirect_name_is_applied_with_the_page_as_its_source(self):
        rows = [{'id': 'a', 'name': 'Lymantria dispar', 'name_breaks_rule': True}]
        got = rowtitles.rename_lines(rows, {'a': ['change', 'Spongy moth', 'article redirect Spongy moth']}, today='2026-12-23')
        self.assertEqual(got[0]['set']['nameFrom'], {'src': 'wikipedia-title', 'link': 'https://en.wikipedia.org/wiki/Spongy_moth', 'at': '2026-12-23'})


if __name__ == '__main__': unittest.main()
