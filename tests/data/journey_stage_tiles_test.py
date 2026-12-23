"""Journeys are counted in the section of their own stage (owner, 23 Dec)."""
import json, os, subprocess, sys, tempfile, unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')


class JourneyStageTiles(unittest.TestCase):
    def test_main_and_pilot_journeys_are_counted_apart(self):
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'status_page.py'), out], check=True, capture_output=True)
            d = json.load(open(os.path.join(out, 'status', 'audit.json'), encoding='utf-8'))
        stages = [json.load(open(os.path.join(ROOT, 'data', 'journeys', f), encoding='utf-8')).get('stage') for f in os.listdir(os.path.join(ROOT, 'data', 'journeys')) if f.endswith('.json') and f != 'config.json']
        for st, n in (('main', sum(1 for s in stages if s != 'pilot')), ('pilot', stages.count('pilot'))):
            got = [r['count'] for r in d['fieldTables'][st]['Journeys']] if 'fieldTables' in d else [r['count'] for r in d['tables'][st]['Journeys']]
            self.assertEqual(got, [n, n] if n else [], st)


if __name__ == '__main__':
    unittest.main()
