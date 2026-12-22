"""The CI change classifier: which checks each kind of change must run."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'build'))
from ci_changes import classify

class ChangeKinds(unittest.TestCase):
    def test_kinds(self):
        cases = [
            (['src/app.html'], (True, False, False)),
            (['src/app/map-state.js'], (True, False, False)),   # the pieces of the app (#257) count as app changes
            (['src/app/style.css'], (True, False, False)),
            (['build/build.py', 'docs/STATE.md'], (True, False, False)),
            (['tests/app/place.test.mjs'], (True, False, False)),
            (['.github/workflows/checks.yml'], (False, True, False)),
            (['.github/workflows/deploy.yml'], (False, True, False)),
            (['build/ci_changes.py', 'tests/jobs/ci_changes_test.py'], (False, False, True)),
            (['build/live_check.py', 'tests/jobs/live_check_test.py'], (False, False, True)),
            (['build/ci_changes.py', 'src/app.html'], (True, False, True)),
            (['data/places/yellowstone.json', 'photos/species_hosted.json'], (False, True, False)),
            (['tests/data/about.test.mjs'], (False, True, False)),
            (["jobs/summaries.py", "jobs/syncstep.sh"], (False, False, True)),
            (['tests/jobs/sync_test.py', 'build/state.py'], (False, False, True)),
            (['lib/photo_registry.py'], (False, True, True)),
            (['lib/place_photos.py'], (False, True, True)),   # any lib writer also runs the data validation and data tests (#887)
            (['build/status_page.py', 'build/data_status.py', 'src/status/index.html', 'tests/jobs/status_page_test.py'], (False, False, True)),   # the data status page is its own kind: its test runs with the job self-tests, not the data checks (owner, 21 Dec)
            (['build/schemas/photo-missing.schema.json'], (False, True, False)),   # a schema alone runs the data checks, not the browser suite
            (['docs/ARCHITECTURE.md', 'CLAUDE.md', '.github/workflows/data-about.yml', 'jobs/names.json', 'jobs/reports/x.md'], (False, False, False)),
            (['.github/workflows/readonly-header-check.yml', '.github/workflows/readonly-x.yml'], (False, False, False)),   # read-only workflows (#678): no checks needed
            (['.github/workflows/readonly-header-check.yml', 'src/app.html'], (True, False, False)),
            (['.github/workflows/perf-ab.yml', '.github/workflows/header-check.yml'], (True, False, False)),   # only the readonly- prefix is quiet
            (['data/places/a.json', 'src/app.html'], (True, True, False)),
            (['something/new.bin'], (True, False, False)),
        ]
        for paths, want in cases: self.assertEqual(classify(paths), want, paths)

if __name__ == '__main__': unittest.main()
