#!/usr/bin/env python3
"""place_pics.py: the one reader for place pictures (#2020). Each place keeps its picture record in its own file, `photos/place-records/<first two letters of id>/<id>.json` = {pic: credit row, large: file name} (a key only when it exists), written only by lib/place_photos.py. Until the move is done the old combined lists `photos/places/places.json` and `photos/places_large.json` are read instead (the first live run of the place picture job writes the records and removes them). `load(root)` returns the same two lists every reader worked with before: {'pics': {place id: credit row}, 'large': {place id: file}}."""
import glob, json, os

RECORDS = ('photos', 'place-records')
OLD_PICS = ('photos', 'places', 'places.json'); OLD_LARGE = ('photos', 'places_large.json')


def has_records(root='.'): return os.path.isdir(os.path.join(root, *RECORDS))


def record_path(root, pid): return os.path.join(root, *RECORDS, pid[:2], pid + '.json')


def read_records(root='.'):
    """{place id: record}: every place's picture record, read from its own file."""
    out = {}
    for f in glob.glob(os.path.join(root, *RECORDS, '*', '*.json')):
        with open(f, encoding='utf-8') as h: out[os.path.basename(f)[:-5]] = json.load(h)
    return out


def split_records(recs):
    """({place id: credit row}, {place id: large file}) from {place id: record}."""
    return ({p: r['pic'] for p, r in recs.items() if 'pic' in r}, {p: r['large'] for p, r in recs.items() if 'large' in r})


def _read(root, parts):
    p = os.path.join(root, *parts)
    if not os.path.exists(p): return {}
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except ValueError: return {}


def load(root='.'):
    """{'pics': {place id: credit row}, 'large': {place id: file}}: from the records, else from the old combined lists."""
    if has_records(root):
        pics, large = split_records(read_records(root)); return {'pics': pics, 'large': large}
    return {'pics': _read(root, OLD_PICS), 'large': _read(root, OLD_LARGE)}


def pictured(root, pid, title=None):
    """True when the place has a stored picture: its record, or its row in the old list (keyed by place id or, in the oldest shape, by its Wikipedia title)."""
    if has_records(root): return os.path.exists(record_path(root, pid)) and 'pic' in json.load(open(record_path(root, pid), encoding='utf-8'))
    man = _read(root, OLD_PICS); return pid in man or (title or '\0') in man
