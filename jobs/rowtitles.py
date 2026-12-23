#!/usr/bin/env python3
"""rowtitles.py (#1061, docs/NODE-NAMES.md): READ-ONLY. What would a species row be called, decided from the data in the order of docs/NODE-NAMES.md?
1 the article title when it is a common name; 2 the English label of the article's Wikidata item when the title is only the scientific name (first letter capital);
3 the English common names Wikidata lists for the taxon (P1843): the current name when it is listed, else the first; 4 a current name that is itself a Wikipedia
article other than the row's page is a more specific concept: reported as OWN ARTICLE (a new row or a repoint, never a plain rename). Nothing is written: the report
lists the rows whose name would change with the step that gave the name, the rows with an own article, and the rows no step settles (missing page, disambiguation
page, no name).
  python3 jobs/rowtitles.py                 # rows that some place node still names differently (the cleanup scope)
  python3 jobs/rowtitles.py --all           # every taxon and group row
  python3 jobs/rowtitles.py --max N         # first N rows only (a small first run)
  python3 jobs/rowtitles.py --all --json data/audit/rowtitles.json   # also write what it decided per row (the data-rowtitles workflow; the data status page reads it)
Needs the web (en.wikipedia.org and www.wikidata.org, through lib/wm.py), so it runs in a GitHub job."""
import json, os, re, sys, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build')); sys.path.insert(0, os.path.join(ROOT, 'lib'))
import species
SKIP = ('links.json', 'order.json', 'species.json', 'bounds.json')
WP = 'https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&prop=pageprops&ppprop=disambiguation|wikibase_item&titles='
WD = 'https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=labels&languages=en&ids='
WDC = 'https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=claims&ids='   # P1843 = taxon common name
BINOMIAL = re.compile(r'[A-Z][a-z]+( [a-z]+){1,2}$')

def is_scientific(title, row):
    """True when the title is the row's Latin name, its genus alone, or its genus + an epithet: it says what the species is, not what it is called."""
    t = (title or '').strip(); latin = (row.get('latin') or '').strip().lower()
    if not t or not latin: return False
    w = t.lower().split(); lw = latin.split()
    same_epithet = len(w) == 2 and len(lw) >= 2 and w[1] == lw[1] and bool(BINOMIAL.match(t))   # "Acacia tortilis" for Vachellia tortilis: a synonym, still a Latin name
    return t.lower() == latin or t.lower() == lw[0] or (bool(BINOMIAL.match(t)) and w[0] == lw[0]) or same_epithet

def cap(name): return (name or '')[:1].upper() + (name or '')[1:]

def usable(name): return ':' not in name   # "Species code: Aa" is a database entry, not a name

def intro(title, get):
    """The first section of an article as plain text, '' when there is none."""
    d = get('https://en.wikipedia.org/w/api.php?action=query&prop=extracts&exintro=1&explaintext=1&redirects=1&format=json&titles=' + urllib.parse.quote(title)) or {}
    return ' '.join((p.get('extract') or '') for p in ((d.get('query') or {}).get('pages') or {}).values())

def scope(root, everything=False):
    """[row] to look at: the rows a place node names differently (default), or every taxon and group row."""
    tab = species.table(root); by = {r['sid']: r for r in tab.values() if r.get('sid')}
    if everything: return sorted((r for r in by.values() if r.get('sk') in ('taxon', 'group') and r.get('wiki')), key=lambda r: r['sid'])
    used = set(); d = os.path.join(root, 'data', 'places')
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not f.endswith('.json') or f in SKIP: continue
        try: e = json.load(open(os.path.join(d, f)))
        except (OSError, ValueError): continue
        for n in (e.get('nodes') or []) if isinstance(e, dict) else []:
            r = by.get(n.get('sp'))
            if r and 'name' in n and r.get('sk') in ('taxon', 'group') and r.get('wiki'): used.add(r['sid'])
    return [by[s] for s in sorted(used)]

def titles_of(pages, get):
    """{asked title: (final title, wikidata id) or None when missing, a disambiguation page or a redirect to a section}."""
    out = {}; pages = sorted(set(pages))
    for i in range(0, len(pages), 50):
        chunk = pages[i:i + 50]
        q = (get(WP + urllib.parse.quote('|'.join(chunk), safe='|')) or {}).get('query') or {}
        norm = {x['from']: x['to'] for x in q.get('normalized') or []}
        red = {x['from']: x for x in q.get('redirects') or []}
        got = {p.get('title'): p for p in (q.get('pages') or {}).values()}
        for t in chunk:
            t1 = norm.get(t, t); r = red.get(t1)
            if r and r.get('tofragment'): out[t] = None; continue
            final = r['to'] if r else t1; p = got.get(final)
            props = (p or {}).get('pageprops') or {}
            out[t] = None if not p or 'missing' in p or 'invalid' in p or 'disambiguation' in props else (final, props.get('wikibase_item'))
    return out

def labels_of(ids, get):
    """{wikidata id: English label}."""
    out = {}; ids = sorted(set(i for i in ids if i))
    for i in range(0, len(ids), 50):
        ents = (get(WD + '|'.join(ids[i:i + 50])) or {}).get('entities') or {}
        for k, v in ents.items():
            lab = ((v.get('labels') or {}).get('en') or {}).get('value')
            if lab: out[k] = lab
    return out

def commons_of(ids, get):
    """{wikidata id: [English common names]} from P1843 (taxon common name), in the order Wikidata gives them."""
    out = {}; ids = sorted(set(i for i in ids if i))
    for i in range(0, len(ids), 20):
        ents = (get(WDC + '|'.join(ids[i:i + 20])) or {}).get('entities') or {}
        for k, v in ents.items():
            names = []
            for c in ((v.get('claims') or {}).get('P1843') or []):
                val = ((c.get('mainsnak') or {}).get('datavalue') or {}).get('value') or {}
                if val.get('language') == 'en' and val.get('text') and val['text'] not in names: names.append(val['text'])
            if names: out[k] = names
    return out

def taxa_of(ids, get):
    """{wikidata id: taxon name (P225)}."""
    out = {}; ids = sorted(set(i for i in ids if i))
    for i in range(0, len(ids), 20):
        ents = (get(WDC + '|'.join(ids[i:i + 20])) or {}).get('entities') or {}
        for k, v in ents.items():
            for c in ((v.get('claims') or {}).get('P225') or []):
                val = ((c.get('mainsnak') or {}).get('datavalue') or {}).get('value')
                if isinstance(val, str) and val: out[k] = val; break
    return out

def on_genus(row, taxon):
    """True when the row is a species (two or more words in its Latin name) and the taxon (P225) is only its genus: a page broader than the species (#1211)."""
    latin = (row.get('latin') or '').strip().lower(); t = (taxon or '').strip().lower()
    return bool(latin and t and row.get('sk') == 'taxon' and len(latin.split()) >= 2 and len(t.split()) == 1 and t == latin.split()[0])

def wrong_page(row, taxon):
    """True when the row is a species (taxon row) and its page's item names a different taxon (P225) that is neither its Latin name nor a synonym or subspecies with the same epithet. A species row on its genus page IS a wrong page (#1211)."""
    latin = (row.get('latin') or '').strip().lower(); t = (taxon or '').strip().lower()
    if not (latin and t and row.get('sk') == 'taxon' and len(latin.split()) >= 2) or t == latin: return False
    lw, tw = latin.split(), t.split()
    if len(tw) >= 2 and tw[-1] == lw[1]: return False   # same epithet: a synonym, other genus or a subspecies of the same species
    return True

_CONV = None
def converted_genera():
    """{sid} of the genus rows the retired jobs/rowtogenus.py made from a species row (data/audit/rowtogenus.json): the only genus rows the Latin-name rule applies to."""
    global _CONV
    if _CONV is None:
        try: _CONV = {v[0] for v in json.load(open(os.path.join(ROOT, 'data', 'audit', 'rowtogenus.json'), encoding='utf-8')).get('converted', {}).values()}
        except (OSError, ValueError): _CONV = set()
    return _CONV

def decide(rows, get):
    """[(row, status, proposed, source)]. status: same, change, latin (a genus row whose page has no common name: the Latin genus name), wrongpage (the page is another taxon: repoint), specific (the current name is its own article: the proposal is that article) or unresolved (the reason is in `source`)."""
    found = titles_of([r['wiki'] for r in rows], get)
    taxa = taxa_of([f[1] for f in found.values() if f], get)
    sci = [r for r in rows if found.get(r['wiki']) and is_scientific(found[r['wiki']][0], r)]
    lab = labels_of([found[r['wiki']][1] for r in sci], get)
    need = [found[r['wiki']][1] for r in sci if not (lab.get(found[r['wiki']][1]) and not is_scientific(cap(lab[found[r['wiki']][1]]), r))]
    com = commons_of(need, get)
    out = []
    for r in rows:
        f = found.get(r['wiki'])
        if not f: out.append((r, 'unresolved', None, 'the page is missing, a disambiguation page or a section')); continue
        title, qid = f
        if wrong_page(r, taxa.get(qid)): out.append((r, 'wrongpage', None, "the page %r is the taxon %r, not %r" % (title, taxa[qid], r.get('latin')))); continue
        asked = re.sub(r'\s*\([^)]*\)$', '', r['wiki'])
        if is_scientific(title, r) and r['wiki'] != title and not is_scientific(asked, r) and asked.lower() in intro(title, get).lower():
            name, src = asked, 'article redirect %s' % r['wiki']   # "Spongy moth" leads to the article "Lymantria dispar", which uses that name
        elif is_scientific(title, r):
            name = cap(lab.get(qid))
            if name and not is_scientific(name, r): src = 'Wikidata label of %s' % qid
            else:
                names = [n for n in (com.get(qid) or []) if usable(n) and not is_scientific(n, r)]; cur = r.get('name')
                keep = next((n for n in names if n == cur or species.same_name(n, cur)), None)
                if keep: name, src = cur, 'listed as a common name on %s' % qid
                elif cur and not is_scientific(cur, r) and len((r.get('latin') or '').split()) == 1 and r['sid'] in converted_genera(): name, src = cap(r['latin']), 'LATIN: no common name for the genus on Wikipedia or Wikidata (%s): the Latin genus name (owner, 26 Nov)' % qid   # a genus row never takes one species' name
                elif cur and not is_scientific(cur, r): name, src = cur, 'no preferred common name on Wikipedia or Wikidata (%s): the current name is kept' % qid   # Wikidata's order is not evidence of a better name
                elif cur and is_scientific(cur, r) and len((r.get('latin') or '').split()) == 1: name, src = cur, 'LATIN: the genus row already has its Latin genus name and the Wikipedia article is the Latin title (owner, 26 Nov); a Wikidata common name is not evidence'   # R5: stays, not proposed for a rename
                elif names: name, src = cap(names[0]), 'first common name of %s' % qid
                elif cur and is_scientific(cur, r): name, src = cur, 'LATIN: no English common name on Wikipedia or Wikidata (%s): the row keeps its Latin name (R5d)' % qid   # R5d: nothing better exists, so it is not a problem to fix
                else: out.append((r, 'unresolved', None, 'the title %r and the Wikidata label %r are scientific names and Wikidata lists no English common name' % (title, lab.get(qid)))); continue
        else: name, src = re.sub(r'\s*\([^)]*\)$', '', title) or title, 'article title'   # "Nene (bird)": the bracket only tells pages apart, it is not part of the name
        same = name == r.get('name') or species.same_name(name, r.get('name'))
        out.append((r, 'latin' if src.startswith('LATIN: ') and not same else 'same' if same else 'change', name, src[7:] if src.startswith('LATIN: ') else src))
    # step 4: a current name that is a Wikipedia article other than the row's page is a more specific concept
    ask = [r['name'] for r, st, _, _ in out if st == 'change' and r.get('name')]
    own = titles_of(ask, get) if ask else {}
    otax = taxa_of([o[1] for o in own.values() if o], get)   # the taxon of each own article (P225), to tell the same species from another one
    res = []
    for r, st, n, s in out:
        o = own.get(r.get('name')) if st == 'change' else None
        page = found.get(r['wiki'])
        if o and page and o[0] != page[0]:
            t = otax.get(o[1])
            if on_genus(r, t): res.append((r, 'specific', o[0], "its own article %r is the genus (%s), broader than the species: never a page for a species row; the name stays as a wider common name (R5e) unless changed by hand" % (o[0], t)))
            elif r.get('sk') != 'taxon' or not t: res.append((r, 'specific', o[0], "its own article, not the row's page %r (no taxon on the article: check by hand)" % page[0]))
            elif not wrong_page(r, t): res.append((r, 'repoint', o[0], "the article %r is the row's own taxon (%s): point the row's page at it (now %r)" % (o[0], t, page[0])))
            else: res.append((r, 'wrongname', page[0], "the name is the article %r, which is another taxon (%s) than the row's own page %r: the row is wrongly named, rename it to %r (the other taxon may need a row of its own if it has a licensed picture)" % (o[0], t, page[0], page[0])))   # #1061, 30 Nov: wrong data, not a missing row
        else: res.append((r, st, n, s))
    return res

def report(res):
    ch = [x for x in res if x[1] == 'change']; un = [x for x in res if x[1] == 'unresolved']; same = [x for x in res if x[1] == 'same']; sp = [x for x in res if x[1] == 'specific']; wp = [x for x in res if x[1] == 'wrongpage']
    lines = ['rows looked at: %d; name already right: %d; would change: %d; own article, same taxon (repoint): %d; name is another taxon article (rename): %d; own article, check by hand: %d; wrong page (repoint): %d; cannot be settled: %d' % (len(res), len(same), len(ch), len([x for x in res if x[1] == 'repoint']), len([x for x in res if x[1] == 'wrongname']), len(sp), len(wp), len(un)), '', 'WOULD CHANGE (row | now | proposed | from)']
    lines += ['%s | %s | %s | %s' % (r['sid'], r.get('name'), n, s) for r, _, n, s in ch]
    rp = [x for x in res if x[1] == 'repoint']; nr = [x for x in res if x[1] == 'wrongname']
    lines += ['', 'REPOINT: the name is an article of the row\'s own taxon (row | now | its article | note)'] + ['%s | %s | %s | %s' % (r['sid'], r.get('name'), n, s) for r, _, n, s in rp]
    lines += ['', 'WRONG NAME: the name is an article of another taxon; rename to the row\'s own page (row | now | its page | note)'] + ['%s | %s | %s | %s' % (r['sid'], r.get('name'), n, s) for r, _, n, s in nr]
    lines += ['', 'OWN ARTICLE, CHECK BY HAND (row | now | its article | note)'] + ['%s | %s | %s | %s' % (r['sid'], r.get('name'), n, s) for r, _, n, s in sp]
    lines += ['', 'WRONG PAGE: repoint (row | now | why)'] + ['%s | %s | %s' % (r['sid'], r.get('name'), s) for r, _, _, s in wp]
    lines += ['', 'CANNOT BE SETTLED (row | now | why)'] + ['%s | %s | %s' % (r['sid'], r.get('name'), s) for r, _, _, s in un]
    return '\n'.join(lines)

def to_json(res, today):
    """{asOf, rows: {row id: [status, proposed name or '', why]}}: what the web decided for each row, for the data status page (build/status_page.py). The reason is kept only when the name is not already right."""
    return {'asOf': today, 'rows': {r['sid']: [st, n or '', '' if st == 'same' else s] for r, st, n, s in res}}

RENAME_CAP = 100   # all of a week's names in one run (owner, 23 Dec)

def rename_lines(rows, web, cap=RENAME_CAP, today=None):
    """updatespecies lines {"sid", "set": {"name": new}} for the rows the audit lists as `name_unchecked` (build/data_audit.py: the page title is only a Latin name, the web check found a better name, no other row has or wants it) whose web answer is a change, at most `cap` a run (#1471). `rows` are the audit's rows, `web` the saved web check {sid: [status, proposed name, why]}."""
    out = []
    for r in rows:
        v = (web or {}).get(r['id'])
        redirect = v[2][len('article redirect '):] if v and (v[2] or '').startswith('article redirect ') else ''
        if v and v[0] == 'change' and v[1] and v[1] != r.get('name') and usable(v[1]) and (r.get('name_unchecked') or (redirect and r.get('name_breaks_rule'))):
            if redirect:
                if today: out.append({'sid': r['id'], 'set': {'name': v[1], 'nameFrom': {'src': 'wikipedia-title', 'link': 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(redirect.replace(' ', '_')), 'at': today}}})
                continue
            q = re.search(r'\bQ\d+\b', v[2] or '')   # the web check says which Wikidata item gave the name ("Wikidata label of Q468659"); a rename without its source is refused (#1662)
            if not q or not today: continue
            out.append({'sid': r['id'], 'set': {'name': v[1], 'nameFrom': {'src': 'wikidata', 'id': q.group(0), 'at': today}}})
    return out[:cap]

def renames_from_file(root, audit, out):
    """No network (#1471): reads the web check the weekly refresh saved (`audit`, data/audit/rowtitles.json) and writes the updatespecies lines for the names it found to `out`. Returns the line count."""
    import data_audit
    saved = json.load(open(audit, encoding='utf-8')) or {}; web = saved.get('rows') or {}
    lines = rename_lines(data_audit.audit(root)[1], web, today=saved.get('asOf'))   # the day the web check read Wikidata, not the day it is applied
    json.dump(lines, open(out, 'w'), ensure_ascii=False)
    print('%d names ready to apply (at most %d a run)' % (len(lines), RENAME_CAP)); return len(lines)

def main(argv):
    if '--renames-from' in argv:
        i = argv.index('--renames-from'); renames_from_file(ROOT, argv[i + 1], argv[i + 2]); return
    import wm
    rows = scope(ROOT, '--all' in argv)
    if '--max' in argv: rows = rows[:int(argv[argv.index('--max') + 1])]
    res = decide(rows, wm.get)
    print(report(res))
    if '--json' in argv:
        import datetime
        out = argv[argv.index('--json') + 1]; os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, 'w', encoding='utf-8') as h: json.dump(to_json(res, datetime.date.today().isoformat()), h, ensure_ascii=False, separators=(',', ':'), sort_keys=True)

if __name__ == '__main__': main(sys.argv[1:])
