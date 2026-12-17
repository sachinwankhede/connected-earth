#!/usr/bin/env python3
"""jobs/rowids_scan.py (#1706): the read-only scan finds a row id as a key, a value and one side of an `a>b` key, and a node id that only looks like a row id is reported under its own slot."""
import json, os, sys, tempfile, io, contextlib
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'jobs'))
import rowids_scan as S
def w(r, rel, o):
    p = os.path.join(r, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(json.dumps(o))
with tempfile.TemporaryDirectory() as r:
    w(r, 'data/species/rows/ab/abc-def.json', {'sid': 'abc-def'}); w(r, 'data/nodes/rows/su/sun.json', {'sid': 'sun'})
    w(r, 'data/places/p1.json', {'nodes': [{'id': 'sun', 'sp': 'sun'}, {'id': 'x', 'sp': 'abc-def'}], 'raw': [['sun', 'x']], 'ev': {'sun>x': ['gs']}})
    S.ROOT = r
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): S.main()
    out = buf.getvalue()
    assert 'row ids: 2' in out, out
    assert '.nodes[].sp' in out and '.nodes[].id' in out and '.raw[][]' in out and '.ev{key}' in out, out   # the node id slot is its own line, apart from the row slot
print('ok')
