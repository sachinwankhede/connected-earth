"""#1413: a failed request in the data jobs is counted and reported, never read as 'no species'."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import draft, autogen


class Failures(unittest.TestCase):
    def test_getu_records_the_error_when_all_three_tries_fail(self):
        old = draft.fetch.fetch_text; calls = []
        def boom(*a, **k): calls.append(1); raise IOError('HTTP 400')
        draft.fetch.fetch_text = boom
        try:
            errs = []; self.assertIsNone(draft.getu('https://api.gbif.org/v1/occurrence/search?x=1', errs))
        finally: draft.fetch.fetch_text = old
        self.assertEqual(len(calls), 3); self.assertEqual(len(errs), 1); self.assertIn('HTTP 400', errs[0]); self.assertIn('api.gbif.org', errs[0])

    def test_getu_without_a_list_still_returns_none(self):
        old = draft.fetch.fetch_text
        draft.fetch.fetch_text = lambda *a, **k: (_ for _ in ()).throw(IOError('x'))
        try: self.assertIsNone(draft.getu('https://example.org/'))
        finally: draft.fetch.fetch_text = old

    def test_a_draft_with_failed_requests_says_search_failed_not_zero_species(self):
        d = {'park': {'id': 'p', 'name': 'P', 'lat': 1, 'lon': 1, 'kind': 'Forest', 'short': 'P'}, 'groups': {}, 'eats': {}, 'failed': 3, 'failed_first': 'api.gbif.org/v1/occurrence/search: HTTP 400'}
        out, rep = autogen.emit(d)
        self.assertIsNone(out); self.assertIn('search failed: 3 request(s) failed', rep['skipped']); self.assertIn('HTTP 400', rep['skipped'])
        d.pop('failed'); self.assertNotIn('search failed', autogen.emit(d)[1]['skipped'])


if __name__ == '__main__': unittest.main()
