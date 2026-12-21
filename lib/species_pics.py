#!/usr/bin/env python3
"""species_pics.py: read the species pictures by species id, from either shape (docs/DATA-PLAN.md, "Species pictures", phase 2; #934).

Until the migration (phase 3) the pictures are title-keyed lists (`photos/species.json`, `species_hosted.json`, `species_metadata.json`, `species_large.json`, `species_medium.json`,
`species_missing.json`); after it they are `photos/species_pictures.json` and friends, keyed by `sid` (lib/species_photos.py). `load(root)` returns the same thing from both: one row per
`sid` that has a picture, so a consumer never needs to know which shape is on disk. Reading the old shape gives every species row whose Wikipedia title is in the lists its own entry
(a title shared by two species gives each of them the picture, which is what the build showed before); the migration writes exactly that. Read only."""
import glob, json, os


def _read(root, *parts):
    p = os.path.join(root, *parts)
    if not os.path.exists(p): return None
    with open(p) as f: return json.load(f)


def rows(root='.'):
    """Every species row of data/species/rows (sid, latin, name, wiki), sorted by sid."""
    out = []
    for f in glob.glob(os.path.join(root, 'data', 'species', 'rows', '*', '*.json')):
        with open(f) as h: r = json.load(h)
        out.append({k: r.get(k) for k in ('sid', 'latin', 'name', 'wiki')})
    return sorted(out, key=lambda r: r['sid'])


RECORDS = ('photos', 'species-records')   # #2017: one file per species, photos/species-records/<first two letters of sid>/<sid>.json = {pic: credit row, medium: file, large: file} (a key only when it exists)


def has_records(root='.'): return os.path.isdir(os.path.join(root, *RECORDS))


def read_records(root='.'):
    """{sid: record}: every species' picture record, read from its own file."""
    out = {}
    for f in glob.glob(os.path.join(root, *RECORDS, '*', '*.json')):
        with open(f) as h: out[os.path.basename(f)[:-5]] = json.load(h)
    return out


def split_records(recs):
    """({sid: credit row}, {sid: medium file}, {sid: large file}) from {sid: record}: the same three lists the writer and the build work with."""
    return ({s: r['pic'] for s, r in recs.items() if 'pic' in r}, {s: r['medium'] for s, r in recs.items() if 'medium' in r}, {s: r['large'] for s, r in recs.items() if 'large' in r})


def new_shape(root='.'): return has_records(root) or os.path.exists(os.path.join(root, 'photos', 'species_pictures.json'))   # the old combined list is read until the records are written (#2017)


def load(root='.', titles=None):
    """{'pics': {sid: row}, 'medium': {sid: file}, 'large': {sid: file}, 'missing': {sid: entry}, 'titles': {title: row}, 'title_large': {title: file}, 'title_medium': {title: file}, 'shape': 'sid'|'title'}. `titles` (old shape only) is {sid: [titles a species is shown under on the places, e.g. from
    the nodes' wiki and canonicalWiki]}: the old build looked a species' picture up under those, its Latin name first, so a species' row is the first of them that has a picture. The `titles` and
    `title_large` results are the same pictures by Wikipedia title, for the journeys, which still name a picture by title (every hosted title in the old shape). A row is the credit row ({a, l, lu, p, ...}) plus
    `f` (the picture file name: the 192 px file in species-md since #1188, the 96 px file in species/ before), `wiki` (the title the picture was found under), `page` (the Wikipedia page the species page links to) and `u` (the source path the larger copies
    are made from; a job that stores a picture in the new shape sets both)."""
    if new_shape(root):
        if has_records(root): pics, medium, large = split_records(read_records(root))
        else: pics, medium, large = _read(root, 'photos', 'species_pictures.json'), _read(root, 'photos', 'species_medium.json') or {}, _read(root, 'photos', 'species_large.json') or {}
        d = {'pics': pics, 'medium': medium, 'large': large, 'missing': _read(root, 'photos', 'species_missing.json') or {}, 'shape': 'sid'}
        d['titles'] = by_title(d['pics']); d['title_large'] = {}; d['title_medium'] = {}
        for sid in sorted(d['pics']):
            if d['large'].get(sid) == d['pics'][sid]['f']: d['title_large'].setdefault(d['pics'][sid].get('wiki'), d['pics'][sid]['f'])
            if d['medium'].get(sid) == d['pics'][sid]['f']: d['title_medium'].setdefault(d['pics'][sid].get('wiki'), d['pics'][sid]['f'])
        return d
    man = _read(root, 'photos', 'species.json') or {}; hosted = _read(root, 'photos', 'species_hosted.json') or {}; meta = _read(root, 'photos', 'species_metadata.json') or {}
    med = _read(root, 'photos', 'species_medium.json') or {}; lg = _read(root, 'photos', 'species_large.json') or {}; miss = _read(root, 'photos', 'species_missing.json') or {}
    out = {'pics': {}, 'medium': {}, 'large': {}, 'missing': {}, 'shape': 'title'}
    out['titles'] = {t: dict(meta.get(t) or {}, f=hosted[t], wiki=t, **({'u': man[t][0], 'page': man[t][1]} if t in man else {})) for t in sorted(hosted)}
    out['title_large'] = {t: lg[t] for t in sorted(hosted) if lg.get(t) == hosted[t]}; out['title_medium'] = {t: med[t] for t in sorted(hosted) if med.get(t) == hosted[t]}
    for r in rows(root):
        # the title the old build looked a species' picture up under: its Latin name first, then the titles of its place nodes, then its row title (#934: 'Canis lupus' and 'Gray wolf' can carry different pictures)
        cands = sorted(set((titles or {}).get(r['sid'], ())), key=lambda x: (x != r['latin'], x)) or [r['latin'], r['wiki']]
        cands = list(dict.fromkeys(cands + [r['latin'], r['wiki']]))
        t = next((x for x in cands if x in hosted), None) or next((x for x in cands if x in miss), r['wiki'])
        if t in hosted:
            e = dict(meta.get(t) or {}); e['f'] = hosted[t]; e['wiki'] = t
            if t in man: e['u'] = man[t][0]; e['page'] = man[t][1]
            out['pics'][r['sid']] = e
            if t in med: out['medium'][r['sid']] = med[t]
            if t in lg: out['large'][r['sid']] = lg[t]
        elif t in miss: out['missing'][r['sid']] = miss[t]
    return out


CREDIT = ('a', 'l', 'lu', 'p')   # the credit fields of a row; everything else (f, wiki, page, u) is bookkeeping


def credit(row):
    """The credit of a picture as the app and the species file carry it: the credit fields the row has."""
    return {k: row[k] for k in row if k not in ('f', 'wiki', 'page', 'u', 'src')}


def by_title(pics):
    """{title: row} from the by-sid rows, for the code that still looks a picture up by Wikipedia title (the journeys' covers and ends). A title shared by several species gives the row of the first sid in
    order; a consumer that knows the species uses its own sid instead."""
    out = {}
    for sid in sorted(pics): out.setdefault(pics[sid].get('wiki'), pics[sid])
    out.pop(None, None); return out


def legacy_lists(root='.', d=None):
    """The four title-keyed lists (`species`, `species_hosted`, `species_metadata`, `species_large`) as the old shape had them, from either shape, for the code that still wants them (the fixture maker, #934)."""
    d = d or load(root); t = d['titles']
    return {'species': {k: [r.get('u', ''), r.get('page') or k] for k, r in t.items()}, 'species_hosted': {k: r['f'] for k, r in t.items()},
            'species_metadata': {k: credit(r) for k, r in t.items() if credit(r)}, 'species_large': dict(d['title_large'])}
