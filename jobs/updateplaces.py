#!/usr/bin/env python3
"""updateplaces.py: change fields of existing places through the place writer (lib/places.py, #1214). The place as it would be afterwards is checked at that one door; a refused change writes nothing for that row and is recorded in data/ledger/rows.json.
Usage: updateplaces.py --changes '[{"id": "akdenali", "set": {"blurb": "..."}}, ...]' | --file changes.json  [--dry] [--out result.json]   (run from the repository root)
Many places in one run: the lines that pass are applied and the refused ones are reported with the reason (one bad line does not block the others). Only the fields in places.EDITABLE can change (never the id).
Exit 0 when at least one line was applied or nothing needed changing, or a dry run; exit 1 when every line was refused or the input is wrong."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import places as PL


def parse(text):
    items = json.loads(text)
    if not isinstance(items, list) or not items: raise ValueError('give a non-empty JSON list of {"id", "set"}')
    for i in items:
        if isinstance(i, dict) and i.get('id') and i.get('hold') == 'unsupported' and 'set' not in i: continue   # {"id", "hold": "unsupported"}: species with no evidence go to data/held/ (#1601)
        if isinstance(i, dict) and i.get('id') and isinstance(i.get('drop_species'), list) and i['drop_species'] and 'set' not in i: continue   # {"id", "drop_species": [row ids]}: those rows leave this one place
        if isinstance(i, dict) and i.get('id') and i.get('drop_picture') == 'wrong' and 'set' not in i: continue   # {"id", "drop_picture": "wrong"}: the picture shows another place; it goes, and the place moves to pilot
        if isinstance(i, dict) and i.get('id') and isinstance(i.get('evidence'), dict) and i['evidence'] and 'set' not in i: continue   # {"id", "evidence": {row id: address}}: proof that a species already in the place occurs there
        if not isinstance(i, dict) or not i.get('id') or not isinstance(i.get('set'), dict) or not i['set']: raise ValueError('each line needs "id" and a non-empty "set" object (or "drop_species": [row ids]): %r' % (i,))
    return items


def wrong_pages(root, w, items, get):
    """{id: why} for lines that newly attach a Wikipedia page (a source address or `imgwiki`) that lib/sameplace.py says is not about the place (#2380). Pages already on the place are not re-judged."""
    import sameplace
    new = {}
    for i in items:
        old = w.places.get(i.get('id')); st = i.get('set')
        if old is None or not st: continue
        had = {sameplace.title_of(x.get('url')) for x in old.get('sources') or []} | {old.get('imgwiki')}
        t = [sameplace.title_of(x.get('url')) for x in st.get('sources') or []] + [st.get('imgwiki')]
        t = [x for x in t if x and x not in had]
        if t: new[i['id']] = (dict(old, **st), t)
    if not new: return {}
    try: found = sameplace.pages([x for _, t in new.values() for x in t], get)
    except Exception as ex: return {pid: 'Wikipedia did not answer (%s), so the page is not checked' % ex for pid in new}   # refused, to be run again
    out = {}
    for pid, (place, titles) in new.items():
        o = os.path.join(root, 'data', 'outlines', pid + '.json'); outline = json.load(open(o)) if os.path.exists(o) else None
        for t in titles:
            why = sameplace.why_not(place, found[t], outline, asked=t) if t in found else 'Wikipedia did not answer for it'
            if why: out[pid] = '%s: %s' % (t, why); break
    return out


def _get(url):
    import fetch
    return fetch.fetch_json(url, headers={'User-Agent': 'ConnectedEarth/1.0 (https://connected-earth-5ps.pages.dev/; data job)'})


def run(root, items, dry=False, get=None):   # get: the web reader for the same-place check; main() passes it, so callers that change no page need none
    w = PL.Places(root)
    before = _used(root) if not dry else set()
    bad = wrong_pages(root, w, items, get) if get else {}
    refused = [PL._res('update', 'refused', p, dry, reason='sameplace', errors=[why]) for p, why in bad.items()]
    items = [i for i in items if not (i.get('set') and i.get('id') in bad)]
    out = [add_evidence(root, w, i['id'], i['evidence'], dry) if i.get('evidence') else drop_picture(root, w, i['id'], dry) if i.get('drop_picture') else hold(root, w, i['id'], dry) if i.get('hold') else w.drop_species(i['id'], i['drop_species'], dry=dry) if 'set' not in i else w.update(i['id'], i['set'], dry=dry, area=i.get('area')) for i in items]
    if not dry and any(r.get('held') or r.get('status') == 'updated' for r in out): _unused_to_pilot(root, before)
    return out + refused


def hold(root, w, pid, dry=False):
    """Hold the species of one place that a sighting search shows nothing for. A failed search holds nothing (#2476: Wrangel, 8 species held on a 400 answer)."""
    o = os.path.join(root, 'data', 'outlines', pid + '.json'); keep = frozenset()
    if pid in w.places and os.path.exists(o):
        import regenerate
        keep = regenerate.not_shown_absent(w.places[pid], json.load(open(o)).get('r'), root)
    return w.hold_unsupported(pid, dry=dry, keep=keep)


def add_evidence(root, w, pid, ev, dry=False):
    """Record an en.wikipedia.org page as proof that a species already in the place occurs in its area, for one GBIF cannot show under the row's own name (a subspecies GBIF files as a synonym). The agent reads the page first; GBIF records stay the sighting job's to write."""
    import place_inputs
    if pid not in w.places: return PL._res('evidence', 'refused', pid, dry, reason='no such place', errors=['no place %r' % pid])
    have = place_inputs.species_of(w.places[pid], w.tab)
    bad = ['%s: %s' % (s, 'not in this place' if s not in have else 'give an https://en.wikipedia.org/wiki/ address') for s, u in ev.items() if s not in have or not str(u).startswith('https://en.wikipedia.org/wiki/')]
    if bad: return PL._res('evidence', 'refused', pid, dry, reason='evidence', errors=bad)
    if not dry: pi = place_inputs.PlaceInputs(root); pi.add_area(pid, ev); pi.commit()
    return PL._res('evidence', 'updated', pid, dry)


def drop_picture(root, w, pid, dry=False):
    """A wrong picture comes off a place, and a place without a picture is not main (owner 23 Dec): it moves to pilot first, so a refused move (a journey stops there) removes nothing. The miss is recorded as `wrongpage`, which holds the picture job off that page."""
    import place_photos
    pics = place_photos.PlacePhotos(root)
    if pid not in pics.pics: return PL._res('drop_picture', 'refused', pid, dry, reason='no picture', errors=['%r has no picture' % pid])
    if w.places.get(pid, {}).get('stage') != 'pilot':
        r = w.update(pid, {'stage': 'pilot'}, dry=dry)
        if r['status'] != 'updated': return r
    if not dry: pics.remove(pid, 'wrongpage', 'wikipedia'); pics.commit()
    return PL._res('drop_picture', 'updated', pid, dry)


def _used(root):
    return {n.get('sp') for p in PL.Places(root).places.values() for n in p.get('nodes') or []}


def _unused_to_pilot(root, before):
    """A row that a place used before this run and no place uses after it (a hold, a drop of a genus row) moves to pilot (R10, owner 12 Dec, #1443); it comes back to main with the place that takes it again. A row that was already unused (a new row waiting for its place) is left alone."""
    import rows, species
    gone = before - _used(root)
    w = rows.Rows(root)
    for sid, r in sorted(species.table(root).items()):
        if r.get('sid') and sid in gone and r.get('stage') != 'pilot': w.update(sid, {'stage': 'pilot'})


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--changes'); ap.add_argument('--file'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    try: items = parse(open(a.file).read() if a.file else a.changes or '')
    except ValueError as ex: print('input error: %s' % ex); return 1
    res = run('.', items, a.dry, get=_get)
    if any(r['status'] == 'updated' for r in res):   # a change that leaves a node picture for a concept no place shows takes it away, as a delete does (#1383, #1600)
        import deleteplaces; gone = deleteplaces.drop_orphan_node_pictures('.', a.dry)
        if gone: print(json.dumps({'kind': 'cleanup', 'node_pictures': gone, 'dry': a.dry}))
        if not a.dry:   # a hold takes nodes away: the job that changes a web writes its record, or the validator fails the pull request (#1617)
            import place_inputs; place_inputs.stamp('.')
    if not a.dry:   # an outline follows a point that moved and still lies inside it (#1862); one that no longer fits stays on the validator's list
        import outline_records; rec = outline_records.OutlineRecords('.'); fol = rec.follow_points()
        if fol: rec.commit(); print(json.dumps({'kind': 'outlines', 'followed_point': fol}))
    for r in res: print(json.dumps(r, ensure_ascii=False))
    n = {}; [n.__setitem__(r['status'], n.get(r['status'], 0) + 1) for r in res]
    print('summary: %s' % ', '.join('%d %s' % (v, k) for k, v in sorted(n.items())))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if res and all(r['status'] == 'refused' and r.get('op') != 'hold' for r in res) else 0   # a refused hold changes nothing and must not throw away the outlines found in the same run


if __name__ == '__main__': sys.exit(main())
