#!/usr/bin/env python3
"""picture_records.py: one record file per item for the node and journey picture lists (#2020), the same shape the place pictures use (lib/place_pics.py): `<folder>/<first two letters of the id>/<id>.json`
holds {pic: credit row, large: file name} for that item (a node has no larger copy). Two jobs that store pictures for different items then write different files and never clash on one shared list.
`has(root, folder)` says whether the records exist; the writers read the old combined list until the first live commit writes every record and removes it."""
import json, os

NODES = ('photos', 'node-records'); JOURNEYS = ('photos', 'journey-records')


def path(root, folder, rid): return os.path.join(root, *folder, rid[:2], rid + '.json')


def has(root, folder): return os.path.isdir(os.path.join(root, *folder))


def read_all(root, folder):
    """{id: record} of every item that has one."""
    out = {}; base = os.path.join(root, *folder)
    for d in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        for f in sorted(os.listdir(os.path.join(base, d))):
            if f.endswith('.json'):
                with open(os.path.join(base, d, f), encoding='utf-8') as h: out[f[:-5]] = json.load(h)
    return out


def write_changed(root, folder, cur, saved, write_json):
    """Write the records of `cur` that differ from `saved`, and remove the records of items that left. `write_json(path, obj, indent)` is the writers' atomic writer."""
    os.makedirs(os.path.join(root, *folder), exist_ok=True)
    for rid, rec in cur.items():
        if saved.get(rid) != rec: write_json(path(root, folder, rid), rec, indent=1)
    for rid in set(saved) - set(cur):
        try: os.remove(path(root, folder, rid))
        except OSError: pass
