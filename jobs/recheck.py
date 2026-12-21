#!/usr/bin/env python3
"""recheck.py about|conservation [--dry] [--max N] [--root DIR]: give the OLD values the source record the new writers give (owner 18 Dec, #1662, item #1792).
about: each Wikipedia sentence in data/species/about.json is read again. Still the start of the page's introduction: its revision and today's date go into
  data/species/about_source.json (lib/speciessource.py). Different, or no page: NOT overwritten, listed in data/audit/about_recheck.json for a person. The same read also checks that
  each species row's name appears in its page (title or introduction); the others are listed in data/audit/name_recheck.json.
names (trial, #1799): where is each name in data/audit/name_recheck.json shown? A Wikipedia redirect, the Wikidata item's English name, the Wikipedia page text, or GBIF common names; prints the counts, writes nothing.
consbyid (#1802 stage 4): the entries still without a day are asked of Wikidata by the item each records (not by the Latin name); same or changed: the row gets it with today's date; none or conflicting: listed, not changed.
conservation: each status in a species row's `cons` (with no date) is asked of Wikidata again (as jobs/conservation.py). Same: its `at` is today. Different or gone: NOT overwritten, listed in data/audit/conservation_recheck.json.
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
    cons = {sid: r['cons'] for sid, r in rows.items() if (r.get('cons') or {}).get('c')}   # the status each species row carries (#1802 stage 3)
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
        import rows as rowlib; w = rowlib.Rows(root)
        for s in todo:
            if cons[s].get('at') and (w.tab.get(s) or {}).get('cons') != cons[s]: w.update(s, {'cons': cons[s]})   # the row carries it too (#1802 stage 3)
        a = os.path.join(root, 'data', 'audit', 'conservation_recheck.json'); cur = _load(a, {}); cur.update(flagged); _save(a, {k: dict(v, at=today) for k, v in cur.items()})
    return counts, ex

def recheck_cons_by_id(root, ask, today, limit=0, dry=True, rows=None):
    """The status entries that still have no day, asked of Wikidata by the item they already record (`q`), not by the Latin name (the name may have changed since; #1802 stage 4).
    ask(item ids) -> SPARQL bindings or None. One status that is the stored one: its `at` is today. One that is different: the row takes it (Wikidata is the source), `at` today.
    None, or two different ones: nothing is changed and the entry is listed. Returns (counts, examples)."""
    import species, conservation as cv
    rows = species.table(root) if rows is None else rows
    todo = [s for s in sorted(rows) if (rows[s].get('cons') or {}).get('c') and not rows[s]['cons'].get('at') and rows[s]['cons'].get('q')]
    if limit: todo = todo[:limit]
    counts = {'same': 0, 'changed': 0, 'no status': 0, 'conflict': 0, 'no answer': 0}; ex = {k: [] for k in counts}; new = {}
    for i in range(0, len(todo), 100):
        b = todo[i:i + 100]; got = ask([rows[s]['cons']['q'] for s in b])
        if got is None: counts['no answer'] += len(b); continue
        seen = {}
        for r in got:
            c = cv.CODES.get(r['s']['value'].rsplit('/', 1)[-1])
            if c: seen.setdefault(r['i']['value'].rsplit('/', 1)[-1], set()).add(c)
        for s in b:
            old = rows[s]['cons']; codes = seen.get(old['q'], set()); lab = '%s %s %s' % (s, rows[s].get('latin') or rows[s]['name'], old['c'])
            if not codes: counts['no status'] += 1; ex['no status'].append(lab)
            elif len(codes) > 1: counts['conflict'] += 1; ex['conflict'].append('%s now %s' % (lab, sorted(codes)))
            elif old['c'] in codes: counts['same'] += 1; new[s] = dict(old, at=today)
            else: counts['changed'] += 1; ex['changed'].append('%s now %s' % (lab, sorted(codes)[0])); new[s] = dict(old, c=sorted(codes)[0], at=today)
    if not dry and new:
        import rows as rowlib; w = rowlib.Rows(root)
        for s, v in new.items(): w.update(s, {'cons': v})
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

def refresh_about(root, get, today, limit=0, dry=True, rows=None):
    """A species row has a sentence but no `aboutFrom` because its page has no recorded revision: the sentence was stored before sources were recorded, or the page's introduction has changed since (#1802 stage 4).
    The page is read again; its current first sentences (as jobs/about.py reads them, cleaned and filtered as the build does: `species.clean`, `NOT_ABOUT`) replace the row's `about` together with `aboutFrom` {title, rev, at}, and the revision is stamped. A page that is missing, not an
    article about the species or has no usable sentence is NOT changed: it is returned in `held` with the reason. Returns (changed [(sid, title)], held {sid: (title, reason)})."""
    import rows as rowlib, species
    writer = None if rows is not None else rowlib.Rows(root)
    rows = writer.tab if rows is None else rows
    todo = [(sid, r) for sid, r in sorted(rows.items()) if r.get('sk') in ('taxon', 'group') and r.get('about') and not r.get('aboutFrom') and r.get('wiki')]
    if limit: todo = todo[:limit]
    changed, held, stamps = [], {}, {}
    for i in range(0, len(todo), 20):
        b = todo[i:i + 20]; titles = sorted({r['wiki'] for _, r in b})
        d = get(URL.replace('exlimit=20', 'exlimit=20&exsentences=2') + urllib.parse.quote('|'.join(titles))); q = (d or {}).get('query')
        if not q:
            for sid, r in b: held[sid] = (r['wiki'], 'no-answer')
            continue
        redir = {}
        for k in ('normalized', 'redirects'):
            for x in q.get(k, []): redir[x['from']] = x['to']
        pages = {p['title']: p for p in q.get('pages', {}).values()}
        for sid, r in b:
            y = r['wiki']
            while y in redir and redir[y] != y: y = redir[y]
            p = pages.get(y)
            if not p or 'missing' in p: held[sid] = (r['wiki'], 'no-page'); continue
            text = species.clean(p.get('extract')); rev = ((p.get('revisions') or [{}])[0]).get('revid')
            if not isinstance(rev, int): held[sid] = (r['wiki'], 'no-answer'); continue
            if len(text) <= 30 or species.NOT_ABOUT.search(text): held[sid] = (r['wiki'], 'not-an-article'); continue
            changed.append((sid, r['wiki'])); stamps[r['wiki']] = rev
            if not dry:
                res = writer.update(sid, {'about': text, 'aboutFrom': {'title': r['wiki'], 'rev': rev, 'at': today}}) if writer else None
                if res is not None and getattr(res, 'get', lambda k, d=None: d)('status') not in ('updated', 'ok', 'unchanged', None): print('  refused', sid, res)
    if stamps and not dry: ss.stamp_many(root, stamps, today)
    return changed, held

def drop_name_links(root, dry=True, rows=None):
    """Takes the stored `link` out of every row's `nameFrom` (#1852): the link is built from the ids (lib/sourcelinks.name_link). A row whose record could not make the same link is left as it is and listed. Returns (changed, held [sid])."""
    import rows as rowlib, sourcelinks
    writer = None if rows is not None else rowlib.Rows(root)
    rows = writer.tab if rows is None else rows; changed = 0; held = []
    for sid, r in sorted(rows.items()):
        nf = r.get('nameFrom')
        if not isinstance(nf, dict) or 'link' not in nf: continue
        new = sourcelinks.compact_name_from(nf)
        if sourcelinks.name_link(dict(r, nameFrom=new)) is None: held.append(sid); continue
        changed += 1
        if not dry and writer: writer.update(sid, {'nameFrom': new})
    return changed, held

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

def fill_cons(root, dry=True, rows=None, cons=None):
    """Makes each species row's `cons` equal to `cons` {sid: {c, q, at}} (the conservation job's result; #1802 stage 3; no network): sets it, and clears one that is gone. Returns (changed, taxon rows with no status)."""
    import rows as rowlib
    writer = None if rows is not None else rowlib.Rows(root)
    rows = writer.tab if rows is None else rows
    assert cons is not None; changed = missing = 0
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

def retire_conservation(root, dry=True):
    """Removes data/species/conservation.json and conservation_asked.json once every entry is also in its species row's `cons` (#1802 stage 3b; the rows are the one place now). Refuses, and removes nothing, when one is not. Returns (entries, sids that differ)."""
    import rows as rowlib
    fc = os.path.join(root, 'data', 'species', 'conservation.json'); fa = os.path.join(root, 'data', 'species', 'conservation_asked.json')
    if not os.path.exists(fc) and not os.path.exists(fa): return 0, []
    have = ss._load(root, 'data', 'species', 'conservation.json') or {}; asked = ss._load(root, 'data', 'species', 'conservation_asked.json') or []; tab = rowlib.Rows(root).tab
    bad = sorted(sid for sid, v in have.items() if (tab.get(sid) or {}).get('cons') != v) + sorted(sid for sid in asked if (tab.get(sid) or {}).get('sk') == 'taxon' and not tab[sid].get('cons'))   # a group or resource row has no status to carry (conservation is for taxa only): its entry is simply dropped with the file
    if not bad and not dry:
        for f in (fc, fa):
            if os.path.exists(f): os.remove(f)
    return len(have) + len(asked), bad

def _en(title): return 'https://en.wikipedia.org/w/index.php?title=%s&redirect=no' % urllib.parse.quote(title.replace(' ', '_'))

def name_sources(root, get, limit=0, rows=None, listed=None):
    """(found, left): where each name in data/audit/name_recheck.json is shown by a record, in this order (#1799; no writes):
    1. an English Wikipedia redirect from the name to the species' page (link: the redirect itself),
    2. the species' Wikidata item lists the name as its English common name (P1843) or an English alias (link: the item),
    3. the name appears in the text of the species' Wikipedia page, beyond its introduction (link: the page),
    4. GBIF lists it as an English common name of the species (link: the species page on gbif.org).
    found {sid: {'src': 'wikipedia-redirect'|'wikidata'|'wikipedia-page'|'gbif', 'link': url, 'name': name}}; left {sid: name} are names no record shows. `get` is lib/wm.get."""
    listed = _load(os.path.join(root, 'data', 'audit', 'name_recheck.json'), {}) if listed is None else listed
    todo = sorted(listed)[:limit] if limit else sorted(listed); found = {}; norm = lambda t: ' '.join((t or '').replace('_', ' ').split()).lower()
    for i in range(0, len(todo), 40):
        b = todo[i:i + 40]; names = [listed[x]['name'] for x in b]
        d = get('https://en.wikipedia.org/w/api.php?action=query&redirects=1&format=json&titles=' + urllib.parse.quote('|'.join(names)))
        q = (d or {}).get('query') or {}; red = {norm(r['from']): r['to'] for r in q.get('redirects', [])}
        for sid in b:
            to = red.get(norm(listed[sid]['name']))
            if to and norm(to) == norm(listed[sid]['page']): found[sid] = {'src': 'wikipedia-redirect', 'link': _en(listed[sid]['name']), 'name': listed[sid]['name']}
    left = [x for x in todo if x not in found]
    for i in range(0, len(left), 40):
        b = left[i:i + 40]; pages = [listed[x]['page'] for x in b]
        d = get('https://en.wikipedia.org/w/api.php?action=query&prop=pageprops&ppprop=wikibase_item&redirects=1&format=json&titles=' + urllib.parse.quote('|'.join(pages)))
        q = (d or {}).get('query') or {}; rd = {r['from']: r['to'] for r in q.get('redirects', [])}; item = {p['title']: (p.get('pageprops') or {}).get('wikibase_item') for p in q.get('pages', {}).values()}
        qid = {sid: item.get(rd.get(listed[sid]['page'], listed[sid]['page'])) for sid in b}
        ids = sorted({v for v in qid.values() if v})
        for j in range(0, len(ids), 40):
            e = (get('https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=claims|aliases&languages=en&ids=' + '|'.join(ids[j:j + 40])) or {}).get('entities') or {}
            have = {}
            for k, v in e.items():
                vals = {norm(a.get('value')) for a in (v.get('aliases') or {}).get('en', [])}
                for c in (v.get('claims') or {}).get('P1843') or []:
                    val = ((c.get('mainsnak') or {}).get('datavalue') or {}).get('value')
                    if isinstance(val, dict) and val.get('language') == 'en': vals.add(norm(val.get('text')))
                have[k] = vals
            for sid in b:
                if qid.get(sid) in have and norm(listed[sid]['name']) in have[qid[sid]] and sid not in found:
                    found[sid] = {'src': 'wikidata', 'link': 'https://www.wikidata.org/wiki/' + qid[sid], 'name': listed[sid]['name']}
    left = [x for x in todo if x not in found]
    for i in range(0, len(left), 20):   # the whole page text, 20 pages a request (the API limit for full extracts)
        b = left[i:i + 20]; pages = sorted({listed[x]['page'] for x in b})
        d = get('https://en.wikipedia.org/w/api.php?action=query&prop=extracts&explaintext=1&exlimit=20&redirects=1&format=json&titles=' + urllib.parse.quote('|'.join(pages)))
        q = (d or {}).get('query') or {}; rd = {r['from']: r['to'] for r in q.get('redirects', [])}; text = {p['title']: norm(p.get('extract')) for p in q.get('pages', {}).values()}
        for sid in b:
            pg = rd.get(listed[sid]['page'], listed[sid]['page'])
            if norm(listed[sid]['name']) in text.get(pg, ''): found[sid] = {'src': 'wikipedia-page', 'link': 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(pg.replace(' ', '_')), 'name': listed[sid]['name']}
    import species; rows = species.table(root) if rows is None else rows
    for sid in [x for x in todo if x not in found]:
        key = ((rows.get(sid) or {}).get('tax') or {}).get('key')
        if not key: continue
        d = get('https://api.gbif.org/v1/species/%s/vernacularNames?limit=100' % key) or {}
        if any(v.get('language') == 'eng' and norm(v.get('vernacularName')) == norm(listed[sid]['name']) for v in d.get('results') or []):
            found[sid] = {'src': 'gbif', 'link': 'https://www.gbif.org/species/%s' % key, 'name': listed[sid]['name']}
    return found, {x: listed[x]['name'] for x in todo if x not in found}

def unsourced_names(root, rows=None):
    """{sid: {name, page, at}} for every species row that has a name but no `nameFrom` yet and whose name is not its page title (#1802 stage 4; the rows themselves, no audit file): what name_sources looks up."""
    import species; rows = species.table(root) if rows is None else rows; norm = lambda t: ' '.join((t or '').replace('_', ' ').split()).lower()
    return {sid: {'name': r['name'], 'page': r.get('wiki') or r['name'], 'at': r.get('at') or ''} for sid, r in rows.items() if r.get('sk') == 'taxon' and r.get('name') and not r.get('nameFrom') and norm(r['name']) != norm(r.get('wiki'))}

def fill_name_from(root, get, today, limit=0, dry=True):
    """Records where each species name is shown, as the row's `nameFrom` {src, link, at} (#1799, #1802 stage 4). A name equal to its Wikipedia page title is shown by the page (no lookup); any other name by a record that name_sources finds (redirect, Wikidata, page text, GBIF). Only that field changes. Returns (set, left): left = {sid: name} that no record shows."""
    import rows as rowlib
    w = rowlib.Rows(root); n = 0; norm = lambda t: ' '.join((t or '').replace('_', ' ').split()).lower()
    for sid, r in sorted(w.tab.items()):
        if r.get('sk') != 'taxon' or not r.get('name') or r.get('nameFrom') or norm(r['name']) != norm(r.get('wiki')): continue
        n += 1
        if not dry: w.update(sid, {'nameFrom': {'src': 'wikipedia-title', 'link': 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(r['wiki'].replace(' ', '_')), 'at': today}})
    found, left = name_sources(root, get, limit, rows=w.tab, listed=unsourced_names(root, w.tab))
    for sid, v in sorted(found.items()):
        r = w.tab.get(sid) or {}; want = {'src': v['src'], 'link': v['link'], 'at': today}
        if not r or r.get('name') != v['name'] or (r.get('nameFrom') or {}).get('link') == want['link']: continue   # the name changed since, or already recorded
        n += 1
        if not dry:
            res = w.update(sid, {'nameFrom': want})
            if (res or {}).get('status') == 'refused': print('  refused', sid, res)
    return n, left

def rename_unsourced(root, get, today, limit=0, dry=True):
    """The names no record shows (what fill_name_from leaves, #1799) are shown by the species' own Wikipedia page title (owner 19 Dec: "go ahead" on the Latin-name option): a species whose page is titled by its Latin name takes that name, the old name stays findable (lib/rows.py), and its source is the page.
    A genus or higher row becomes a group row (the owner's rule: a descriptive name describes a group). Everything else is held and listed: not-species (a row that cannot become a group: the reason is printed), other-title (the title is neither the name nor the row's Latin name: the Latin name is out of date, a taxonomy rename's job), no-page, refused.
    Returns (changed [(sid, old, new)], held {sid: (name, reason)})."""
    import rows as rowlib
    w = rowlib.Rows(root); listed = unsourced_names(root, w.tab); found, left = name_sources(root, get, limit, rows=w.tab, listed=listed); norm = lambda t: ' '.join((t or '').replace('_', ' ').split()).lower()
    ids = sorted(left); title = {}
    for i in range(0, len(ids), 40):
        b = ids[i:i + 40]; d = get('https://en.wikipedia.org/w/api.php?action=query&redirects=1&format=json&titles=' + urllib.parse.quote('|'.join(listed[x]['page'] for x in b)))
        q = (d or {}).get('query') or {}; rd = {r['from']: r['to'] for r in q.get('redirects', [])}; have = {p['title'] for p in q.get('pages', {}).values() if 'missing' not in p}
        for x in b:
            t = rd.get(listed[x]['page'], listed[x]['page'])
            if t in have: title[x] = t
    changed = []; held = {}
    for sid in ids:
        r = w.tab.get(sid) or {}; name = left[sid]; t = title.get(sid)
        if not r or r.get('name') != name: continue   # changed since
        if not t: held[sid] = (name, 'no-page'); continue
        if r.get('sk') != 'taxon' or (r.get('tax') or {}).get('rank') != 'SPECIES':   # a genus, family, order or class row with a descriptive name is a group row (owner's rule, #1600): its name describes a group and needs no source
            res = w.update(sid, {'sk': 'group'}, dry=dry) if r.get('sk') == 'taxon' else {'status': 'refused'}
            if (res or {}).get('status') == 'refused': held[sid] = (name, 'not-species: ' + str(((res or {}).get('errors') or ['refused'])[0])[:90])
            else: changed.append((sid, name, name + ' (now a group row)'))
            continue
        if norm(t) == norm(name) and norm(t) != norm(r.get('latin')):   # the page is titled exactly by the name the row has (a common name): the page title is its source; nothing is renamed
            res = w.update(sid, {'nameFrom': {'src': 'wikipedia-title', 'at': today}}, dry=dry)
            if (res or {}).get('status') == 'refused': held[sid] = (name, 'refused')
            else: changed.append((sid, name, name))
            continue
        if norm(t) != norm(r.get('latin')): held[sid] = (name, 'other-title: page "%s", Latin "%s"' % (t, r.get('latin'))); continue
        ch = {'name': t, 'nameFrom': {'src': 'wikipedia-title', 'link': 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(t.replace(' ', '_')), 'at': today}}
        res = w.update(sid, ch, dry=dry)
        if (res or {}).get('status') == 'refused': held[sid] = (name, 'refused'); continue
        changed.append((sid, name, t))
    return changed, held

def names_by_latin(root, ask, today, limit=0, dry=True):
    """The last unsourced species names (#1886; owner 20 Dec: a common name may be lost). 1. Wikidata's item for the row's STORED Latin name (P225; the Wikipedia page may be titled by a newer name) lists the name (English label, alias or P1843): the row keeps its name and records that item. 2. Otherwise the name becomes the stored Latin name, shown by the GBIF species record the row already has (`tax.key`); the old name stays findable in search. A clash with another row's name is held.
    ask(SPARQL text) -> bindings or None. Returns (changed [(sid, old, new, src)], held {sid: (name, reason)})."""
    import rows as rowlib, conservation as cv
    w = rowlib.Rows(root); listed = unsourced_names(root, w.tab); ids = sorted(listed)[:limit] if limit else sorted(listed)
    norm = lambda t: ' '.join((t or '').replace('_', ' ').split()).lower(); latin = {x: (w.tab[x].get('latin') or '').strip() for x in ids}; have = {}
    names = sorted({v for v in latin.values() if v})
    if names:
        vals = ' '.join('"%s"' % n.replace('\\', '').replace('"', '') for n in names)
        got = ask('SELECT ?n ?i ?a WHERE { VALUES ?n { %s } ?i wdt:P225 ?n . { ?i rdfs:label ?a } UNION { ?i skos:altLabel ?a } UNION { ?i wdt:P1843 ?a } FILTER(LANG(?a) = "en") }' % vals) or []
        for r in got: have.setdefault((norm(r['n']['value']), r['i']['value'].rsplit('/', 1)[-1]), set()).add(norm(r['a']['value']))
    changed = []; held = {}
    for sid in ids:
        r = w.tab[sid]; name = r['name']; lat = latin[sid]; key = (r.get('tax') or {}).get('key')
        if not lat: held[sid] = (name, 'no-latin'); continue
        q = next((i for (n, i), v in sorted(have.items()) if n == norm(lat) and norm(name) in v), None)
        if q: ch = {'nameFrom': {'src': 'wikidata', 'id': q, 'at': today}}; new = name; src = 'wikidata ' + q
        elif key: ch = {'name': lat, 'nameFrom': {'src': 'gbif', 'id': str(key), 'at': today}}; new = lat; src = 'gbif %s' % key
        else: held[sid] = (name, 'no-gbif-key'); continue
        res = w.update(sid, ch, dry=dry)
        if (res or {}).get('status') == 'refused': held[sid] = (name, 'refused: ' + str(((res or {}).get('errors') or [''])[0])[:90]); continue
        changed.append((sid, name, new, src))
    return changed, held

def tl_rule(why):
    import trophic
    return trophic.rule(why)

def record_tl_from(root, today, limit=0, dry=True, rows=None):
    """Records the rule behind each species row's trophic level (`tlFrom` {rule, at}; #1662, owner 17 Dec: a derived value records the rule, not a link). No network: lib/trophic.level is run on the row's sentence and GBIF record. The same level: the rule's code. A different level: the stored level stays, `set-by-person`. Not decided from what we hold: the stored level stays, `legacy` (set before the rules, not reproduced; counted by its own limit). Returns (counts, examples of the differing rows)."""
    import species, trophic, rows as rowlib
    rows = species.table(root) if rows is None else rows
    todo = [s for s in sorted(rows) if rows[s].get('sk') == 'taxon' and rows[s].get('tl') in (1, 2, 3, 4) and not rows[s].get('tlFrom')]
    if limit: todo = todo[:limit]
    counts = {}; ex = []; w = None if dry else rowlib.Rows(root); n = 0
    for sid in todo:
        r = rows[sid]; tl, why = trophic.level(r.get('about') or '', r.get('tax') or {})
        if tl == r['tl'] and tl_rule(why): rule = tl_rule(why)
        elif tl is None: rule = 'legacy'
        else: rule = 'set-by-person'; ex.append('%s %s stored %s, rule %s (%s)' % (sid, r['name'], r['tl'], tl, why))
        counts[rule] = counts.get(rule, 0) + 1
        if w: w.update(sid, {'tlFrom': {'rule': rule, 'at': today}})
    return counts, ex

def record_desc_from(root, today, limit=0, dry=True, rows=None):
    """Records how each species description was made (`descFrom` {rule, at}; #1921, #1662). No network: a description that is exactly the autogen template is `role-v1`; any other is `legacy` (written before records were kept, day not known, so no day is stored)."""
    import species, rows as rowlib, speciessource as ss
    rows = species.table(root) if rows is None else rows
    todo = [s for s in sorted(rows) if rows[s].get('desc') and not rows[s].get('descFrom')]
    if limit: todo = todo[:limit]
    counts = {}; w = None if dry else rowlib.Rows(root)
    for sid in todo:
        rule = ss.desc_rule(rows[sid]['desc']); counts[rule] = counts.get(rule, 0) + 1
        if w: w.update(sid, {'descFrom': {'rule': rule} if rule == 'legacy' else {'rule': rule, 'at': today}})
    return counts

def move_desc_to_count(root, dry=True):
    """#1921 step 2: a `role-v1` description is built, not stored. For every place node of such a row, the park count in its stored sentence (its own, else the row's) moves to the node's `rc`, and the stored sentence is dropped from the node and from the row. A sentence that is not exactly the template is left alone and listed as held. No network.
    -> (rows changed, nodes changed, held [(where, why)]). Dry: nothing written."""
    import species, roledesc, glob, rows as rowlib
    rows = {r['sid']: r for r in species.table(root).values() if r.get('sid')}; w = None if dry else rowlib.Rows(root)
    role = {sid: r for sid, r in rows.items() if (r.get('descFrom') or {}).get('rule') == 'role-v1' and r.get('desc')}
    held = []; nodes = 0; moved = set()
    for f in sorted(glob.glob(os.path.join(root, 'data', 'places', '*.json'))):
        if os.path.basename(f) in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        e = json.load(open(f, encoding='utf-8')); ch = False
        for n in e.get('nodes') or []:
            r = role.get(n.get('sp'))
            if not r or 'rc' in n: continue
            text = n.get('desc') or r['desc']; got = roledesc.parse(text)
            if not got: held.append((os.path.basename(f)[:-5] + ':' + str(n.get('id')), 'its own text is not the template')); continue
            if got[3] is not None: n['rc'] = got[3]
            n.pop('desc', None); nodes += 1; ch = True; moved.add(n['sp'])
        if ch and not dry: json.dump(e, open(f, 'w', encoding='utf-8'), ensure_ascii=False)
    changed = 0
    for sid in sorted(role):
        r = role[sid]
        if not roledesc.sentence(r.get('name'), r.get('latin'), r.get('tl')): held.append((sid, 'name, Latin name or trophic level cannot build the sentence')); continue
        changed += 1
        if w: w.update(sid, {'desc': None})
    return changed, nodes, held

def main(argv):
    args = [a for a in argv if not a.startswith('--')]; dry = '--dry' in argv
    mx = int(argv[argv.index('--max') + 1]) if '--max' in argv else 0; mode = args[0] if args else ''
    root = argv[argv.index('--root') + 1] if '--root' in argv else ROOT; today = time.strftime('%Y-%m-%d', time.gmtime())
    if mode == 'about':
        import wm; counts, ex = recheck_about(root, wm.get, today, mx, dry)
    elif mode == 'aboutrefresh':
        import wm; ch, held = refresh_about(root, wm.get, today, mx, dry); by = {}
        for v in held.values(): by[v[1]] = by.get(v[1], 0) + 1
        print('sentences without a source%s: %d read again and recorded, %d held (%s)' % (' (dry run, nothing written)' if dry else '', len(ch), len(held), ', '.join('%s %d' % kv for kv in sorted(by.items()))))
        for k, v in sorted(held.items()): print('  held', k, *v)
        return 0
    elif mode == 'namelinkdrop':
        n, held = drop_name_links(root, dry); print('stored name links%s: %d taken out, %d held (no id to build the link from)' % (' (dry run, nothing written)' if dry else '', n, len(held)))
        for k in held: print('  held', k)
        return 0
    elif mode == 'fill':
        c, n, e = fill_about_from(root, dry); print('about source in rows%s: %d rows set, %d with no revision yet, %d with no sentence' % (' (dry run, nothing written)' if dry else '', c, n, e)); return 0
    elif mode == 'retirecons':
        n, bad = retire_conservation(root, dry); print('conservation files%s: %d entries, %d not in their row' % (' (dry run, nothing removed)' if dry else ' removed', n, len(bad))); [print('  differs', x) for x in bad[:20]]; return 1 if bad else 0
    elif mode == 'namefrom':
        import wm; n, left = fill_name_from(root, wm.get, today, mx, dry); print('name sources in rows%s: %d rows set, %d names shown by no record' % (' (dry run, nothing written)' if dry else '', n, len(left))); return 0
    elif mode == 'namerename':
        import wm; ch, held = rename_unsourced(root, wm.get, today, mx, dry); by = {}
        for v in held.values(): by[v[1]] = by.get(v[1], 0) + 1
        print('unsourced names%s: %d renamed or sourced from the page title (%d renamed), %d held (%s)' % (' (dry run, nothing written)' if dry else '', len(ch), sum(1 for c in ch if c[1] != c[2]), len(held), ', '.join('%d %s' % (n, k) for k, n in sorted(by.items())) or 'none'))
        for c in ch: print('  change', *c)
        for k, v in sorted(held.items()): print('  held', k, *v)
        return 0
    elif mode == 'tlfrom':
        counts, ex = record_tl_from(root, today, mx, dry)
        print('trophic rules%s: %s' % (' (dry run, nothing written)' if dry else '', ', '.join('%d %s' % (v, k) for k, v in sorted(counts.items())) or 'none'))
        for e in ex[:20]: print('  differs', e)
        return 0
    elif mode == 'descfrom':
        counts = record_desc_from(root, today, mx, dry)
        print('description rules%s: %s' % (' (dry run, nothing written)' if dry else '', ', '.join('%d %s' % (v, k) for k, v in sorted(counts.items())) or 'none')); return 0
    elif mode == 'descmove':
        ch, nodes, held = move_desc_to_count(root, dry)
        print('role-v1 descriptions%s: %d rows and %d place nodes moved to a count, %d held' % (' (dry run, nothing written)' if dry else '', ch, nodes, len(held)))
        for k, v in held[:50]: print('  held', k, v)
        return 0
    elif mode == 'namelatin':
        import conservation as cv; ch, held = names_by_latin(root, lambda q: cv.sparql(q), today, mx, dry)
        print('last unsourced names%s: %d changed (%d keep their name, %d take the Latin name), %d held' % (' (dry run, nothing written)' if dry else '', len(ch), sum(1 for c in ch if c[3].startswith('wikidata')), sum(1 for c in ch if c[3].startswith('gbif')), len(held)))
        for c in ch: print('  change', *c)
        for k, v in sorted(held.items()): print('  held', k, *v)
        return 0
    elif mode == 'names':
        import wm; found, left = name_sources(root, wm.get, mx); by = {}
        for v in found.values(): by[v['src']] = by.get(v['src'], 0) + 1
        print('name sources%s: %d names, %s, %d shown by no record' % (' (trial, nothing written)', len(found) + len(left), ', '.join('%d by %s' % (n, k) for k, n in sorted(by.items())) or 'none found', len(left)))
        for k, v in list(found.items())[:10]: print('  found', k, v['name'], v['src'], v['link'])
        for k, v in list(left.items())[:15]: print('  left', k, v)
        return 0
    elif mode == 'consbyid':
        import conservation as cv; counts, ex = recheck_cons_by_id(root, lambda ids: cv.sparql('SELECT ?i ?s WHERE { VALUES ?i { %s } ?i wdt:P141 ?s . }' % ' '.join('wd:' + q for q in ids if q.startswith('Q') and q[1:].isdigit())), today, mx, dry)
    elif mode == 'conservation':
        import conservation as cv; counts, ex = recheck_conservation(root, lambda names: cv.sparql(cv.query(names)), today, mx, dry)
    else: print(__doc__); return 2
    print('%s recheck%s: %s' % (mode, ' (dry run, nothing written)' if dry else '', ', '.join('%d %s' % (v, k) for k, v in counts.items())))
    for k, v in ex.items():
        for e in v[:10]: print('  %s: %s' % (k, e))
    return 0

if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
