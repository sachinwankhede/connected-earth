#!/usr/bin/env python3
"""updatespecies.py: change fields of existing species, group or resource rows through the row writer (lib/rows.py, #1214). Every data rule is checked at that one door; a refused change writes nothing for that row and is recorded in data/ledger/rows.json.
Usage: updatespecies.py --changes '[{"sid": "canis-lupus", "set": {"name": "Gray wolf"}}, ...]'  (a line {"sid", "set": {"stage": "pilot"}, "remove_nodes": true} also takes the species out of every main place, #1443) | --file changes.json  [--dry] [--out result.json]   (run from the repository root)
Many rows in one run: the lines that pass are applied and the refused ones are reported with the reason (one bad line does not block the others). Only the fields in rows.EDITABLE can change (not `sid`, R12).
Exit 0 when at least one line was applied or nothing needed changing, or a dry run; exit 1 when every line was refused or the input is wrong."""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import rows as R, creation_ledger


def parse(text):
    items = json.loads(text)
    if not isinstance(items, list) or not items: raise ValueError('give a non-empty JSON list of {"sid", "set"}')
    for i in items:
        if isinstance(i, dict) and i.get('sid') and i.get('retaxonomy') is True and 'set' not in i: continue   # {"sid", "retaxonomy": true}: look the row up in GBIF again
        if isinstance(i, dict) and i.get('sid') and isinstance(i.get('page'), str) and i['page'].strip() and 'set' not in i: continue   # {"sid", "page": "<Wikipedia title>"}: the right page and its summary
        if not isinstance(i, dict) or not i.get('sid') or not isinstance(i.get('set'), dict) or not i['set']: raise ValueError('each line needs "sid" and a non-empty "set" object (or "retaxonomy": true, or "page": a Wikipedia title): %r' % (i,))
    return items


def leave_main_places(root, sid, dry):
    """Setting `stage: pilot` on a row (owner 12 Dec, #1443: a species without a picture goes to pilot, it is not deleted): a main place may not use it, so its nodes leave every main place through the
    place writer (lib/places.py), with their links and evidence. A place that then falls below a floor goes back to pilot itself (missing data is allowed in pilot). Returns ([{place, status, pilot}], error or None);
    a place whose tip is this species is not touched and the line is refused (a tip cannot be dropped)."""
    import places as P
    pl = P.Places(root); out = []
    for pid, e in sorted(pl.places.items()):
        if e.get('stage') == 'pilot': continue
        ch, err = pl.without(pid, [sid])
        if err: return out, err
        if not ch: continue
        old = dict(e); r = pl.update(pid, ch, dry=dry); pilot = False
        if r['status'] == 'refused' and r.get('reason') in ('admission', 'place'):   # it would fall below a floor on main: it goes back to pilot
            r = pl.update(pid, dict(ch, stage='pilot'), dry=dry); pilot = True
        if r['status'] == 'refused': return out, 'place %s refused: %s' % (pid, '; '.join(r.get('errors') or [r.get('reason') or '']))
        if r['status'] == 'updated' and not dry:   # what left the place is kept, so regenerate can put it back (#1544)
            left = {n['id'] for n in ch['nodes']}
            pl.keep(pid, [n for n in old['nodes'] if n['id'] not in left], old.get('raw') or [], old.get('ev') or {})
        out.append({'place': pid, 'status': r['status'], 'pilot': pilot})
    return out, None


def retaxonomy(root, sid, dry, src=None):
    """{"sid", "retaxonomy": true} (owner 13 Dec: rows that came in before the add process have no taxonomy entry, so the evidence and genus jobs skip them): the taxonomy step of the add process (jobs/addspecies.py, the same decision as jobs/taxonomy.py) run again on the stored row, written to data/species/taxonomy.json only when GBIF gives an accepted match. A doubtful or missing match writes nothing and says why."""
    import addspecies as A
    row = R.Rows(root).tab.get(sid)
    if row is None: return {'kind': 'species', 'op': 'retaxonomy', 'status': 'refused', 'id': sid, 'dry': dry, 'errors': ['no row %r' % sid]}
    if row.get('sk') != 'taxon': return {'kind': 'species', 'op': 'retaxonomy', 'status': 'refused', 'id': sid, 'dry': dry, 'errors': ['taxonomy is for taxon rows only']}
    if row.get('tax'): return {'kind': 'species', 'op': 'retaxonomy', 'status': 'unchanged', 'id': sid, 'dry': dry}
    tax, why = (src or A.Sources()).taxonomy({'latin': row.get('latin') or '', 'tl': row.get('tl') or 0})
    if not tax: return {'kind': 'species', 'op': 'retaxonomy', 'status': 'refused', 'id': sid, 'dry': dry, 'errors': ['no accepted GBIF match: %s' % why]}
    if not dry:
        R.Rows(root).update(sid, {'tax': tax})   # the match is part of the species' own record (#1802)
    return {'kind': 'species', 'op': 'retaxonomy', 'status': 'updated', 'id': sid, 'dry': dry, 'match': '%s %s' % (tax.get('match'), tax.get('gname', '')), 'rank': tax.get('rank'), 'key': tax.get('key')}


def repage(root, sid, page, dry, src=None):
    """{"sid", "page": "<Wikipedia title>"} (17 Dec, #1600): a row whose page is a disambiguation page, a place or a neighbour never gets a summary (jobs/about.py and `species.py about` refuse such text). This sets the row's page and its summary together, with the add process's own steps (jobs/addspecies.py): the summary of the page after redirects, cleaned as `species.about()`; for a taxon it must name the species, and the page's Wikidata taxon name must be the row's Latin name. The raw extract goes to data/species/about.json under the page title, the clean text into the row."""
    import addspecies as A
    w = R.Rows(root, creation_ledger.Ledger('rows', root)); row = w.tab.get(sid)
    def refuse(why): return {'kind': 'row', 'op': 'page', 'status': 'refused', 'id': sid, 'dry': dry, 'errors': [why]}
    if row is None: return refuse('no row %r' % sid)
    s = src or A.Sources()
    text, raw, why = s.summary(page)
    if not text:
        if why == 'the page has no text' and hasattr(s, 'wm'):   # say what Wikipedia answered, so an empty page can be told from a failed request
            import urllib.parse
            d = s.wm.get('https://en.wikipedia.org/w/api.php?action=query&prop=extracts&exintro=1&explaintext=1&exsentences=2&redirects=1&format=json&titles=' + urllib.parse.quote(page))
            why += ' (Wikipedia answered: %s)' % json.dumps(d, ensure_ascii=False)[:300]
        return refuse('the page %r gives no summary: %s' % (page, why))
    if row.get('sk') == 'taxon':
        got = s.latin(page); mine = (row.get('latin') or '').strip().lower()
        same = bool(got) and got.strip().lower() == mine   # the page's Wikidata taxon name is the row's Latin name: the identity test (an extract that gives only the common name, as for the prairie rattlesnake, still passes)
        if got and not same: return refuse('the page %r is about %s, not %s' % (page, got, row.get('latin')))
        if not same and not A.names_species(text, row.get('latin')): return refuse('the summary of %r never names %s and Wikidata does not say it is that taxon: a genus or neighbouring page (it starts: %s)' % (page, row.get('latin'), text[:140]))
    changes = {'wiki': page, 'about': text}
    rev = s.revision(page) if hasattr(s, 'revision') else None   # the revision the sentence was read from (#1662); none answered: no aboutFrom, and the data check counts the row
    if isinstance(rev, int): import datetime; changes['aboutFrom'] = {'title': page, 'rev': rev, 'at': datetime.date.today().isoformat()}
    else: changes['aboutFrom'] = None
    r = w.update(sid, changes, dry=dry)
    return dict(r, op='page', summary=text[:120])


def run(root, items, dry=False, src=None):
    w = R.Rows(root, creation_ledger.Ledger('rows', root)); out = []
    for i in items:
        moved = []
        if 'set' not in i and (i.get('retaxonomy') is True or isinstance(i.get('page'), str)):
            out.append(retaxonomy(root, i['sid'], dry, src) if i.get('retaxonomy') is True else repage(root, i['sid'], i['page'].strip(), dry, src))
            if not dry: w = R.Rows(root, creation_ledger.Ledger('rows', root))   # both write the row themselves: a later line must start from what they wrote, or it takes the taxonomy away again
            continue
        if i['set'].get('stage') == 'pilot' and i.get('remove_nodes'):
            moved, err = leave_main_places(root, i['sid'], dry)
            if err: out.append({'kind': 'species', 'op': 'update', 'status': 'refused', 'id': i['sid'], 'dry': dry, 'errors': [err], 'places': moved}); continue
            if not dry: w = R.Rows(root, creation_ledger.Ledger('rows', root))   # the place writer rewrote the places: read the rows again
        ch = dict(i['set']); row = w.tab.get(i['sid']) or {}
        page = ch.get('wiki') or row.get('wiki') or ''
        if ch.get('name') and ch['name'] == page and 'nameFrom' not in ch:   # a name that is the page's own title is shown by that page (#1799): the data check fails a name with no record
            import datetime; ch['nameFrom'] = {'src': 'wikipedia-title', 'at': datetime.date.today().isoformat()}
        r = w.update(i['sid'], ch, dry=dry)
        if moved: r = dict(r, places=moved)
        out.append(r)
    return out


def main(argv=None, ask=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--changes'); ap.add_argument('--file'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    try: items = parse(open(a.file).read() if a.file else a.changes or '')
    except ValueError as ex: print('input error: %s' % ex); return 1
    res = run('.', items, a.dry)
    for r in res: print(json.dumps(r, ensure_ascii=False))
    if ask and not a.dry and any(r['status'] == 'updated' for r in res):   # a new Latin name drops the row's status (lib/rows.py): it is asked again in the same run, so the data is never left without it
        import conservation
        c, none, _, _ = conservation.fill('.', ask)
        print('conservation asked again: %d with a status, %d with none' % (c, none))
    n = {}; [n.__setitem__(r['status'], n.get(r['status'], 0) + 1) for r in res]
    print('summary: %s' % ', '.join('%d %s' % (v, k) for k, v in sorted(n.items())))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if n.get('refused', 0) == len(res) else 0


if __name__ == '__main__':
    import conservation
    sys.exit(main(ask=lambda names: conservation.sparql(conservation.query(names))))
