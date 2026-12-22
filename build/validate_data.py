#!/usr/bin/env python3
"""validate_data.py [root]: format checks for the data files that are not places (places have build/validate.py).
Species table, journeys, outlines, species pictures (by species id). Prints one line per problem and exits 1 if there is any."""
import json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))
import journeys as journeys_lib   # the one reader of a journey in either shape (#1080)
HERE = os.path.dirname(os.path.abspath(__file__))
DIRTY_AUTHOR_IS_ERROR = True   # the cleanauthors data merged on 15 Nov (#930), so the validator fails a place picture whose author is not in the stored form (lib/author_clean.py)
OUTLINE_DUPLICATE_RING_LIMIT = 0   # outlines that store one ring twice (20 Dec, #1845): the inside test counts a point in two identical rings as outside; a ratchet, 0 once data-outlines dedupe has run
OUTSIDE_IS_ERROR = True   # a place's own point more than 5 km outside its own outline (#977; lib/outline_check.py) fails a data pull request (#1004: the 22 places were fixed by jobs/fixoutlinepoints.py, 17 Nov)

def load(root, *p):
    path = os.path.join(root, *p)
    return json.load(open(path)) if os.path.exists(path) else None

SCHEMAS = os.path.join(HERE, 'schemas')
_validators = {}
def shape(obj, kind, where, errs):
    """Check one object against build/schemas/<kind>.schema.json (the written contract of that file); one error line per problem, with the path of the bad value."""
    import jsonschema
    if kind not in _validators:
        schema = json.load(open(os.path.join(SCHEMAS, kind + '.schema.json')))
        _validators[kind] = jsonschema.Draft202012Validator(schema)
    for e in sorted(_validators[kind].iter_errors(obj), key=lambda e: [str(p) for p in e.absolute_path]):
        path = '/'.join(str(p) for p in e.absolute_path)
        errs.append('%s%s: %s' % (where, ' [%s]' % path if path else '', e.message[:160]))

# Two places must not share one `imgwiki` (the Wikipedia title the place's picture and links come from; #887, #908).
# The ten places that shared five titles were fixed in #908 (data-fiximgwiki: six got their own title, the duplicate sdponca was removed, 15 Nov), so the check is an ERROR: it fails the data pull request.
SHARED_IMGWIKI_IS_ERROR = True

def shared_imgwiki(root):
    """{title: [place ids]} for every `imgwiki` used by more than one place (reads only that field of each file)."""
    by = {}; full = os.path.join(root, 'data/places')
    if os.path.isdir(full):
        for f in sorted(os.listdir(full)):
            if not f.endswith('.json') or f in ('order.json', 'links.json'): continue
            try: e = json.load(open(os.path.join(full, f)))
            except (OSError, ValueError): continue
            t = e.get('imgwiki') if isinstance(e, dict) else None
            if isinstance(t, str) and t: by.setdefault(t, []).append(f[:-5])
    return {t: ids for t, ids in by.items() if len(ids) > 1}

# docs/ADD-PLACE.md section 3 (#1214, owner 30 Nov): a place's `id` is its file name, and no two places are the same place (the same name within the duplicate distance, or a point within the near distance that shares a distinctive word: lib/places.py identify).
# PLACE_DUPLICATE_LIMIT holds the pairs that exist today (six, listed by the test); a pull request may lower it (merge or retire a place) but never raise it. The add process (lib/places.py) refuses a new duplicate.
PLACE_DUPLICATE_LIMIT = 0
# DATA-RULES P7 (docs/PROMOTION.md): every place, pilot included (owner 6 Dec 2026: the place rules are rules of the data, not only of a promotion), meets the floors and has a source behind every link (lib/admission.py). PLACE_ADMISSION_LIMIT holds the places that do not today
# (306 on 6 Dec morning, 207 after the cleanup and regenerate batches, 176 once the family-level cap was removed (owner 6 Dec), 99 after the four regenerate runs on the 176 places that missed a floor (#1395 to #1398), 97 after #1399, 87 after species were added first and regenerate ran again (#1403 to #1407); lowered by each pull request that fixes places); a pull request may lower it, never raise it. The place writer refuses a new place that falls short and an update that adds a problem.
PLACE_ADMISSION_LIMIT = 0   # 9 Dec (owner): 58 places that missed a floor are in pilot (#1432, #1435); none on main (#1326)
BASE_NODE_LIMIT = 0   # N7 (#1544, 22 Dec): no main place lacks sunlight, rainfall, soil or decomposers; the base nodes were added to all 1,180
PLACE_UNSOURCED_LIMIT = 0   # place rule 2 on its own (owner 6 Dec: no data is better than bad data): no place has a feeding link without a record (code `a` or no entry), measured 0 places on 6 Dec; never raise it. Without it a hand edit could add unsourced links while the combined limit above still held
NODE_ORPHAN_LIMIT = 1      # N6: an entry in photos/node_*.json for a concept no place shows. 1 today (1 Dec: lake-titicaca); a pull request may lower it, never raise it

def place_pairs(root):
    """[(id, id)] of places that are the same place by lib/places.py's rules, sorted."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))
    import contracts, places
    full = os.path.join(root, 'data/places'); es = []
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        if isinstance(e, dict) and isinstance(e.get('lat'), (int, float)) and isinstance(e.get('lon'), (int, float)): es.append((f[:-5], e['name'] if isinstance(e.get('name'), str) else '', e['lat'], e['lon'], places.toks(e.get('name'))))
    es.sort(key=lambda t: t[2]); out = []; reach = max(contracts.PLACE_SAME_NAME_KM, contracts.PLACE_NEAR_KM) / 111.0 + 0.01
    for i, a in enumerate(es):
        for b in es[i + 1:]:
            if b[2] - a[2] > reach: break
            d = places.km(a[2], a[3], b[2], b[3]); x, y = a[4], b[4]
            if (d <= contracts.PLACE_SAME_NAME_KM and x and y and len(x & y) / len(x | y) > 0.5) or (d <= contracts.PLACE_NEAR_KM and x & y): out.append(tuple(sorted((a[0], b[0]))))
    return sorted(out)

def place_admission(root):
    """[(id, problems)] of every place, pilot included (owner 6 Dec 2026: the place rules apply to all places, not only to a place being promoted), that miss the rules of lib/admission.py, sorted by id."""
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(here), 'lib')); sys.path.insert(0, here)
    import admission, species
    tab = species.table(root)
    full = os.path.join(root, 'data/places'); out = []
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        if isinstance(e, dict) and e.get('nodes'):
            try: e = species.join(e, tab)   # as the build reads it: trophic levels from the rows, the shared evidence
            except (KeyError, TypeError, ValueError, SystemExit): continue
            w = admission.problems(e, lambda n: n.get('tl') or 0, pilot=e.get('stage') == 'pilot', has_picture=admission.pictured(e, root), unevidenced=None if e.get('stage') == 'pilot' else admission.unevidenced(e, root, tab))   # a pilot place only has to be free of bad data (owner 8 Dec: missing data is allowed in pilot)
            if w: out.append((f[:-5], w))
    return out

def implausible_links(root):
    """['place: eaten -> eater: why'] for links the taxonomy shows cannot be right (#1410, lib/admission.implausible_link); none are allowed, in main or pilot."""
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(here), 'lib'))
    import admission
    sys.path.insert(0, HERE); import species
    tax = species.taxonomy(root)   # each row's own match (#1802)
    if not tax: return []
    out = []; full = os.path.join(root, 'data/places')
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        if not isinstance(e, dict) or not e.get('nodes'): continue
        sp = {n.get('id'): n.get('sp') for n in e['nodes'] if isinstance(n, dict)}
        for r in e.get('raw') or []:
            why = len(r) >= 2 and admission.implausible_link(tax.get(sp.get(r[0])), tax.get(sp.get(r[1])))
            if why: out.append('%s: %s -> %s (%s -> %s): %s' % (f[:-5], r[0], r[1], sp.get(r[0]), sp.get(r[1]), why))
    return out

def place_errors(root):
    errs = []; full = os.path.join(root, 'data/places')
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        if not re.fullmatch(r'[a-z][a-z0-9]*', f[:-5]) and f not in ('order.json', 'links.json'): errs.append('place file %s: an id is lowercase letters and digits and starts with a letter (P2)' % f)
        if isinstance(e, dict) and 'id' in e and e['id'] != f[:-5]: errs.append('place file %s: its id is %r; the id is the file name (P1, docs/ADD-PLACE.md)' % (f, e.get('id')))
    short = place_admission(root)
    if len(short) > PLACE_ADMISSION_LIMIT: errs.append('places that miss the floors or the link records: %d, over the limit of %d (P7): a place is added through lib/places.py, which refuses one. First: %s' % (len(short), PLACE_ADMISSION_LIMIT, ', '.join('%s (%s)' % (i, w[0]) for i, w in short[:5])))
    unsourced = [i for i, w in short if any(x.endswith('links without evidence') for x in w)]
    if len(unsourced) > PLACE_UNSOURCED_LIMIT: errs.append('places with a feeding link that has no record: %d, over the limit of %d (P7, place rule 2): a link needs a GloBI record or a Wikipedia sentence; the place writer refuses one without. First: %s' % (len(unsourced), PLACE_UNSOURCED_LIMIT, ', '.join(unsourced[:5])))
    bad_links = implausible_links(root)
    if bad_links: errs.append('%d link(s) the taxonomy shows cannot be right (#1410), none are allowed: %s' % (len(bad_links), '; '.join(bad_links[:5])))
    pairs = place_pairs(root)
    if len(pairs) > PLACE_DUPLICATE_LIMIT: errs.append('places that are the same place: %d pairs, over the limit of %d (P3): add places through lib/places.py, which refuses a duplicate. Pairs: %s' % (len(pairs), PLACE_DUPLICATE_LIMIT, ', '.join('%s/%s' % p for p in pairs[:5])))
    return errs

def place_ids(root):
    ids = set()
    full = os.path.join(root, 'data/places')
    if os.path.isdir(full): ids |= {f[:-5] for f in os.listdir(full) if f.endswith('.json')}
    return ids

def local_ids(root):
    """Places whose level is "local": the app loads their entries on demand, so a journey must not end at one (#406)."""
    out = set(); full = os.path.join(root, 'data/places')
    if os.path.isdir(full):
        for f in os.listdir(full):
            if not f.endswith('.json') or f in ('order.json', 'links.json'): continue
            try: e = json.load(open(os.path.join(full, f)))
            except (OSError, ValueError): continue
            if isinstance(e, dict) and e.get('level') == 'local': out.add(f[:-5])
    return out

def species_sid_errors(spw, sids):
    """What lib/species_photos.SpeciesPhotos.check() does not see (#934 phase 6): every list is keyed by a species id that is a row of data/species/rows, and no file of the picture folders
    is of a kind the writer never makes (check() only counts .webp in photos/species)."""
    import species_photos as spm
    errs = []
    for label, d in (('species-records (picture)', spw.pics), ('species-records (medium)', spw.medium), ('species-records (large)', spw.large), ('species_missing.json', spw.miss_), ('species_tried.json', spw.tried)):
        for sid in sorted(set(d) - sids): errs.append('photos/%s: %r is not a species row' % (label, sid))
    for parts in (spm.SMALL_DIR, spm.MEDIUM_DIR, spm.LARGE_DIR):
        for f in sorted(spw._files(parts)):
            if not f.endswith('.webp'): errs.append('%s/%s is not a .webp picture (nothing writes it)' % ('/'.join(parts), f))
    return errs

OBLIGATE_EATEN_LIMIT = 0    # D6: eaten (kind e) links whose consumer is an obligate scavenger (lib/contracts.json obligateScavengers). 0 since the data-diets pull request of 1 Dec (#1273); a pull request may lower it, never raise it
def obligate_eaten(root):
    """D6: the eaten (kind e) links whose consumer is an obligate scavenger (lib/contracts.json obligateScavengers), as [(place file, prey sp, consumer sp)]."""
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'lib')); import contracts
    sys.path.insert(0, HERE); import species
    tax = species.taxonomy(root); out = []; full = os.path.join(root, 'data/places')
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json') or f in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        if not isinstance(e, dict): continue
        sp = {n.get('id'): n.get('sp') for n in (e.get('nodes') or [])}
        for r in e.get('raw') or []:
            if len(r) >= 2 and (len(r) < 3 or r[2] != 's') and contracts.obligate_scavenger(tax.get(sp.get(r[1]))): out.append((f, sp.get(r[0]), sp.get(r[1])))
    return out

NAME_OVERRIDE_LIMIT = 0    # #887 step 7: a place node names its species by id and keeps a `name` or `wiki` of its own only when it differs from the species row. These are the counts left after
WIKI_OVERRIDE_LIMIT = 0    # the case-and-punctuation-only names were dropped (17 Nov); a pull request may lower them (edit the number) but never raise them: a change of name or page belongs in the species row.

def override_errors(root, sp):
    """A place node must not repeat the row's name in other capitals, and the number of nodes with a name or wiki of their own must not grow."""
    import species
    by_sid = {r['sid']: r for r in sp.values() if r.get('sid')}; errs = []; names = wikis = 0
    full = os.path.join(root, 'data/places')
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json') or f in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        for n in (e.get('nodes') or []) if isinstance(e, dict) else []:
            row = by_sid.get(n.get('sp'))
            if not row: continue
            if 'name' in n:
                names += 1
                if species.same_name(n['name'], row.get('name')): errs.append('data/places/%s: node %s has name %r, the species row says %r (same name; drop the name the node holds itself: update the place through lib/places.py)' % (f, n.get('id'), n['name'], row.get('name')))
            if 'wiki' in n: wikis += 1
    if names > NAME_OVERRIDE_LIMIT: errs.append('place nodes with a name of their own: %d, over the limit of %d (#887 step 7): change the species row, or point the node at the right species (sp); a different concept (Decomposers, Soil microbes) is a group row of its own. Never create a species row only to hold a spelling or regional name (one species has one row; #1038).' % (names, NAME_OVERRIDE_LIMIT))
    if wikis > WIKI_OVERRIDE_LIMIT: errs.append('place nodes with a wiki page of their own: %d, over the limit of %d (#887 step 7): change the species row, or point the node at the right species (sp). Never create a species row only to hold a spelling or regional name (one species has one row; #1038).' % (wikis, WIKI_OVERRIDE_LIMIT))
    eaten = len(obligate_eaten(root))
    if eaten > OBLIGATE_EATEN_LIMIT: errs.append('%d eaten link(s) have an obligate scavenger as consumer, over the limit of %d (D6): such a link is scavenged (kind s); change the link to scavenged through the place writer (lib/places.py update)' % (eaten, OBLIGATE_EATEN_LIMIT))
    return errs

PAGE_SHARED_LIMIT = 0      # #1061 / docs/NODE-IDENTITY.md I3 and I4: counts today; a pull request may lower them (merge or retire rows) but never raise them. The add process refuses a row whose page another row or a place already holds, so these only go down.
PAGE_PLACE_LIMIT = 0

def page_errors(root, sp):
    """I3: a Wikipedia page is the article of one row. I4: no row's page is a place's own article (a place is never a row)."""
    import re, collections
    n = lambda t: re.sub(r'[\s_]+', ' ', str(t or '')).strip().lower()
    pg = collections.defaultdict(set)
    for r in sp.values():
        if r.get('wiki') and r.get('sid'): pg[n(r['wiki'])].add(r['sid'])
    shared = sorted(p for p, v in pg.items() if len(v) > 1)
    places = set(); full = os.path.join(root, 'data/places')
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json') or f in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        if isinstance(e, dict): places.add(n(e['name'])) if e.get('name') else None   # the place's own name only: its picture field (imgwiki) may name a species or a lake's page the place borrows a picture from (owner, 30 Nov)
    held = sorted(p for p in pg if p in places); errs = []
    if len(shared) > PAGE_SHARED_LIMIT: errs.append('Wikipedia pages held by more than one species row: %d, over the limit of %d (I3): one page, one row; add through the add process, which refuses a page that is taken. Newest: %s' % (len(shared), PAGE_SHARED_LIMIT, ', '.join(shared[:5])))
    if len(held) > PAGE_PLACE_LIMIT: errs.append('species rows whose page is a place article: %d, over the limit of %d (I4): a place is never a node or a row. Pages: %s' % (len(held), PAGE_PLACE_LIMIT, ', '.join(held[:5])))
    return errs

UNUSED_GRACE_DAYS = 14     # a row `data-addspecies` just added (its `at` date) may wait this long for a place (owner, 30 Nov); older rows, and rows with no `at`, may not.
UNUSED_ROW_LIMIT = 0       # R10 (owner 24 Nov; changed 12 Dec, #1443): a row no place uses moves to pilot (`stage: pilot`), it is not deleted; only bad data is deleted. 0 today (30 Nov); a pull request may lower it, never raise it.

def unused_rows(root, sp, today=None):
    """(overdue, waiting): rows no place uses. A row added in the last UNUSED_GRACE_DAYS days is waiting for a place; any other is overdue (R10). ([], []) in a tree with no places."""
    import datetime
    today = today or datetime.date.today()

    used = set(); full = os.path.join(root, 'data/places')
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json') or f in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        if isinstance(e, dict): used.update(n.get('sp') for n in e.get('nodes', []) if isinstance(n, dict))
    if not used: return [], []   # no places in this tree (a fixture): nothing to judge by
    over, wait = [], []
    for s, r in sorted(sp.items()):
        if not r.get('sid') or s in used or r.get('stage') == 'pilot': continue   # a pilot row may be used by no place (owner 12 Dec, #1443)
        try: age = (today - datetime.date.fromisoformat(str(r.get('at'))[:10])).days
        except ValueError: age = None
        (wait if age is not None and 0 <= age <= UNUSED_GRACE_DAYS else over).append(s)
    return over, wait

def pilot_row_errors(root, sp):
    """A main place may not use a pilot species row (owner 12 Dec, #1443): a row without its picture is allowed in pilot only."""
    pil = {k for k, r in sp.items() if r.get('stage') == 'pilot'}
    if not pil: return []
    out = []; full = os.path.join(root, 'data/places')
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json') or f in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        if isinstance(e, dict) and e.get('stage') != 'pilot':
            used = sorted({n.get('sp') for n in e.get('nodes', []) if isinstance(n, dict) and n.get('sp') in pil})
            if used: out.append('place %s is on main but uses pilot species rows: %s' % (f[:-5], ', '.join(used[:5])))
    return out

IDENTITY_LIMIT = 2   # species rows whose Latin name differs from the GBIF accepted name of their match, where a person decided to keep the row's name (a synonym the page uses: Canis anthus, Berberis harrisoniana). The limit only goes down (owner 17 Dec, #1738).
RANK_WORDS = {'SPECIES': 2, 'SUBSPECIES': 3, 'VARIETY': 3, 'FORM': 3, 'GENUS': 1}

def gbif_name(rec):
    """The accepted name of a taxonomy record without its author, or None when GBIF matched only a higher rank or the rank has no fixed word count: 'Sturnira tildae de la Torre, 1959' with rank SPECIES is 'sturnira tildae'. A hybrid sign is dropped."""
    n = RANK_WORDS.get((rec or {}).get('rank'))
    if not n or not rec.get('gname') or rec.get('match') not in ('exact', 'fuzzy'): return None
    if rec['gname'].split()[1:2] == ['spec']: return None   # GBIF's placeholder epithet for an unnamed species of a genus (Artemisia spec)
    return ' '.join([w for w in rec['gname'].replace('\u00d7', ' ').split()][:n]).lower()

def identity_errors(root, sp):
    """A species row's Latin name is the accepted name of its GBIF match (owner 17 Dec, #1738: identity is one fact, not a name and a page that can drift apart; 141 of 153 differing rows were old rows that GBIF or Wikipedia renamed later). Rows that differ beyond IDENTITY_LIMIT fail the data pull request."""
    import species
    tax = species.taxonomy_of(sp); out = []
    if not tax: return []
    for sid, r in sorted(sp.items()):
        if r.get('sk') != 'taxon': continue
        want = gbif_name(tax.get(sid))
        if want and want != ' '.join((r.get('latin') or '').replace('\u00d7', ' ').split()).lower():
            out.append('row %s (%s): its Latin name is %r but GBIF accepts %r' % (sid, (r.get('name') or '?')[:30], r.get('latin'), tax[sid]['gname'].split(' (')[0][:60]))
    return out[IDENTITY_LIMIT:] if len(out) > IDENTITY_LIMIT else []

def main_row_errors(root, sp):
    """Every species, group and resource row that is not pilot meets the main criteria (owner 13 Dec, #1600): picture, taxonomy (species rows), summary, trophic level (species rows), the one definition `Rows.main_problems`.
    The dashboard shows the same count; a pilot row may miss any of them."""
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(here), 'lib'))
    import rows as R
    w = R.Rows(root); out = []
    for sid in sorted(k for k, r in sp.items() if r.get('stage') != 'pilot'):
        why = w.main_problems(sid, cached=True)
        if why: out.append('row %s (%s) is on main but misses: %s (a row that cannot meet them moves to pilot, owner 12 Dec, #1443)' % (sid, (sp[sid].get('name') or sp[sid].get('latin') or '?')[:40], ', '.join(why)))
    return out

def unused_row_errors(root, sp, today=None):
    """R10: every row is used by at least one place node, except a new row inside its waiting period."""
    un = unused_rows(root, sp, today)[0]
    if len(un) > UNUSED_ROW_LIMIT: return ['rows no place uses: %d, over the limit of %d (R10): a row no place uses is not deleted: it moves to pilot (data-updatespecies, set stage pilot; owner 12 Dec, #1443); only a row with bad data is deleted (data-deletespecies). First: %s' % (len(un), UNUSED_ROW_LIMIT, ', '.join(un[:5]))]
    return []

def base_node_gaps(root):
    """[(place id, [missing base node])] for main places that have nodes (N7, #1544): sunlight, rainfall, a soil node (the generic soil-and-nutrients or a more specific soil) and the decomposer community. They are structure, not a claim about the place, so every main place has them; a pilot place may still be unfinished."""
    out = []; full = os.path.join(root, 'data/places')
    for f in sorted(os.listdir(full)) if os.path.isdir(full) else []:
        if not f.endswith('.json'): continue
        try: e = json.load(open(os.path.join(full, f)))
        except (OSError, ValueError): continue
        if not isinstance(e, dict) or e.get('stage') == 'pilot' or not e.get('nodes'): continue
        sps = [str(n.get('sp') or '') for n in e['nodes']]
        miss = [b for b, ok in (('sunlight', 'sunlight' in sps), ('rainfall', 'rainfall' in sps), ('soil', any('soil' in x for x in sps)), ('decomposers', 'decomposer-community' in sps)) if not ok]
        if miss: out.append((f[:-5], miss))
    return out

def check(root):
    errs = []; warns = []
    sys.path.insert(0, HERE); import species
    sp = species.table(root)
    rows_dir = os.path.join(root, 'data', 'species', 'rows'); nodes_dir = os.path.join(root, 'data', 'nodes', 'rows')
    node_sids = set()
    if os.path.isdir(rows_dir):   # one file per species (#276) and per non-species node (#976): each is checked on its own, and sits where its sid says
        keys = {}
        for base, label in ((rows_dir, 'species'), (nodes_dir, 'node')):
            if not os.path.isdir(base): continue
            for d in sorted(os.listdir(base)):
                for f in sorted(os.listdir(os.path.join(base, d))):
                    if not f.endswith('.json'): continue
                    r = json.load(open(os.path.join(base, d, f)))
                    shape(r, 'species-row', '%s file %s/%s' % (label, d, f), errs)
                    if isinstance(r, dict) and isinstance(r.get('sid'), str) and (d, f) != (r['sid'][:2], r['sid'] + '.json'):
                        errs.append('%s file %s/%s: a row with sid %r belongs in %s/%s.json' % (label, d, f, r['sid'], r['sid'][:2], r['sid']))
                    if isinstance(r, dict) and label == 'node':
                        node_sids.add(r.get('sid'))
                        if r.get('sk') != 'resource': errs.append('node file %s/%s: data/nodes/rows holds only rows of kind resource (sk is %r)' % (d, f, r.get('sk')))
                    elif isinstance(r, dict) and r.get('sk') == 'resource' and os.path.isdir(nodes_dir): errs.append('species file %s/%s: a row of kind resource is not a species, it belongs in data/nodes/rows (#976; checked once that folder exists, so the one-time move job can land after this code)' % (d, f))
                    if isinstance(r, dict) and r.get('name'):
                        k = (r.get('latin') or r['name']).lower()
                        if k in keys: errs.append('%s files %s and %s have the same table key %r (the loader keeps only one)' % (label, keys[k], '%s/%s' % (d, f), k))
                        keys.setdefault(k, '%s/%s' % (d, f))
    else:
        for k, v in sp.items(): shape(v, 'species-row', 'species %r' % k, errs)
    errs += override_errors(root, sp)
    errs += page_errors(root, sp)
    errs += unused_row_errors(root, sp)
    errs += pilot_row_errors(root, sp)
    errs += main_row_errors(root, sp)
    errs += identity_errors(root, sp)
    errs += place_errors(root)
    gaps = base_node_gaps(root)
    if len(gaps) > BASE_NODE_LIMIT: errs.append('%d main places lack a base node, over the limit of %d (N7, #1544): regenerate adds them (`id:base`). First: %s' % (len(gaps), BASE_NODE_LIMIT, '; '.join('%s (%s)' % (i, ', '.join(m)) for i, m in gaps[:5])))
    sids = [v.get('sid') for v in sp.values()]
    if sp and (None in sids or len(set(sids)) != len(sids)): errs.append('species: every row needs its own sid (stable id)')
    ids = place_ids(root)
    pd_ = os.path.join(root, 'data', 'places')   # #973 phase 4: every node of a food web that names a species row (`sp`) finds it, and the row has its id, so the app can ask for its picture by id
    if sp and os.path.isdir(pd_):
        have = {v['sid'] for v in sp.values() if v.get('sid')}
        for f in sorted(os.listdir(pd_)):
            if not f.endswith('.json') or f in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
            for n in json.load(open(os.path.join(pd_, f))).get('nodes', []):
                if isinstance(n, dict) and 'sp' in n and n['sp'] not in have: errs.append('place %s: node %r names species id %r, which is not the sid of any species row' % (f[:-5], n.get('id'), n['sp']))
    import journeydata
    errs += journeydata.order_problems(root)
    has_links = os.path.exists(os.path.join(root, 'data', 'journeys', 'links.json'))
    if has_links or journeydata.journeys_are_new(root):
        order = journeydata.order(root)[0]
        if len(order) != len(set(order)): errs.append('journeys: place order has duplicates')
        for i in order:
            if i not in ids: errs.append('journeys: ordered place %r has no file' % i)
        seen = set(); locs = local_ids(root)
        for where, c in journeydata.raw_journeys(root):
            shape(c, 'journey', where, errs)
            if not isinstance(c, dict): continue
            cid = c.get('id')
            if not cid or cid in seen: errs.append('journeys: missing or repeated id %r' % cid)
            seen.add(cid)
            for en in journeys_lib.network(c)[0]:
                if isinstance(en, dict) and en.get('eco') not in ids: errs.append('journey %r: place %r has no file' % (cid, en.get('eco')))
                elif isinstance(en, dict) and en.get('eco') in locs: errs.append('journey %r: place %r is local; its entry may not be loaded when the journey is drawn (the app reads ECO_BY[eco].conts)' % (cid, en.get('eco')))
        if journeydata.journeys_are_new(root): shape(json.load(open(os.path.join(root, 'data', 'journeys', 'config.json'))), 'journey-config', 'journeys/config.json', errs)
    dup_rings = []
    od = os.path.join(root, 'data', 'outlines')
    if os.path.isdir(od):
        for f in sorted(os.listdir(od)):
            if not f.endswith('.json'): continue
            if f[:-5] not in ids: errs.append('outline %s has no place' % f)   # an error since #255 (a leftover usually means a rename went wrong)
            o = json.load(open(os.path.join(od, f)))
            shape(o, 'outline', 'outline %s' % f, errs)
            if isinstance(o, dict) and isinstance(o.get('r'), list) and all(isinstance(x, list) for x in o['r']) and len({tuple(x) for x in o['r']}) < len(o['r']): dup_rings.append(f[:-5])
            for n, ring in enumerate(o.get('r', []) if isinstance(o, dict) and isinstance(o.get('r'), list) else []):
                if not isinstance(ring, list) or any(not isinstance(v, (int, float)) for v in ring): continue   # the shape check reports it
                if len(ring) % 2: errs.append('outline %s: ring %d has an odd number of values (it is [lon, lat, ...])' % (f, n))
                elif any(not -180 <= ring[i] <= 180 or not -90 <= ring[i + 1] <= 90 for i in range(0, len(ring), 2)):
                    errs.append('outline %s: ring %d has a point outside lon -180..180 / lat -90..90' % (f, n))
    if len(dup_rings) > OUTLINE_DUPLICATE_RING_LIMIT: errs.append('%d outlines store a ring twice, over the limit of %d (#1845): the outline writers drop a repeated ring; clean old ones with data-outlines dedupe, first %s' % (len(dup_rings), OUTLINE_DUPLICATE_RING_LIMIT, ', '.join(dup_rings[:5])))
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'lib'))   # species pictures (#934): keyed by species id, checked by their one writer (lib/species_photos.py); a missing list is an empty one
    for f in ('species_pictures.json', 'species_medium.json', 'species_large.json'):   # the species pictures are one record per species since #2017: a combined list must not come back
        if os.path.exists(os.path.join(root, 'photos', f)): errs.append('photos/%s: the species pictures are one record per species (photos/species-records); this combined list must not exist' % f)
    import species_photos; spw = species_photos.SpeciesPhotos(root); errs += spw.check(); errs += species_sid_errors(spw, {r.get('sid') for r in sp.values()} - node_sids)
    dirty_sp = spw.dirty_authors()   # an error since the cleanauthors job cleaned the stored rows (15 Nov, #964), as for places
    if dirty_sp: (errs if DIRTY_AUTHOR_IS_ERROR else warns).append('photos/species-records: %d stored author(s) need cleaning (lib/author_clean.py), first %s' % (len(dirty_sp), ', '.join(dirty_sp[:5])))
    for f in ('journey_pictures.json', 'journey_large.json', 'node_pictures.json'):   # one record per journey and per node since #2020: a combined list must not come back
        if os.path.exists(os.path.join(root, 'photos', f)): errs.append('photos/%s: journey and node pictures are one record per item (photos/journey-records, photos/node-records); this combined list must not exist' % f)
    import journey_pics   # journey cover pictures (#945): by journey id, checked by their one writer once photos/journey-records exists (nothing to check before)
    errs += journey_pics.check(root)
    if journey_pics.new_shape(root):
        import journey_photos; dirty_jp = journey_photos.JourneyPhotos(root).dirty_authors()
        if dirty_jp: (errs if DIRTY_AUTHOR_IS_ERROR else warns).append('photos/journey_pictures.json: %d stored author(s) need cleaning (lib/author_clean.py), first %s' % (len(dirty_jp), ', '.join(dirty_jp[:5])))
    import node_photos   # pictures of non-species nodes (#976): by node id, checked by their one writer (lib/node_photos.py); nothing to check before photos/node_pictures.json exists
    npw = node_photos.NodePhotos(root); errs += npw.check()
    try: concept_ids = node_photos.concepts(root)
    except SystemExit: concept_ids = None   # a node names a species row that is not there: that is reported above, and the orphan list waits for it
    orphan = npw.orphans(concept_ids) if concept_ids is not None else []
    if len(orphan) > NODE_ORPHAN_LIMIT: errs.append('photos/node_*.json: %d entr(ies) name a concept no place shows, over the limit of %d (N6): remove them with their writer (lib/node_photos.py remove)' % (len(orphan), NODE_ORPHAN_LIMIT))   # a picture, miss or ledger entry for a concept no place shows any more: a warning that lists them (nothing is deleted; #1183)
    if orphan: warns.append('photos/node_*.json: %d entr(ies) name a concept no place shows (%d pictures, %d missing, %d tried), first %s' % (len(orphan), sum(1 for n, _ in orphan if n == 'node_pictures.json'), sum(1 for n, _ in orphan if n == 'node_missing.json'), sum(1 for n, _ in orphan if n == 'node_tried.json'), ', '.join('%s:%s' % x for x in orphan[:5])))
    import outline_check; far = outline_check.outside(root, 5.0)   # a point far outside its own outline means a wrong point or the wrong outline (#977, docs/DATA-AUDIT.md)
    if far: (errs if OUTSIDE_IS_ERROR else warns).append('%d place point(s) lie more than 5 km outside their own outline, first %s' % (len(far), ', '.join('%s (%s km)' % (pid, d) for d, pid in far[:5])))
    if os.path.exists(os.path.join(root, 'data', 'outline_records.json')): errs.append('data/outline_records.json: the outline credits are one record per place (data/outline-records); this combined file must not exist')   # #2026
    import outline_records   # credit records of park outlines (#977): files and records agree, once data/outline-records exists (nothing to check before)
    orx = outline_records.OutlineRecords(root); errs += orx.check()
    import speciessource; errs += speciessource.check(root)   # a new sentence or conservation entry without its revision or date fails (#1662, #1791)
    import sourcelinks; errs += sourcelinks.check(root)   # every stored id has a rule that turns it into a link (owner 18 Dec, #1662: a source is a link; an id counts only with its rule)
    import place_inputs; pe, pw_ = place_inputs.PlaceInputs(root).check(); errs += pe; warns += pw_   # what each place's food web and story were built from (#887 step 5b): a web that changed without `build/species.py pack`, a story with no record
    st = orx.stale()   # the place moved or was renamed after its outline was built: look again (jobs/dropoutlines.py puts it back on the list); a warning until the outline job re-checks by itself
    if st: warns.append('%d outline(s) were built for a place that has since moved or been renamed, first %s' % (len(st), ', '.join('%s (%s)' % x for x in st[:5])))
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'lib'))   # place pictures (#887): files, lists, larger copies, missing.json and authors agree; the app does not depend on this (a place without a picture shows none), the data keeps itself consistent
    import place_photos; pw = place_photos.PlacePhotos(root); errs += pw.check()
    dirty = pw.dirty_authors()   # authors that carry an email, talk stamp, web address or sentence (owner, 15 Nov); an error since jobs/cleanauthors.py cleaned the stored rows (DIRTY_AUTHOR_IS_ERROR)
    if dirty: (errs if DIRTY_AUTHOR_IS_ERROR else warns).append('photos/place-records: %d stored author(s) need cleaning (lib/author_clean.py), first %s' % (len(dirty), ', '.join(dirty[:5])))
    sv = load(root, 'data', 'species', 'search_vocabulary.json') or {}
    if sv.get('also_called'): errs.append('data/species/search_vocabulary.json: %d former name(s) are committed there; they belong in each species row (alsoCalled, #2016)' % len(sv['also_called']))
    # taxonomy sidecar (#254): shape per file, and rules across files
    ld = os.path.join(root, 'data', 'ledger')   # docs/ADD-SPECIES.md: the refusal ledger, one file per kind, written only by lib/creation_ledger.py
    import creation_ledger   # one file per candidate since #2030, or the old combined file per kind
    for kind in sorted({f[:-5] if f.endswith('.json') else f for f in (os.listdir(ld) if os.path.isdir(ld) else [])}):
        shape(creation_ledger.read_all(root, kind), 'ledger', 'data/ledger/' + kind, errs)
    tx = {sid: r['tax'] for sid, r in sp.items() if r.get('tax')}   # the matches are the rows' own `tax` (#1802), checked here against the same shape as before
    rv = load(root, 'data', 'species', 'taxonomy_review.json')
    man = load(root, 'data', 'species', 'taxonomy_manual.json')
    if tx is not None or rv is not None or man is not None:
        taxa = {r.get('sid') for r in sp.values() if r.get('sk') == 'taxon'}
        for obj, kind, name in ((tx, 'taxonomy', 'rows (tax)'), (rv, 'taxonomy-review', 'taxonomy_review.json')):
            if obj is None: continue
            shape(obj, kind, 'data/species/' + name, errs)
            for sid in sorted(set(obj) - taxa): errs.append('data/species/%s: %r is not a species of kind taxon' % (name, sid))
        if man is not None:
            shape(man, 'taxonomy-manual', 'data/species/taxonomy_manual.json', errs)
            for sid in sorted(set(man) - taxa): errs.append('data/species/taxonomy_manual.json: %r is not a species of kind taxon' % sid)
        for sid in sorted(set(tx or {}) & set(rv or {})): errs.append('taxonomy: %r is both accepted and in the review list' % sid)
    # identity check (#1061): the Wikidata item of every row's page (jobs/identity.py); the data status page reads it
    idn = load(root, 'data', 'audit', 'identity.json')
    if idn is not None:
        if not isinstance(idn, dict) or not isinstance(idn.get('rows'), dict) or not isinstance(idn.get('asOf'), str): errs.append('data/audit/identity.json: expected {asOf, rows}')
        else:
            for sid in sorted(set(idn['rows']) - set(sids), key=str): errs.append('data/audit/identity.json: %r is not the id of a row' % (sid,))
            for sid, v in idn['rows'].items():
                if not (isinstance(v, list) and len(v) == 5): errs.append('data/audit/identity.json: %r is not [item, rank, taxon, kind, why]' % (sid,))
    # web name check (#1061): what jobs/rowtitles.py decided for each row; the data status page reads it
    rt = load(root, 'data', 'audit', 'rowtitles.json')
    if rt is not None:
        if not isinstance(rt, dict) or not isinstance(rt.get('rows'), dict) or not isinstance(rt.get('asOf'), str): errs.append('data/audit/rowtitles.json: expected {asOf, rows}')
        else:
            for sid in sorted(set(rt['rows']) - set(sids), key=str): errs.append('data/audit/rowtitles.json: %r is not the id of a species row' % (sid,))
            for sid, v in sorted(rt['rows'].items()):
                if not (isinstance(v, list) and len(v) == 3 and v[0] in ('same', 'change', 'latin', 'wrongpage', 'specific', 'repoint', 'newrow', 'wrongname', 'unresolved')): errs.append('data/audit/rowtitles.json: %r is not [status, proposed, why]' % (sid,))
    # eating-link table (#256): one file per consumer species, sitting where its sid says; the consumer and every prey must be species of the table
    dd = os.path.join(root, 'data', 'diets')
    if os.path.isdir(dd):
        sids = {r.get('sid') for r in sp.values()}
        for sub_ in sorted(os.listdir(dd)):
            for f in sorted(os.listdir(os.path.join(dd, sub_))):
                if not f.endswith('.json'): continue
                rel = 'data/diets/%s/%s' % (sub_, f); o = json.load(open(os.path.join(dd, sub_, f)))
                shape(o, 'diets', rel, errs)
                if not isinstance(o, dict) or not isinstance(o.get('prey'), dict): continue
                if o.get('sid', '')[:2] != sub_ or o.get('sid', '') + '.json' != f: errs.append('%s: the file belongs at data/diets/%s/%s.json' % (rel, str(o.get('sid', ''))[:2], o.get('sid')))
                if o.get('sid') not in sids: errs.append('%s: consumer %r is not a species' % (rel, o.get('sid')))
                for prey in sorted(set(o['prey']) - sids): errs.append('%s: prey %r is not a species' % (rel, prey))
    # job-written lists (#255, PR 2): one schema each. Old-format records and empty values are warnings, not errors, until the jobs that wrote them are cleaned up
    names = load(root, 'jobs', 'names.json')
    if names is not None: shape(names, 'names', 'jobs/names.json', errs)
    sm = load(root, 'photos', 'species_missing.json')
    if sm is not None:   # by species id (#934): the same record as a place miss (status, checkedAt, expiresAt, attempts)
        shape(sm, 'photo-missing', 'photos/species_missing.json', errs)
    pm = load(root, 'photos', 'places', 'missing.json')
    if pm is not None:
        old = sorted(k for k, v in pm.items() if isinstance(v, str))
        if old: warns.append('photos/places/missing.json: %d old-format record(s) (plain text), first %r; the daily photo run stamps them' % (len(old), old[0]))
        shape({k: v for k, v in pm.items() if not isinstance(v, str)}, 'photo-missing', 'photos/places/missing.json', errs)
        for k, v in pm.items():
            if isinstance(v, dict) and isinstance(v.get('checkedAt'), str) and isinstance(v.get('expiresAt'), str) and v['expiresAt'] <= v['checkedAt']:
                errs.append('photos/places/missing.json [%s]: expiresAt is not after checkedAt' % k)
    geo = load(root, 'data', 'geo', 'geo.json')
    if geo is not None:
        shape(geo, 'geo', 'data/geo/geo.json', errs)
        for kind in ('countries', 'states'):
            ids = [f.get('id') for f in geo.get(kind, []) if isinstance(f, dict)]
            for i in sorted({i for i in ids if ids.count(i) > 1}, key=str): errs.append('data/geo/geo.json %s: id %r is repeated' % (kind, i))
        ids = [f.get('id') for f in geo.get('continents', []) if isinstance(f, dict)]
        for i in sorted({i for i in ids if ids.count(i) > 1}, key=str): errs.append('data/geo/geo.json continents: id %r is repeated' % i)
        by_id = {f.get('id'): f.get('name') for f in geo.get('continents', []) if isinstance(f, dict)}
        for c in geo.get('countries', []):   # #1016: a country's continent id must be one of the continents and say the same continent as its name
            if isinstance(c, dict) and by_id.get(c.get('ci')) != c.get('cont'): errs.append('data/geo/geo.json country %s: ci %r is not the continent %r' % (c.get('id'), c.get('ci'), c.get('cont')))
    land = load(root, 'data', 'geo', 'land.json')
    if land is not None: shape(land, 'land', 'data/geo/land.json', errs)
    dup = shared_imgwiki(root)
    if dup:
        msg = 'data/places: %d imgwiki title(s) shared by %d places (each place needs its own, #908): %s' % (len(dup), sum(len(v) for v in dup.values()), '; '.join('%s (%s)' % (t, ', '.join(ids)) for t, ids in sorted(dup.items())))
        (errs if SHARED_IMGWIKI_IS_ERROR else warns).append(msg)
    return errs, warns

if __name__ == '__main__':
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(HERE)
    errs, warns = check(root)
    for w in warns[:50]: print('warn ', w)
    for e in errs[:200]: print('ERROR', e)
    print('data format: %d problem(s), %d warning(s)' % (len(errs), len(warns))); sys.exit(1 if errs else 0)
