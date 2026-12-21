#!/usr/bin/env python3
"""The deploy stages the site with build/pages_payload.py: it must pass on a fresh build, so a change to the data folders cannot break the deploy unnoticed (it did on 3 Nov, #320)."""
import os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not (os.path.exists(os.path.join(ROOT, 'index.html')) and os.path.isdir(os.path.join(ROOT, 'api', 'places', 'main'))):
    print('skipped: the build has not run'); sys.exit(0)
r = subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'pages_payload.py')], capture_output=True, text=True)
assert r.returncode == 0, 'pages_payload.py failed: ' + (r.stdout + r.stderr)[-400:]
# #2020: the place picture list the app reads is assembled from the place records, so it must hold exactly what they hold, and every larger copy they name must be staged
import json
sys.path.insert(0, os.path.join(ROOT, 'lib')); import place_pics
want = place_pics.load(ROOT); staged = os.path.join(ROOT, 'dist', 'pages')
got = json.load(open(os.path.join(staged, 'photos', 'places', 'places.json'), encoding='utf-8'))
assert got == want['pics'], 'the staged photos/places/places.json differs from the place records'
missing = [n for n in set(want['large'].values()) if not os.path.exists(os.path.join(staged, 'photos', 'places-lg', n))]
assert not missing, 'larger place pictures not staged: %s' % missing[:5]
print('ok')
