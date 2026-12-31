#!/usr/bin/env python3
"""identity.py (#1061, option 5): READ-ONLY. Maps every row (taxon, group, resource) to the Wikidata item of its Wikipedia page, so identity can be judged on the item
(one item, one row) instead of on page titles. For each row it records: the item id (QID) or why there is none (page missing, disambiguation page, no row page), the
item's taxon rank (P105, as an item id) and taxon name (P225) when it is a taxon. Writes data/audit/identity.json = {asOf, ranks:{id:label}, rows:{sid:[qid, rank id, taxon name, kind, why]}}.
It changes no row. Needs the web (en.wikipedia.org, www.wikidata.org, through lib/wm.py), so it runs in a GitHub job.
  python3 jobs/identity.py --json data/audit/identity.json [--max N]"""
import glob, json, os, re, sys, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build')); sys.path.insert(0, os.path.join(ROOT, 'lib')); sys.path.insert(0, os.path.join(ROOT, 'jobs'))
import species
import sameplace
import rowtitles as RT
WDR = 'https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=claims&ids='

def rank_of(ids, get):
    """{item id: (rank item id or '', taxon name or '')} from P105 and P225."""
    out = {}; ids = sorted(set(i for i in ids if i))
    for i in range(0, len(ids), 20):
        for k, v in ((get(WDR + '|'.join(ids[i:i + 20])) or {}).get('entities') or {}).items():
            cl = v.get('claims') or {}
            def first(p):
                for c in cl.get(p) or []:
                    val = ((c.get('mainsnak') or {}).get('datavalue') or {}).get('value')
                    if val: return val
            r = first('P105'); t = first('P225')
            out[k] = ((r or {}).get('id', '') if isinstance(r, dict) else '', t if isinstance(t, str) else '')
    return out

def rows_in(root):
    return sorted((r for r in species.table(root).values() if r.get('sid')), key=lambda r: r['sid'])

def decide(rows, get):
    """{sid: [qid, rank id, taxon name, kind, why]}; qid is '' when none and `why` says so."""
    found = RT.titles_of([r['wiki'] for r in rows if r.get('wiki')], get)
    info = rank_of([f[1] for f in found.values() if f], get)
    out = {}
    for r in rows:
        w = r.get('wiki'); f = found.get(w) if w else None
        if not w: q, why = '', 'row has no page'
        elif not f: q, why = '', 'page missing, a disambiguation page or a section redirect'
        elif not f[1]: q, why = '', 'page has no Wikidata item'
        else: q, why = f[1], ''
        rk, tx = info.get(q, ('', '')) if q else ('', '')
        out[r['sid']] = [q, rk, tx, r.get('sk') or '', why]
    return out

ONLY_SPECIES = r'mono(?:typic|specific) (?:[\w-]+ ){0,4}genus|(?:sole|only|single) (?:known |living |extant )?species'

def single_species(rows, res, labels, get):
    """[sid]: species rows whose page is their own genus and says the genus has no other species (Wikipedia writes one article for both), so the page is right (owner, 23 Dec)."""
    out = []
    for r in rows:
        v = res.get(r['sid']); words = (r.get('latin') or '').split()
        if not v or v[3] != 'taxon' or len(words) < 2 or labels.get(v[1]) != 'genus' or v[2] != words[0]: continue
        if re.search(ONLY_SPECIES, RT.intro(r['wiki'], get), re.I): out.append(r['sid'])
    return sorted(out)

GBIF = 'https://api.gbif.org/v1/species/'
GBIF_SECONDS = 1500   # the job stops asking GBIF after this long and keeps last run's answers for the rest; a weekly run does the whole list over a few runs at worst

def gbif_names(keys, get, old=None, seconds=GBIF_SECONDS, clock=None):
    """{sid: [accepted canonical name, status, accepted key]} for {sid: GBIF key} (#1760): what GBIF says today about the usage each taxon row was matched to. A synonym answers with the name of its accepted usage.
    taxonomy.json is written once per row, so a rename after that never reached it. A key GBIF does not answer for keeps last run's answer; rows are asked in turn, oldest answer first, until `seconds` run out."""
    import time
    clock = clock or time.time; t0 = clock(); out = dict(old or {})
    order = sorted(keys, key=lambda k: (k in out, k))   # rows without an answer first
    for sid in order:
        if clock() - t0 > seconds: break
        try:
            d = get(GBIF + str(keys[sid]))
            if not isinstance(d, dict) or not d.get('canonicalName'): continue
            st = d.get('taxonomicStatus') or ''; acc = d.get('acceptedKey') or d.get('key') or keys[sid]
            name = d['canonicalName']
            if acc != d.get('key') and st != 'ACCEPTED':
                a = get(GBIF + str(acc))
                if isinstance(a, dict) and a.get('canonicalName'): name = a['canonicalName']
                else: continue
            out[sid] = [name, st, acc]
        except Exception: continue   # a row GBIF would not answer for this time keeps its old answer
    return out

def gbif_changes(rows, names):
    """{sid: [row's Latin name, GBIF accepted name, status]} for taxon rows whose Latin name (hybrid sign dropped) is not the accepted name GBIF gives today."""
    norm = lambda x: ' '.join((x or '').replace('\u00d7', ' ').split()).lower()
    return {r['sid']: [r.get('latin'), names[r['sid']][0], names[r['sid']][1]] for r in rows if r.get('sk') == 'taxon' and r['sid'] in names and norm(r.get('latin')) != norm(names[r['sid']][0])}

RENAME_CAP = 25

def rename_lines(rows, changes, cap=RENAME_CAP, wikidata=None):
    """(lines, skipped) for the apply step (#1760): updatespecies lines that give a taxon row the name GBIF accepts today ({"sid","set":{"latin":new}} then {"sid","retaxonomy":true}, so the taxonomy entry is looked up again), at most `cap` rows a run.
    `wikidata` is {sid: taxon name} from the same run: a name Wikidata still uses for the row's page is kept, because GBIF alone calls some current names synonyms (owner 31 Dec).
    A rename is clean when the new name is not already another taxon row's name (R5a; GBIF folding two rows into one is never merged by the job) and the rank is kept or moves between species and subspecies keeping the last word. The rest is listed in `skipped` as [sid, old, new, why] and left for a person to decide; the row writer still checks every rule."""
    norm = lambda x: ' '.join((x or '').replace('\u00d7', ' ').split()).lower()
    taken = {}
    for r in rows:
        if r.get('sk') == 'taxon': taken.setdefault(norm(r.get('latin')), []).append(r['sid'])
    lines, skipped = [], []
    for sid, (old, new, st) in sorted(changes.items()):
        a, b = norm(old).split(), norm(new).split()
        if norm((wikidata or {}).get(sid)) == norm(old): skipped.append([sid, old, new, 'Wikidata still uses the old name']); continue
        if any(o != sid for o in taken.get(norm(new), [])): skipped.append([sid, old, new, 'folded into another row, kept']); continue   # a lump of two rows is never merged by the job (#1775)
        if len(a) != len(b) and not ({len(a), len(b)} == {2, 3} and a[-1] == b[-1]): skipped.append([sid, old, new, 'another rank']); continue   # species <-> subspecies with the same last word moves; genus or family changes do not
        if len(lines) >= 2 * cap: skipped.append([sid, old, new, 'over the cap, next run']); continue
        lines += [{'sid': sid, 'set': {'latin': new}}, {'sid': sid, 'retaxonomy': True}]
    return lines, skipped

def taxon_changes(old, new):
    """{sid: [old taxon name, new taxon name]} for rows whose Wikipedia page now names another taxon than in the last run (#1693: a page that Wikipedia/Wikidata re-filed under another scientific name). Rows missing from either run are not listed."""
    out = {}
    for sid, v in (new or {}).items():
        o = (old or {}).get(sid)
        if o and v[2] and o[2] and o[2] != v[2]: out[sid] = [o[2], v[2]]
    return out

def shared_items(res):
    """{item id: [sids]} for rows whose Wikipedia pages resolve to one Wikidata item (R11, #1706): Wikipedia merges and renames articles after a row was made, so two rows can end up on one species. A row with no item is not listed."""
    by = {}
    for sid, v in (res or {}).items():
        if v[0]: by.setdefault(v[0], []).append(sid)
    return {q: sorted(s) for q, s in by.items() if len(s) > 1}

def place_pages(root):
    """{place id: (place, outline or None, {page title: what cites it})}: the Wikipedia pages a place's sources and picture come from."""
    out = {}
    for f in sorted(glob.glob(os.path.join(root, 'data', 'places', '*.json'))):
        if os.path.basename(f) in ('order.json', 'links.json'): continue
        p = json.load(open(f, encoding='utf-8')); pid = os.path.basename(f)[:-5]; use = {}
        for x in p.get('sources') or []:
            if sameplace.title_of(x.get('url')): use.setdefault(sameplace.title_of(x.get('url')), 'source')
        for g in glob.glob(os.path.join(root, 'photos', 'place-records', '*', pid + '.json')):
            t = sameplace.title_of((json.load(open(g, encoding='utf-8')).get('pic') or {}).get('w'))
            if t: use[t] = use[t] + ' and picture' if t in use else 'picture'
        o = os.path.join(root, 'data', 'outlines', pid + '.json')
        if use: out[pid] = (p, json.load(open(o, encoding='utf-8')) if os.path.exists(o) else None, use)
    return out

def decide_places(found, get):
    """{place id: [[page, what cites it, why it is not shown to be about the place, stage]]}, only for places with such a page (lib/sameplace.py). A report: nothing is removed or blocked."""
    info = sameplace.pages([t for _, _, use in found.values() for t in use], get); out = {}
    for pid, (p, outline, use) in found.items():
        bad = [[t, use[t], why, p.get('stage') or 'main'] for t in sorted(use) if t in info for why in [sameplace.why_not(p, info[t], outline, t)] if why and ('source' in use[t] or why.endswith('km away'))]   # a picture's page address is built from the name, so only its distance says something
        if bad: out[pid] = bad
    return out

def to_json(res, labels, today, gbif=None, single=None, places=None):
    d = {'asOf': today, 'ranks': labels, 'rows': res}
    if places is not None: d['places'] = places   # {place id: [[page, used by, why, stage]]}
    if single: d['single'] = single
    if gbif: d['gbif'] = gbif   # {sid: [accepted name, status, accepted key]}, from GBIF today (#1760)
    return d

def renames_from_file(root, audit, out):
    """No network (#1760): read the GBIF answers the weekly run saved in `audit` (data/audit/identity.json) and write the updatespecies lines for the clean renames to `out`. Returns the line count / 2."""
    rows = rows_in(root)
    saved = json.load(open(audit, encoding='utf-8')) or {}
    gb = saved.get('gbif') or {}
    wd = {sid: v[2] for sid, v in (saved.get('rows') or {}).items() if v[2]}
    lines, skipped = rename_lines(rows, gbif_changes(rows, gb), wikidata=wd)
    json.dump(lines, open(out, 'w'))
    print('%d renames ready to apply, %d left for a person%s' % (len(lines) // 2, len(skipped), ''.join('\n  skipped %s: %s -> %s (%s)' % tuple(x) for x in skipped[:30])))
    return len(lines) // 2

def main(argv):
    if '--renames-from' in argv:
        i = argv.index('--renames-from'); renames_from_file(ROOT, argv[i + 1], argv[i + 2]); return
    import wm, datetime
    rows = rows_in(ROOT)
    if '--max' in argv: rows = rows[:int(argv[argv.index('--max') + 1])]
    res = decide(rows, wm.get)
    labels = RT.labels_of([v[1] for v in res.values()], wm.get)
    print('%d rows, %d with an item, %d taxa, %d without a page or item' % (len(res), sum(1 for v in res.values() if v[0]), sum(1 for v in res.values() if v[1]), sum(1 for v in res.values() if not v[0])))
    if '--json' in argv:
        out = argv[argv.index('--json') + 1]
        try: old = json.load(open(out, encoding='utf-8')).get('rows')
        except (OSError, ValueError): old = None
        keys = {}
        try:
            tax = species.taxonomy(ROOT)   # each row's own match (#1802)
            keys = {r['sid']: tax[r['sid']]['key'] for r in rows if r.get('sk') == 'taxon' and (tax.get(r['sid']) or {}).get('key')}
        except (OSError, ValueError): pass
        try: oldg = json.load(open(out, encoding='utf-8')).get('gbif')
        except (OSError, ValueError): oldg = None
        gb = {} if '--no-gbif' in argv else gbif_names(keys, wm.get, oldg)
        gch = gbif_changes(rows, gb)
        print('%d taxon rows whose Latin name is not what GBIF accepts today (of %d answers)%s' % (len(gch), len(gb), ''.join('\n  %s: %s -> %s (%s)' % (k, v[0], v[1], v[2]) for k, v in sorted(gch.items())[:30])))
        if '--renames' in argv:
            lines, skipped = rename_lines(rows, gch)
            json.dump(lines, open(argv[argv.index('--renames') + 1], 'w'))
            print('%d renames ready to apply, %d left for a person%s' % (len(lines) // 2, len(skipped), ''.join('\n  skipped %s: %s -> %s (%s)' % tuple(x) for x in skipped[:30])))
        ch = taxon_changes(old, res)
        print('%d rows whose page now names another taxon than last run%s' % (len(ch), ''.join('\n  %s: %s -> %s' % (k, v[0], v[1]) for k, v in sorted(ch.items())[:30])))
        sh = shared_items(res)
        print('%d Wikidata items held by more than one row%s' % (len(sh), ''.join('\n  %s: %s' % (q, ' '.join(v)) for q, v in sorted(sh.items())[:30])))
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, 'w', encoding='utf-8') as h: json.dump(to_json(res, labels, datetime.date.today().isoformat(), gb, single_species(rows, res, labels, wm.get), decide_places(place_pages(ROOT), wm.get)), h, ensure_ascii=False, separators=(',', ':'), sort_keys=True)

if __name__ == '__main__': main(sys.argv[1:])
