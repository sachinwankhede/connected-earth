#!/usr/bin/env python3
"""#1214: no job writes a row file directly. A row is created, changed or removed only through lib/rows.py (add, update, delete), so every data rule is checked at the one door.
This test fails when a new file writes a row (species.write_row, a row path written to) outside the files below. The files below are the known exceptions, each with the reason and where it goes."""
import os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ALLOWED = {
    'lib/rows.py': 'the row writer itself',
    'jobs/strictrows.py': 'the engine behind Rows.delete: removes a row with its nodes, diet, taxonomy and picture records (D1 to D4); called through the writer',
    'build/species.py': 'defines write_row (used by `about` and the legacy `split`); `pack` no longer creates rows: a species with no row stops it with a pointer to data-addspecies (#1214)',
    'jobs/rowtogenus.py': 'apply() converts a species or group row into a genus row with a NEW id (a delete and an add in one); a one-off, to be retired with its audit record (#1218)',
}
PATTERN = re.compile(r'write_row\(|species\.row_path\(|rows_dir\(')

found = {}
for d in ('lib', 'jobs', 'build'):
    for f in sorted(os.listdir(os.path.join(ROOT, d))):
        if not f.endswith('.py'): continue
        rel = '%s/%s' % (d, f)
        if PATTERN.search(open(os.path.join(ROOT, rel), encoding='utf-8').read()): found[rel] = True
extra = sorted(set(found) - set(ALLOWED))
assert not extra, 'these files write row files directly; go through lib/rows.py (add, update, delete): %s' % ', '.join(extra)
gone = sorted(set(ALLOWED) - set(found))
assert not gone, 'these files no longer write rows; take them off ALLOWED in tests/jobs/rows_writes_test.py: %s' % ', '.join(gone)
print('no direct row writes ok')
