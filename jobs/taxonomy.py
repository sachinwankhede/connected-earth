#!/usr/bin/env python3
"""taxonomy.py: kingdom, phylum, class, order and family for every species of kind "taxon" (#254), from the GBIF backbone.
Writes two sidecar files, both keyed by species id (sid), by this job only:
  each species row's own `tax`        accepted match {kingdom, phylum, class, order, family, rank, key, match, conf, gname, src, at} (#1802; there is no taxonomy.json any more)
  data/species/taxonomy_review.json  doubtful or missing matches {sid: {match, conf, gname, rank, kingdom, why, at}}: the owner looks at these; nothing is guessed
A species that is no longer a taxon is dropped from both files; data/species/taxonomy_manual.json (by hand) wins over GBIF.
Resumable: a species already in either file is skipped. LIMIT=n does at most n species this run (0 = all left).
RETRY_REVIEW=1 looks at the whole review list again; REDO=sid,sid looks at those species again (accepted or not).
When the match service cannot decide, a name search is tried (match `name-search`).
Groups and resources get no taxonomy. Nothing here touches the species rows, the built pages or api/."""
import datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'lib')); import fetch   # every download goes through the allowed-sources guard (lib/fetch.py)
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'build'))
REVIEW = os.path.join(ROOT, 'data', 'species', 'taxonomy_review.json')
MANUAL = os.path.join(ROOT, 'data', 'species', 'taxonomy_manual.json')   # entered by hand, for names GBIF cannot decide; wins over everything
UA = {'User-Agent': 'ConnectedEarth/1.0 (+https://connected-earth-5ps.pages.dev/)'}
GAP = 0.15            # seconds between requests: polite, and about 4,950 species take 15 minutes
FUZZY_CONF = 95       # a spelling variant needs this much confidence, plus the same genus and at most two letters of difference
MIN_CONF = 90         # an exact match below this goes to the review list
HIGHER_OK = ('GENUS', 'FAMILY', 'ORDER', 'CLASS', 'PHYLUM')   # ranks above species that count as a match when the name is the same
RANKS = ('kingdom', 'phylum', 'class', 'order', 'family')

def today(): return datetime.date.today().isoformat()

def edits(a, b):
    """Number of single-letter changes between two strings (Levenshtein)."""
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1): cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]

def lookup(row):
    """Ask GBIF. A name that belongs to several kingdoms comes back as NONE ("Multiple equal matches", e.g. Ficus or Salix alba); for a producer, ask again once per likely kingdom and keep the first real answer."""
    resp = gbif(row['latin'], hint(row))
    if resp.get('matchType') == 'NONE' and 'Multiple equal matches' in (resp.get('note') or '') and row.get('tl') == 1:
        for k in ('Plantae', 'Chromista', 'Fungi', 'Bacteria'):
            r = gbif(row['latin'], k)
            if r.get('matchType') in ('EXACT', 'HIGHERRANK') and r.get('rank') != 'KINGDOM': return r
    return resp

def hint(row):
    """Consumers (tl 2 and up) are animals, which settles names shared by an animal and a plant; producers (tl 1) can be plants, algae or fungi, so no hint."""
    return 'Animalia' if row.get('tl', 0) >= 2 else None

def classify(row, resp, at=None):
    """(accepted, record): decide from one GBIF match response. Pure, so it is tested without the network."""
    at = at or today()
    mt = (resp or {}).get('matchType', 'NONE'); conf = (resp or {}).get('confidence', 0) or 0
    base = {'match': mt.lower(), 'conf': conf, 'gname': (resp or {}).get('scientificName', ''), 'rank': (resp or {}).get('rank', '')}
    latin = (row.get('latin') or '').lower(); canon = (resp or {}).get('canonicalName', '') or ''; canon = canon.lower()
    kind = 'exact'
    if mt == 'HIGHERRANK' and resp.get('rank') in HIGHER_OK + ('SPECIES',) and canon and (latin == canon or latin.startswith(canon + ' ')):
        kind = 'higher-rank'   # GBIF calls a genus or species name that is the start of ours (a subspecies, "Opuntia species") a "higher rank" match: its kingdom to family are the same as ours; never a bare kingdom
    elif mt == 'FUZZY' and conf >= FUZZY_CONF and canon and canon.split()[0] == latin.split()[0] and edits(canon, latin) <= 2:
        kind = 'fuzzy'         # a spelling variant (rueppelli / rueppellii), same genus, at most two letters apart
    elif mt != 'EXACT': return False, dict(base, why='no exact match' if mt == 'NONE' else 'only a %s match' % mt.lower().replace('higherrank', 'higher-rank'), at=at)
    if conf < MIN_CONF: return False, dict(base, why='confidence %s is below %d' % (conf, MIN_CONF), at=at)
    if not resp.get('kingdom'): return False, dict(base, why='no kingdom in the answer', at=at)
    h = hint(row)
    if row.get('tl') == 1 and resp['kingdom'] == 'Animalia': return False, dict(base, kingdom='Animalia', why='a producer matched an animal (kingdom Animalia)', at=at)   # e.g. the growth form "Liana" matched an insect genus of that name
    if h and resp['kingdom'] != h: return False, dict(base, kingdom=resp['kingdom'], why='a consumer matched kingdom %s, expected %s' % (resp['kingdom'], h), at=at)
    rec = {k: resp[k] for k in RANKS if resp.get(k)}
    rec.update(rank=resp.get('rank', ''), key=resp.get('usageKey'), match=kind, conf=conf, gname=resp.get('scientificName', ''), src='gbif', at=at)
    return True, rec

BACKBONE = 'd7dddbf4-2cf0-4f39-9b2a-bb099caae36c'   # the GBIF backbone dataset
PICK_RANKS = HIGHER_OK + ('SPECIES', 'SUBSPECIES')

def pick(row, results, at=None):
    """(accepted, record) from a GBIF name search (every taxon carrying this name, in any kingdom). The match service gives up on names that several kingdoms share or that only exist as a family or genus; the name search lists them all.
    Accept only when exactly one ACCEPTED taxon has exactly our name, in a kingdom that fits (animals for consumers, anything else for producers). Pure, so it is tested without the network."""
    at = at or today(); latin = (row.get('latin') or '').lower()
    ok_kingdom = (lambda k: k == 'Animalia') if row.get('tl', 0) >= 2 else (lambda k: k != 'Animalia')
    hits = [r for r in results if (r.get('canonicalName') or '').lower() == latin and r.get('taxonomicStatus') == 'ACCEPTED' and r.get('rank') in PICK_RANKS and ok_kingdom(r.get('kingdom') or '')]
    if len(hits) != 1: return False, {'match': 'name-search', 'why': ('no accepted taxon with this name in a fitting kingdom' if not hits else '%d accepted taxa share this name' % len(hits)), 'at': at}
    r = hits[0]
    rec = {k: r[k] for k in RANKS if r.get(k)}
    rec.update(rank=r['rank'], key=r.get('key'), match='name-search', gname=r.get('scientificName', ''), src='gbif', at=at)
    return True, rec

def by_name(row, tries=4):
    url = 'https://api.gbif.org/v1/species?' + urllib.parse.urlencode({'name': row['latin'], 'datasetKey': BACKBONE, 'limit': 50})
    for n in range(tries):
        time.sleep(GAP)
        try: return json.loads(fetch.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()).get('results', [])
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(20 * (n + 1)); continue
            if e.code >= 500: time.sleep(5 * (n + 1)); continue
            raise
        except Exception: time.sleep(5 * (n + 1))
    raise RuntimeError('GBIF did not answer for %r' % row['latin'])

def gbif(name, kingdom=None, tries=4):
    q = {'name': name, 'strict': 'false'}
    if kingdom: q['kingdom'] = kingdom
    url = 'https://api.gbif.org/v1/species/match?' + urllib.parse.urlencode(q)
    for n in range(tries):
        time.sleep(GAP)
        try: return json.loads(fetch.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read())
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(20 * (n + 1)); continue
            if e.code >= 500: time.sleep(5 * (n + 1)); continue
            raise
        except Exception: time.sleep(5 * (n + 1))
    raise RuntimeError('GBIF did not answer for %r' % name)

def save(path, d):
    t = path + '.tmp'
    json.dump(d, open(t, 'w'), ensure_ascii=False, indent=0, sort_keys=True); os.replace(t, path)

def main():
    import species
    rows = {r['sid']: r for r in species.table().values() if r.get('sk') == 'taxon'}
    got = dict(species.taxonomy())   # the matches now in the rows; the run's result goes back into them at the end (#1802)
    rev = json.load(open(REVIEW)) if os.path.exists(REVIEW) else {}
    for d in (got, rev):   # a species that stopped being a taxon (turned into a group) drops out
        for sid in [x for x in d if x not in rows]: del d[sid]
    manual = json.load(open(MANUAL)) if os.path.exists(MANUAL) else {}
    for sid, m in manual.items():
        if sid in rows: got[sid] = dict(m, match='manual', src='manual', at=today()) if got.get(sid, {}).get('src') != 'manual' else got[sid]; rev.pop(sid, None)
    if os.environ.get('RETRY_REVIEW') == '1': rev = {}   # look at the doubtful ones again (after a rule change)
    redo = {x.strip().lower() for x in os.environ.get('REDO', '').split(',') if x.strip()}   # species ids to look at again, whether accepted or in review
    for sid in redo & (set(got) | set(rev)): got.pop(sid, None); rev.pop(sid, None)
    todo = sorted(set(rows) - set(got) - set(rev))
    limit = int(os.environ.get('LIMIT', '0') or 0)
    if limit: todo = todo[:limit]
    print(len(todo), 'to match (%d done, %d to review)' % (len(got), len(rev)), flush=True)
    for n, sid in enumerate(todo, 1):
        row = rows[sid]
        ok, rec = classify(row, lookup(row))
        if not ok and not rec['why'].startswith(('a producer matched an animal', 'a consumer matched', 'confidence')):   # the match service could not decide: list every taxon with this name instead
            ok2, rec2 = pick(row, by_name(row))
            if ok2: ok, rec = ok2, rec2
        (got if ok else rev)[sid] = rec
        if n % 50 == 0 or n == len(todo): save(REVIEW, rev); print(n, 'of', len(todo), flush=True)
    save(REVIEW, rev)
    sys.path.insert(0, os.path.join(ROOT, 'jobs')); import recheck; c, m = recheck.fill_tax(ROOT, dry=False, tax=got)   # the match goes into each species' own record (#1802), through the row writer
    print('rows updated: %d; taxon rows with no match: %d' % (c, m))
    print('done: %d matched, %d to review' % (len(got), len(rev)))

if __name__ == '__main__': main()
