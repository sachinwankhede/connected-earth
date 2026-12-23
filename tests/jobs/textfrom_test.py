#!/usr/bin/env python3
"""jobs/textfrom.py (#1941): the stamping lines for every place with text."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import textfrom

B = 'Species recorded near the park, linked by recorded feeding.'; N = 'Built automatically, not checked by a person. More.'

class TextFrom(unittest.TestCase):
    def test_lines(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'places'))
        def w(pid, **kw): json.dump(dict({'id': pid}, **kw), open(os.path.join(d, 'data', 'places', pid + '.json'), 'w'))
        w('a1', auto=True, blurb=B, notes=N)                                                           # the template
        w('a2', auto=True, blurb=B, notes='The story and why it matters come from the article.')      # changed later
        w('a3', auto=True, blurb=B, notes=N, textFrom={'rule': 'autogen-v1', 'at': '2026-12-20'})      # already has it
        w('h1', blurb='Hand written.', notes='x')                                                       # hand-written: `written` too (#2117)
        w('a4', auto=True)                                                                              # no text at all
        out = textfrom.lines(d, '2026-12-21')
        self.assertEqual(out, [{'id': 'a1', 'set': {'textFrom': {'rule': 'autogen-v1', 'at': '2026-12-21'}}}, {'id': 'a2', 'set': {'textFrom': {'rule': 'written', 'at': '2026-12-21'}}}, {'id': 'h1', 'set': {'textFrom': {'rule': 'written', 'at': '2026-12-21'}}}])
        self.assertEqual(len(textfrom.lines(d, '2026-12-21', limit=1)), 1)

if __name__ == '__main__': unittest.main()
