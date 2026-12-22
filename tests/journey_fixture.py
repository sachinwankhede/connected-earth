"""Test helper (#2020): journey pictures are one record per journey (photos/journey-records/<xx>/<id>.json = {pic, large}); this writes them the way the old combined lists were written."""
import json, os, shutil


def put_journeys(root, pics, large=None):
    """Make the journey records exactly `pics` ({id: credit row}) and `large` ({id: file}); an empty call makes the (empty) records folder, which is what marks the pictures as keyed by id."""
    d = os.path.join(root, 'photos', 'journey-records'); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    for jid in set(pics) | set(large or {}):
        rec = {k: v for k, v in (('pic', pics.get(jid)), ('large', (large or {}).get(jid))) if v is not None}
        os.makedirs(os.path.join(d, jid[:2]), exist_ok=True); json.dump(rec, open(os.path.join(d, jid[:2], jid + '.json'), 'w'))
