#!/usr/bin/env python3
"""recheck.py about|conservation [--dry] [--max N] [--root DIR]: give the OLD values the source record the new writers give (owner 18 Dec, #1662, item #1792).
about: each Wikipedia sentence in data/species/about.json is read again. Still the start of the page's introduction: its revision and today's date go into
  data/species/about_source.json (lib/speciessource.py). Different, or no page: NOT overwritten, listed in data/audit/about_recheck.json for a person. The same read also checks that
  each species row's name appears in its page (title or introduction); the others are listed in data/audit/name_recheck.json.
conservation: each status in data/species/conservation.json is asked of Wikidata again (as jobs/conservation.py). Same: its `at` is today. Different or gone: NOT overwritten, listed in data/audit/conservation_recheck.json.
Resumable: only values with no revision / no date are read, at most --max a run. --dry writes nothing and prints the counts and up to 10 examples of each kind."""
import json, os, sys, time, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'lib')); sys.path.insert(0, os.path.join(ROOT, 'build')); sys.path.insert(0, HERE)
import speciessource as ss

def _norm(t): return ' '.join((t or '').split())

def _load(path, default):
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else default

def _save(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, indent=0, sort_keys=True); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)

URL = 'https://en.wikipedia.org/w/api.php?action=query&prop=extracts|revisions&rvprop=ids&exintro=1&explaintext=1&exlimit=20&redirects=1&format=json&titles='

def recheck_about(root, get, today, limit=0, dry=True, rows=None):
    """(counts, examples). `get` is the polite client's get; `rows` is the species table {sid: row} (default: read from root)."""
    import species
    rows = species.table(root) if rows is None else rows
    about = _load(os.path.join(root, 'data', 'species', 'about.json'), {}); have = _load(ss.path(root), {})
    todo = [t for t in sorted(about) if not isinstance((have.get(t) or {}).get('rev'), int)]
    if limit: todo = todo[:limit]
    names = {}
    for sid, r in rows.items():
        if r.get('wiki') and r.get('name'): names.setdefault(r['wiki'], []).append((sid, r['name']))
    counts = {'same': 0, 'differs': 0, 'no page': 0, 'no answer': 0, 'name not in page': 0}; ex = {k: [] for k in counts}
    stamps, flagged, badnames = {}, {}, {}
    for i in range(0, len(todo), 20):
        b = todo[i:i + 20]; d = get(URL + urllib.parse.quote('|'.join(b)))
        q = (d or {}).get('query')
        if not q:
            counts['no answer'] += len(b); continue
        redir = {}
        for k in ('normalized', 'redirects'):
            for r in q.get(k, []): redir[r['from']] = r['to']
        pages = {p['title']: p for p in q.get('pages', {}).values()}
        for t in b:
            y = t
            while y in redir and redir[y] != y: y = redir[y]
            p = pages.get(y)
            if not p or 'missing' in p:
                counts['no page'] += 1; flagged[t] = {'why': 'no page', 'stored': about[t][:120]}; ex['no page'].append(t); continue
            intro = _norm(p.get('extract')); rev = ((p.get('revisions') or [{}])[0]).get('revid')
            if not isinstance(rev, int):
                counts['no answer'] += 1; continue
            if intro.startswith(_norm(about[t])) and _norm(about[t]):   # the stored first sentences are still the start of the introduction
                counts['same'] += 1; stamps[t] = rev
                for sid, name in names.get(t, []):
                    if name.lower() not in (y + ' ' + intro).lower(): counts['name not in page'] += 1; badnames[sid] = {'name': name, 'page': t, 'at': today}; ex['name not in page'].append('%s: %s' % (t, name))
            else:
                counts['differs'] += 1; flagged[t] = {'why': 'differs', 'stored': about[t][:160], 'now': intro[:160], 'rev': rev}; ex['differs'].append(t)
    if not dry:
        ss.stamp_many(root, stamps, today)
        a = os.path.join(root, 'data', 'audit', 'about_recheck.json'); cur = _load(a, {}); cur.update(flagged); _save(a, {t: dict(v, at=today) for t, v in cur.items()})
        n = os.path.join(root, 'data', 'audit', 'name_recheck.json'); cur = _load(n, {}); cur.update(badnames); _save(n, cur)
    return counts, ex

def recheck_conservation(root, ask, today, limit=0, dry=True, rows=None, pause=2):
    """ask(latin names) -> SPARQL bindings or None (jobs/conservation.sparql(query(...)))."""
    import species, conservation as cv
    rows = species.table(root) if rows is None else rows
    f = os.path.join(root, 'data', 'species', 'conservation.json'); cons = _load(f, {})
    todo = [s for s in sorted(cons) if not cons[s].get('at') and s in rows]
    if limit: todo = todo[:limit]
    counts = {'same': 0, 'differs': 0, 'gone': 0, 'no answer': 0}; ex = {k: [] for k in counts}; flagged = {}
    for i in range(0, len(todo), 150):
        b = todo[i:i + 150]; got = ask([rows[s].get('latin') or rows[s]['name'] for s in b])
        if got is None: counts['no answer'] += len(b); continue
        found = cv.parse(got)
        for s in b:
            now = found.get((rows[s].get('latin') or rows[s]['name']).lower())
            if now == {k: cons[s].get(k) for k in ('c', 'q')}: counts['same'] += 1; cons[s] = dict(cons[s], at=today)
            elif now is None: counts['gone'] += 1; flagged[s] = {'why': 'Wikidata has no status now', 'stored': {k: cons[s].get(k) for k in ('c', 'q')}}; ex['gone'].append(s)
            else: counts['differs'] += 1; flagged[s] = {'why': 'differs', 'stored': {k: cons[s].get(k) for k in ('c', 'q')}, 'now': now}; ex['differs'].append(s)
        time.sleep(pause)   # polite to Wikidata between batches
    if not dry:
        with open(f, 'w', encoding='utf-8') as h: json.dump(dict(sorted(cons.items())), h, indent=1, ensure_ascii=False)   # the writer's own layout (jobs/conservation.py: indent 1)
        import rows as rowlib; w = rowlib.Rows(root)
        for s in todo:
            if cons[s].get('at') and (w.tab.get(s) or {}).get('cons') != cons[s]: w.update(s, {'cons': cons[s]})   # the row carries it too (#1802 stage 3)
        a = os.path.join(root, 'data', 'audit', 'conservation_recheck.json'); cur = _load(a, {}); cur.update(flagged); _save(a, {k: dict(v, at=today) for k, v in cur.items()})
    return counts, ex

def fill_about_from(root, dry=True, rows=None):
    """Sets `aboutFrom` {title, rev, at} on every species row that has a sentence and whose Wikipedia page has a stamp in about_source.json (#1802 stage 1). No network. Only that field changes; a row
    that already says the same is left alone. Returns (changed, no stamp, no sentence)."""
    import rows as rowlib   # lib/rows.py is the one writer of row files (tests/jobs/rows_writes_test.py)
    writer = None if rows is not None else rowlib.Rows(root)
    rows = writer.tab if rows is None else rows; stamps = (ss._load(root, 'data', 'species', 'about_source.json') or {}); changed = nostamp = nosentence = 0
    for sid, r in sorted(rows.items()):
        if r.get('sk') not in ('taxon', 'group'): continue
        if not r.get('about'): nosentence += 1; continue
        st = stamps.get(r.get('wiki')) or {}
        if not (isinstance(st.get('rev'), int) and st.get('at')): nostamp += 1; continue
        want = {'title': r['wiki'], 'rev': st['rev'], 'at': st['at']}
        if r.get('aboutFrom') == want: continue
        changed += 1
        if not dry:
            res = writer.update(sid, {'aboutFrom': want}) if writer else None
            if res is not None and getattr(res, 'get', lambda k, d=None: d)('status') not in ('updated', 'ok', 'unchanged', None): print('  refused', sid, res)
    return changed, nostamp, nosentence

def fill_tax(root, dry=True, rows=None, tax=None):
    """Makes each species row's `tax` equal to `tax` {sid: match} (the taxonomy job's result; #1802; no network): sets it, and clears one that is gone. Returns (changed, taxon rows with no match)."""
    import rows as rowlib
    writer = None if rows is not None else rowlib.Rows(root)
    rows = writer.tab if rows is None else rows
    assert tax is not None; changed = missing = 0
    for sid, r in sorted(rows.items()):
        want = tax.get(sid) if r.get('sk') == 'taxon' else None
        if not want:
            if r.get('sk') == 'taxon': missing += 1
            if r.get('tax'):   # a match that is gone (the species was matched again, or is now a group): the record loses it too
                changed += 1
                if not dry and writer: writer.update(sid, {'tax': None})
            continue
        if r.get('tax') == want: continue
        changed += 1
        if not dry and writer:
            res = writer.update(sid, {'tax': want})
            if res is not None and getattr(res, 'get', lambda k, d=None: d)('status') not in ('updated', 'ok', 'unchanged', None): print('  refused', sid, res)
    return changed, missing

def ask_unasked(root, ask, today, limit=0, dry=True, pause=2):
    """Asks Wikidata about each taxon row that has no `cons` yet (the 2,177 that conservation_asked.json lists, #1802 stage 3) and records the answer in the row: the status, or {none, at}. ask(latin names) -> SPARQL bindings or None. Returns (counts, ids)."""
    import species, conservation as cv, rows as rowlib
    w = rowlib.Rows(root); todo = [s for s, r in sorted(w.tab.items()) if r.get('sk') == 'taxon' and not r.get('cons')]
    if limit: todo = todo[:limit]
    counts = {'status': 0, 'none': 0, 'no answer': 0}
    for i in range(0, len(todo), 150):
        b = todo[i:i + 150]; got = ask([w.tab[s].get('latin') or w.tab[s]['name'] for s in b])
        if got is None: counts['no answer'] += len(b); continue
        found = cv.parse(got)
        for s in b:
            now = found.get((w.tab[s].get('latin') or w.tab[s]['name']).lower())
            counts['status' if now else 'none'] += 1
            if not dry: w.update(s, {'cons': dict(now, at=today) if now else {'none': True, 'at': today}})
        time.sleep(pause)
    return counts, todo

def fill_cons(root, dry=True, rows=None, cons=None):
    """Makes each species row's `cons` equal to `cons` {sid: {c, q, at}} (the conservation file, or the conservation job's result; #1802 stage 3; no network): sets it, and clears one that is gone. Returns (changed, taxon rows with no status)."""
    import rows as rowlib
    writer = None if rows is not None else rowlib.Rows(root)
    rows = writer.tab if rows is None else rows
    cons = ss._load(root, 'data', 'species', 'conservation.json') or {} if cons is None else cons; changed = missing = 0
    for sid, r in sorted(rows.items()):
        want = cons.get(sid) if r.get('sk') == 'taxon' else None
        if not want:
            if r.get('sk') == 'taxon': missing += 1
            if r.get('cons') and not r['cons'].get('none'):   # a status that is gone is cleared; "asked, no status" stays
                changed += 1
                if not dry and writer: writer.update(sid, {'cons': None})
            continue
        if r.get('cons') == want: continue
        changed += 1
        if not dry and writer:
            res = writer.update(sid, {'cons': want})
            if res is not None and getattr(res, 'get', lambda k, d=None: d)('status') not in ('updated', 'ok', 'unchanged', None): print('  refused', sid, res)
    return changed, missing

def retire_taxonomy(root, dry=True):
    """Removes data/species/taxonomy.json once every entry is also its species row's `tax` (#1802 stage 2d; the rows are the one place now). Refuses, and removes nothing, when one differs. Returns (entries, sids that differ)."""
    import rows as rowlib
    f = os.path.join(root, 'data', 'species', 'taxonomy.json')
    if not os.path.exists(f): return 0, []
    old = ss._load(root, 'data', 'species', 'taxonomy.json') or {}; tab = rowlib.Rows(root).tab
    bad = sorted(sid for sid, v in old.items() if (tab.get(sid) or {}).get('tax') != v)
    if not bad and not dry: os.remove(f)
    return len(old), bad

def main(argv):
    args = [a for a in argv if not a.startswith('--')]; dry = '--dry' in argv
    mx = int(argv[argv.index('--max') + 1]) if '--max' in argv else 0; mode = args[0] if args else ''
    root = argv[argv.index('--root') + 1] if '--root' in argv else ROOT; today = time.strftime('%Y-%m-%d', time.gmtime())
    if mode == 'about':
        import wm; counts, ex = recheck_about(root, wm.get, today, mx, dry)
    elif mode == 'fill':
        c, n, e = fill_about_from(root, dry); print('about source in rows%s: %d rows set, %d with no revision yet, %d with no sentence' % (' (dry run, nothing written)' if dry else '', c, n, e)); return 0
    elif mode == 'consasked':
        import conservation as cv; counts, ids = ask_unasked(root, lambda names: cv.sparql(cv.query(names)), today, mx, dry); print('conservation asked%s: %s' % (' (dry run, nothing written)' if dry else '', counts)); return 0
    elif mode == 'fillcons':
        c, m = fill_cons(root, dry); print('conservation in rows%s: %d rows set, %d species rows with no status' % (' (dry run, nothing written)' if dry else '', c, m)); return 0
    elif mode == 'retire':
        n, bad = retire_taxonomy(root, dry); print('taxonomy.json%s: %d entries, %d not equal to their row' % (' (dry run, nothing removed)' if dry else ' removed', n, len(bad))); [print('  differs', s) for s in bad[:20]]; return 1 if bad else 0
    elif mode == 'conservation':
        import conservation as cv; counts, ex = recheck_conservation(root, lambda names: cv.sparql(cv.query(names)), today, mx, dry)
    else: print(__doc__); return 2
    print('%s recheck%s: %s' % (mode, ' (dry run, nothing written)' if dry else '', ', '.join('%d %s' % (v, k) for k, v in counts.items())))
    for k, v in ex.items():
        for e in v[:10]: print('  %s: %s' % (k, e))
    return 0

if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
