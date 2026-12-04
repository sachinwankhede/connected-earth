"""The evidence codes in the data and the texts the app has for them must be the same set (#1342): a code with no text shows "Source recorded", a text with no code is dead."""
import os, re, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import evidence_report


class Codes(unittest.TestCase):
    def test_the_app_has_a_text_for_every_evidence_code(self):
        src = open(os.path.join(ROOT, 'src', 'app', 'panel.js'), encoding='utf-8').read()
        m = re.search(r'var EVT = \{(.*?)\};', src, re.S)
        self.assertTrue(m, 'EVT not found in src/app/panel.js')
        keys = set(re.findall(r'(?:^|[,{\s])([a-z]{1,2}):\s*"', m.group(1)))
        self.assertEqual(keys, set(evidence_report.CODES) - {'none'})


if __name__ == '__main__': unittest.main()
