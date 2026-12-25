"""The candidate finder prints its candidates to the log, one JSON line each (the run summary cannot be read through the API)."""
import os, unittest
SRC = open(os.path.join(os.path.dirname(__file__), '..', '..', 'jobs', 'worldparks.py'), encoding='utf-8').read()

class LogTests(unittest.TestCase):
    def test_every_new_candidate_is_printed_to_stderr(self):
        self.assertIn("print('CANDIDATE ' + json.dumps(", SRC)
        self.assertIn('file=sys.stderr)', SRC.split("print('CANDIDATE '")[1].split('\n')[0])
        self.assertIn('urllib.parse', SRC.split('def ', 1)[0])

if __name__ == '__main__': unittest.main()
