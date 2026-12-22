#!/usr/bin/env python3
"""ci_changes.py: decide which CI checks a change needs. Reads changed file paths on stdin (one per line) and prints
app=true|false, data=true|false, jobs=true|false (GitHub output lines).
  app  : the app itself changed (src, build, app tests, fonts, package files, root files, the pages workflow): everything runs.
  data : only data changed (data, photos, data tests, the schemas in build/schemas, the writers in lib) or the checks or deploy workflow itself (checks.yml, deploy.yml): validation, pack check, build, size budgets, data tests, one smoke test. A checks.yml or deploy.yml change gets this lighter run (the build steps run, the browser suite does not).
  jobs : the data status page builder and its test (build/status_page.py, data_audit.py, data_status.py, src/status), or a job script or shared lib changed (jobs/*.py, jobs/*.sh, lib, job tests, state/promote tools, this classifier, the live-site check): the job self-tests only.
  quiet files (docs, notes, the data-job workflows, workflows named readonly-*.yml (read-only: they only read or measure, never build, deploy, write or use secrets), job state files such as queue, names, reports, park lists) run nothing.
Anything not listed counts as app, so a new kind of file is never skipped by mistake."""
import fnmatch, sys

QUIET = ['docs/*', '*.md', '.github/workflows/data-*.yml', '.github/workflows/status.yml', '.github/workflows/readonly-*.yml', '.github/branches-to-delete.txt',
         'jobs/state_queue.txt', 'jobs/names.json', 'jobs/reports/*', 'jobs/nps/*', 'jobs/work/*']
JOBS = ['build/status_page.py', 'build/data_status.py', 'build/data_audit.py', 'src/status/*',   # the data status page is its own kind of change: only its builder and its test run, not the data checks (owner, 21 Dec)
        'jobs/*.py', 'jobs/*.sh', 'lib/*', 'tests/jobs/*', 'build/state.py', 'build/promote_check.py', 'build/ci_changes.py', 'build/live_check.py']
DATA = ['data/*', 'photos/*', 'tests/data/*', 'build/data_quality.py', 'build/schemas/*', 'lib/*',   # a writer in lib/ or a schema change runs the data validation and data tests too (#887): a record shape and its written contract must change together
        '.github/workflows/checks.yml', '.github/workflows/deploy.yml']

def match(path, patterns):
    return any(fnmatch.fnmatch(path, p) for p in patterns)

def classify(paths):
    app = data = jobs = False
    for p in paths:
        p = p.strip()
        if not p or match(p, QUIET): continue
        hit = False
        if match(p, JOBS): jobs = hit = True
        if match(p, DATA): data = hit = True
        if not hit: app = True
    return app, data, jobs

if __name__ == '__main__':
    a, d, j = classify(sys.stdin.read().splitlines())
    for k, v in (('app', a), ('data', d), ('jobs', j)): print('%s=%s' % (k, 'true' if v else 'false'))
