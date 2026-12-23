import os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'jobs')); sys.path.insert(0, os.path.join(ROOT, 'lib')); sys.path.insert(0, os.path.join(ROOT, 'build'))
import story_batch as S


class Revision(unittest.TestCase):   # #1795: the story record keeps the page version the research text was read from
    def test_the_revision_is_read_from_the_research_text(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'research'))
        open(os.path.join(d, 'research', 'p.md'), 'w').write('### Park\nSource: <https://en.wikipedia.org/wiki/Park> (CC BY-SA), retrieved 2026-12-22. Revision 1234567.\n\ntext')
        self.assertEqual(S.research_revision(d, 'p'), 1234567)

    def test_no_revision_in_the_text_or_no_text_gives_none(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'research'))
        open(os.path.join(d, 'research', 'q.md'), 'w').write('### Park\nSource: <x> retrieved 2026-12-22.\n')
        self.assertIsNone(S.research_revision(d, 'q')); self.assertIsNone(S.research_revision(d, 'nope')); self.assertIsNone(S.research_revision(None, 'p'))

    def test_the_source_entry_gives_the_revision_when_the_research_text_has_none(self):
        import json
        f = os.path.join(tempfile.mkdtemp(), 'p.json')
        json.dump({'sources': [{'url': 'https://en.wikipedia.org/wiki/Park_A', 'rev': 77, 'at': '2026-12-22'}]}, open(f, 'w'))
        self.assertEqual(S.source_revision(f, 'Park A'), 77)
        self.assertIsNone(S.source_revision(f, 'Other Page')); self.assertIsNone(S.source_revision(f + '.no', 'Park A'))


if __name__ == '__main__': unittest.main()
