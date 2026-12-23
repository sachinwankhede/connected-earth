#!/usr/bin/env python3
"""No article, no story; a source is recorded only for a page that was read (owner 23 Dec)."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import gemini_stories as g

HEAD = '## 4. Wikipedia text\n'
def block(title, text, rev=''): return '### %s\nSource: <https://en.wikipedia.org/wiki/%s> (CC BY-SA), retrieved 2026-12-23.%s\n\n%s\n\n' % (title, title, rev, text)


class Test(unittest.TestCase):
    def test_a_page_not_there_is_not_read(self):
        self.assertIsNone(g.article_read(HEAD + block('Gone', '(not retrieved)') + '## 5. Feeding links\nrows'))
        self.assertIsNone(g.article_read(HEAD + '## 5. Feeding links\nrows'))

    def test_the_first_page_with_text_is_named(self):
        self.assertEqual(g.article_read(HEAD + block('Gone', '(not retrieved)') + block('Real', 'A park.\n== History ==\nOld.', ' Revision 7.') + '## 5. x'), ('Real', 7))


if __name__ == '__main__': unittest.main()
