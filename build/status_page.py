#!/usr/bin/env python3
"""status_page.py: the data status page (#1061, #887). The deploy runs the read-only audit (build/data_audit.py) on the data in the checkout and publishes
status/index.html (from src/status/index.html) and status/audit.json beside the app, so the page always shows main as deployed. Not part of the app: it is not in the
first view, not linked from the app and not in the service worker's precache. Changes no data."""
import collections, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'jobs'))
import data_audit
FLAGS = list(data_audit.FLAGS)

def web(root, rows):
    """The web name check (data/audit/rowtitles.json, written by the data-rowtitles job), or None before its first run: counts by status and the rows whose name is not already right."""
    path = os.path.join(root, 'data', 'audit', 'rowtitles.json')
    if not os.path.exists(path): return None
    d = json.load(open(path, encoding='utf-8')); by = {r['id']: r for r in rows}; res = d.get('rows') or {}
    names = {'same': 'name already right', 'change': 'would be renamed', 'latin': 'genus row: Latin genus name', 'repoint': 'own article, same species (repoint the page)', 'newrow': 'own article, other species (new row)', 'wrongname': 'name is another species (rename the row)', 'specific': 'own article, check by hand', 'wrongpage': 'wrong page (repoint)', 'unresolved': 'cannot be settled'}
    acc = accepted(root)['names']; count = collections.Counter(v[0] for k, v in res.items() if k not in acc)   # a row the owner accepted is not listed (data/audit/accepted.json)
    return {'asOf': d.get('asOf'), 'status': [{'status': names[k], 'rows': count[k]} for k in names if count[k]],
            'rows': [{'id': k, 'name': (by.get(k) or {}).get('name', ''), 'page': (by.get(k) or {}).get('page', ''), 'status': names.get(v[0], v[0]), 'proposed': v[1], 'why': v[2]} for k, v in sorted(res.items()) if v[0] != 'same' and k not in acc]}

def accepted(root):
    """data/audit/accepted.json: {names: {row id: reason}, identity: [view names]}, the owner's decisions that stop a row or a group view being listed on the status page."""
    try: d = json.load(open(os.path.join(root, 'data', 'audit', 'accepted.json'), encoding='utf-8'))
    except (OSError, ValueError): d = {}
    return {'names': d.get('names') or {}, 'identity': d.get('identity') or [], 'groups': d.get('groups') or {}}

def accepted_list(root, rows):
    """Everything the owner accepted by design (data/audit/accepted.json), each with its reason: rows, group views and groups."""
    a = accepted(root); by = {r['id']: r for r in rows}
    out = [{'type': 'row', 'id': k, 'name': (by.get(k) or {}).get('name', ''), 'reason': v} for k, v in sorted(a['names'].items())]
    out += [{'type': 'group', 'id': k, 'name': (by.get(k) or {}).get('name', ''), 'reason': v} for k, v in sorted(a['groups'].items())]
    out += [{'type': 'identity view', 'id': v, 'name': '', 'reason': 'accepted by design: not listed on the identity check'} for v in a['identity']]
    return out

VIEWS = ['shared item (one item, several rows)', 'group: role-based, stays', 'group: convert candidate (members all in the page taxon)', 'group: keep (members go beyond the page taxon)', 'group: needs a person (page is a higher rank)', 'group: no page or item', 'row without an item']

def group_view(r, v, ranks):
    """Which view a group row falls in, from its item (v = [qid, rank id, taxon name, kind, why]) and its `latin` member list (a text check, not a decision)."""
    if not v[0]: return VIEWS[5]
    if not v[1]: return VIEWS[1]
    rk = ranks.get(v[1], v[1])
    if rk not in ('genus', 'species'): return VIEWS[4]
    parts = [x.strip() for x in re.split(r',|;| and | & ', re.sub(r'\b(and relatives|spp?\.?|etc\.?|relatives)\b', '', r.get('latin') or '')) if x.strip()]
    gen = {x.split()[0] for x in parts if re.match(r'[A-Z][a-z]+', x)}; g0 = (v[2] or '').split(' ')[0]
    if not gen or 'other' in (r.get('latin') or '').lower(): return VIEWS[4] if not gen else VIEWS[3]
    return VIEWS[2] if gen == {g0} and (rk == 'genus' or all(x == v[2] for x in parts)) else VIEWS[3]

def identity(root, rows):
    """The identity check (data/audit/identity.json, written by the data-identity job), or None before its first run: the Wikidata item of every row's page. Lists the items several rows share, the groups by what a text check says, and the rows with no item."""
    path = os.path.join(root, 'data', 'audit', 'identity.json')
    if not os.path.exists(path): return None
    d = json.load(open(path, encoding='utf-8')); R = d.get('rows') or {}; ranks = d.get('ranks') or {}; by = {r['id']: r for r in rows}
    import species
    full = {r['sid']: r for r in _table(root).values() if r.get('sid')}
    cl = collections.defaultdict(list)
    for k, v in R.items():
        if v[0]: cl[v[0]].append(k)
    out = []
    for q, m in sorted(cl.items()):
        if len(m) > 1: out.append({'view': VIEWS[0], 'item': q, 'kinds': ' '.join(sorted({R[k][3] for k in m})), 'ids': ' '.join(sorted(m)), 'names': ', '.join((full.get(k) or {}).get('name', '') for k in sorted(m)), 'detail': (R[m[0]][2] or '')})
    for k, v in sorted(R.items()):
        r = full.get(k) or {}
        if v[3] == 'group': out.append({'view': group_view(r, v, ranks), 'item': v[0], 'kinds': 'group', 'ids': k, 'names': r.get('name', ''), 'detail': '%s | %s | %s' % (ranks.get(v[1], ''), v[2], r.get('latin', ''))})
        elif not v[0]: out.append({'view': VIEWS[6], 'item': '', 'kinds': v[3], 'ids': k, 'names': r.get('name', ''), 'detail': v[4]})
    n = collections.Counter(x['view'] for x in out)
    skip = set(accepted(root)['identity']); grp = accepted(root)['groups']; out = [o for o in out if o['view'] not in skip and o['ids'] not in grp]; n = collections.Counter(o['view'] for o in out)
    return {'asOf': d.get('asOf'), 'rowsChecked': len(R), 'views': [{'view': k, 'rows': n[k]} for k in VIEWS if n[k]], 'rows': out}

def source_counts(root, stage='main'):
    """Main places and what each records about where its facts came from (#1662, #1608): (places, places whose every source entry has a read day, places with a story or, for a park, a summary). Read from the place files."""
    import re, species, placesummary
    d = os.path.join(root, 'data', 'places'); n = dated = summ = 0
    for f in sorted(os.listdir(d)):
        if not f.endswith('.json') or f in data_audit.SKIP: continue
        try: e = _load(root, os.path.join(d, f))
        except Exception: continue
        if not isinstance(e, dict) or 'nodes' not in e or (e.get('stage') == 'pilot') != (stage == 'pilot'): continue
        n += 1
        if e.get('sources') and all(re.match(r'^\d{4}-\d\d-\d\d$', str(x.get('at') or '')) for x in e['sources']): dated += 1
        if e.get('story') or (e.get('park') and e.get('summary') and not placesummary.problems(e)): summ += 1   # every place needs a story; a park may show a summary meanwhile (owner, 23 Dec)
    return n, dated, summ

def credited(root, tab, stage='main'):
    """How many main pictures carry a credit (owner, 22 Dec): a named author, a licence and the page it came from, counted from the picture records under photos/. {'places', 'taxon', 'group', 'resource', 'journeys'}"""
    out = dict(places=0, taxon=0, group=0, resource=0, journeys=0, outlines=0)
    def ok(f):
        try: d = json.load(open(f, encoding='utf-8'))
        except (OSError, ValueError): return False
        x = d.get('pic') if isinstance(d, dict) else None
        return isinstance(x, dict) and all(str(x.get(k) or '').strip() for k in ('a', 'l', 'p'))
    for kind, key in (('place', 'places'), ('journey', 'journeys'), ('node', 'resource')):
        for f in glob.glob(os.path.join(root, 'photos', kind + '-records', '**', '*.json'), recursive=True):
            if key == 'places':
                try: pl = json.load(open(os.path.join(root, 'data', 'places', os.path.basename(f)), encoding='utf-8'))
                except (OSError, ValueError): continue
                if (pl.get('stage') == 'pilot') != (stage == 'pilot'): continue
            if key == 'journeys':
                try: jr = json.load(open(os.path.join(root, 'data', 'journeys', os.path.basename(f)), encoding='utf-8'))
                except (OSError, ValueError): continue
                if (jr.get('stage') == 'pilot') != (stage == 'pilot'): continue
            if ok(f): out[key] += 1
    for f in glob.glob(os.path.join(root, 'data', 'outline-records', '**', '*.json'), recursive=True):   # an outline's credit: its source, licence and licence link (a dataset such as PAD-US has no page of its own)
        try: d = json.load(open(f, encoding='utf-8')); pl = json.load(open(os.path.join(root, 'data', 'places', os.path.basename(f)), encoding='utf-8'))
        except (OSError, ValueError): continue
        if (pl.get('stage') == 'pilot') == (stage == 'pilot') and all(str(d.get(k) or '').strip() for k in ('source', 'licence', 'licence link')): out['outlines'] += 1
    for f in glob.glob(os.path.join(root, 'photos', 'species-records', '**', '*.json'), recursive=True):
        r = tab.get(os.path.basename(f)[:-5]) or {}
        if (r.get('stage') == 'pilot') == (stage == 'pilot') and r.get('sk') in ('taxon', 'group') and ok(f): out[r['sk']] += 1
    return out

def fixfirst(root, S, rows, nodes=None):
    """Two lists, kept apart (owner, 24 Nov, #1061): `problems` is data that is wrong or unneeded (fix first: correct or delete) and `missing` is data not there yet (add after). Counts are read from the checkout (place files, data/audit/strictrows.json, the audit rows, build/data_status.py), so they are as fresh as the deploy. Each line names its item."""
    import species, data_status, place_inputs as _pin
    # A pilot row that no place uses is not bad data (owner, 12 Dec): it is left out of every count below and of the flag totals.
    _pil = {k for k, r in _table(root).items() if r.get('stage') == 'pilot'}; hide = {r['id'] for r in rows if r['id'] in _pil and not r['nodes']}
    rows = [r for r in rows if r['id'] not in hide]
    d = os.path.join(root, 'data', 'places'); no_env = 0; places = 0; stage_of = {}; no_env_s = {'main': 0, 'pilot': 0}; story_of = {}
    for f in sorted(os.listdir(d)):
        if not f.endswith('.json') or f in data_audit.SKIP: continue
        try: e = _load(root, os.path.join(d, f))
        except Exception: continue
        if not isinstance(e, dict) or 'nodes' not in e: continue
        places += 1; stage_of[f[:-5]] = e.get('stage'); cats = {n.get('cat') for n in e['nodes']}
        story_of[f[:-5]] = bool(e.get('story'))
        if 'abiotic' not in cats or 'decomp' not in cats: no_env += 1; no_env_s['pilot' if e.get('stage') == 'pilot' else 'main'] += 1
    sp = os.path.join(root, 'data', 'audit', 'strictrows.json'); sr = json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {}
    ids = {r['id'] for r in rows}
    journey = sorted(k for k, v in (sr.get('kept') or {}).items() if 'journey ends' in v and k in ids)   # a row merged or removed since is no longer a problem
    def ex(flag): return ', '.join('%s (%s)' % (r['name'], r['id']) for r in [r for r in rows if r[flag]][:2])
    fl = {k: sum(r[k] for r in rows) for k in S['row_flags']}; ds = {r['dataset']: r for r in data_status.rows(root)}
    import identitycheck   # offline: reads data/audit/identity.json, so the count is as old as that file (refresh it with the data-identity job)
    try: wrongrank = identitycheck.mismatches({r['sid']: r for r in _table(root).values() if r.get('sid')}, json.load(open(os.path.join(root, 'data', 'audit', 'identity.json'), encoding='utf-8')))
    except (OSError, ValueError): wrongrank = {}
    accepted_rows = accepted(root)['names']   # a row the owner accepted by design is not listed here either (a species whose genus is monotypic: Wikipedia has no page for the species)
    wrongrank = {k: v for k, v in wrongrank.items() if k not in hide and k not in accepted_rows}
    import node_photos
    try: orphans = node_photos.NodePhotos(root).orphans(node_photos.concepts(root))   # same source as the validator's warning, so the two agree
    except SystemExit: orphans = []   # a node names a species row that is not there: the validator reports that first
    doubts = sum(r['doubts'] for r in ds.values()); oc = S.get('nodes_by_outcome') or {}
    sp_rows = sum(1 for r in rows if r['kind'] in ('taxon', 'group'))
    # who: job = a data job fixes it, me = Claude fixes it in a pull request, you = needs the owner's decision
    wn = web(root, rows); wrongname = [r for r in ((wn or {}).get('rows') or []) if r['id'] not in hide and r['status'] in ('name is another species (rename the row)', 'own article, other species (new row)')]   # a name that is another species' article: wrong data, not a missing row (#1061)
    def stage_problems(st):
        """The bad-data lines for one stage: main counts only main rows and main places, pilot only pilot ones (owner, 12 Dec); a pilot row no place uses is not counted."""
        rows_s = [r for r in rows if (r['id'] in _pil) == (st == 'pilot')]; ids_s = {r['id'] for r in rows_s}
        fl = {k: sum(r[k] for r in rows_s) for k in S['row_flags']}
        def ex(flag): return ', '.join('%s (%s)' % (r['name'], r['id']) for r in [r for r in rows_s if r[flag]][:2])
        wrongname_s = [r for r in wrongname if r['id'] in ids_s]; wrongrank_s = {k: v for k, v in wrongrank.items() if k in ids_s}; journey_s = [j for j in journey if j in ids_s]
        oc = collections.Counter(n['outcome'] for n in (nodes or []) if n.get('outcome') and ((stage_of.get(n['place']) == 'pilot') == (st == 'pilot')))
        ev_old = ev_new = 0; ev_ex = []
        try:
            import place_inputs
            tab = place_inputs._tab(root); pi = place_inputs.PlaceInputs(root)
            for pid, e in place_inputs.places(root):
                if (e.get('stage') == 'pilot') != (st == 'pilot'): continue   # main counts only main places, pilot only pilot (owner, 12 Dec)
                r = pi.recs.get(pid) or {}
                if not isinstance(r.get('species'), list): continue
                area = r.get('area') or {}; cur = place_inputs.species_of(e, tab)
                ev_old += len([x for x in cur if x in r['species'] and x not in area])
                bad = [x for x in cur if x not in r['species'] and x not in area]; ev_new += len(bad); ev_ex += ['%s:%s' % (pid, x) for x in bad[:2]]
        except Exception: pass
        ev_ex = ev_ex[:2]
        problems = [
            {'what': 'Rows named for another species', 'count': len(wrongname_s), 'example': ', '.join('%s (%s)' % (r['name'], r['id']) for r in wrongname_s[:2]) or 'none', 'fix': "rename to the row's own page, move the places that mean the other species to a row of its own (add it if it has a licensed picture)", 'item': '#1061', 'who': 'me'},
            {'what': 'Two rows with the same name', 'count': fl['shared_name'], 'example': ex('shared_name'), 'fix': 'rename one to its own page title', 'item': '#1142', 'who': 'me'},
            {'what': 'Row name does not match its own Wikipedia page', 'count': fl['name_breaks_rule'], 'example': ex('name_breaks_rule'), 'fix': 'rename to the page title, or delete the row', 'item': '#1061', 'who': 'me'},
            {'what': 'Row name not yet checked on the web', 'count': fl['name_unchecked'], 'example': ex('name_unchecked'), 'fix': 'apply the name the web check found, or run the web check', 'item': '#1061', 'who': 'me'},
            {'what': 'Rows no place uses', 'count': fl['no_node'], 'example': ex('no_node'), 'fix': 'move to pilot (a main place that takes one brings it back)', 'item': '#1061', 'who': 'job'},
            {'what': 'Two rows on one Wikipedia page', 'count': fl['shared_page'], 'example': ex('shared_page'), 'fix': 'merge into one row or repoint', 'item': '#1142', 'who': 'me'},
            {'what': 'Wrong rows kept because a journey ends at their node', 'count': len(journey_s), 'example': ', '.join(journey_s) or 'none', 'fix': 'change the journey or drop the row', 'item': '#1142', 'who': 'you'},
            {'what': 'Place nodes that duplicate an existing row', 'count': oc.get('repoint', 0) + oc.get('place', 0), 'example': 'a node with its own name or page that another row already has, or a page that is a park', 'fix': 'point the node at the right row (checked group by group) or drop its own name', 'item': '#1061', 'who': 'me'},
            {'what': 'Place nodes whose page may be the wrong kind of thing', 'count': oc.get('cross-kind', 0) + oc.get('new-row', 0), 'example': 'e.g. a sponge page on a bacteria row; some are only another valid name', 'fix': 'check each: make a row, point at an existing row, or drop the page', 'item': '#1061', 'who': 'me'},
            {'what': 'Node picture entries no place shows', 'count': len(orphans), 'example': ', '.join('%s:%s' % x for x in orphans[:2]) or 'none', 'fix': 'delete through the node writer (lib/node_photos.py, a data pull request)', 'item': '#1183', 'who': 'job'},
            {'what': 'Rows on a Wikipedia page of the wrong rank', 'count': len(wrongrank_s), 'example': ', '.join('%s (%s)' % (v[1], v[0]) for v in list(wrongrank_s.values())[:2]) or 'none', 'fix': 'owner reviews the list (jobs/identitycheck.py), then strictrows removes what is approved', 'item': '#1142', 'who': 'you'},
            {'what': 'Species with no record that they occur in the place', 'count': ev_old, 'example': 'a species a place had before the evidence rule (#1453). The same count as "with no evidence yet" under Places; main plus pilot is the validator limit (%d)' % _pin.NO_EVIDENCE_LIMIT, 'fix': 'whenever regenerate runs on a place it records a GBIF record for each (#1456); species GBIF has no record of are listed in the run', 'item': '#1456', 'who': 'job'},
            {'what': 'Species added with no evidence', 'count': ev_new, 'example': ', '.join(ev_ex) or 'none', 'fix': 'add through lib/places.py with area evidence (the gate refuses it)', 'item': '#1453', 'who': 'me'},
            {'what': 'Pictures credited to an unknown author', 'count': doubts, 'example': 'places, species and nodes', 'fix': 'find the author or remove the picture (licence doubt)', 'item': '#887', 'who': 'you'},
        ]
        if st == 'pilot': problems = [r for r in problems if r['what'] not in ('Node picture entries no place shows', 'Pictures credited to an unknown author')]   # stored pictures are not tied to one stage: counted once, under main
        for r in problems: r['stage'] = st
        return problems
    problems = stage_problems('main') + stage_problems('pilot')
    missing = [   # the places the cleanup removed are not missing data on a main place: they are candidates for data-addplaces (owner, 12 Dec), not a dashboard line
    ] + [{'what': n + ' missing', 'count': ds[k]['missing'], 'have': '%d of %d have one' % (ds[k]['have'], ds[k]['items']), 'done': ds[k]['have'], 'total': ds[k]['items'], 'fix': ('the weekly job retries' if k == 'Place pictures' else 'the picture job found none it may use: refused pictures (licence or no named author) are held 30 days, then it tries again'), 'item': '#887', 'who': 'job'} for k, n in (('Place pictures', 'Place pictures'), ('Species and group pictures', 'Species and group pictures')) if k in ds and ds[k]['missing']]
    # outlines, stories and node pictures are counted per stage (owner, 12 Dec): main places and pilot places apart, so no number mixes the two
    import outline_records, node_photos
    ow = outline_records.OutlineRecords(root); npics = node_photos.NodePhotos(root).pics
    ps = {st: [i for i, x in stage_of.items() if (x == 'pilot') == (st == 'pilot')] for st in ('main', 'pilot')}
    concept_ids = {'main': set(), 'pilot': set()}; _tab = _table(root)
    for i, x in stage_of.items():
        try: eco = json.load(open(os.path.join(d, i + '.json'), encoding='utf-8'))
        except (OSError, ValueError): continue
        for nd in species.join(eco, _tab)['nodes']:
            if nd.get('cat') and nd.get('wiki'): concept_ids['pilot' if x == 'pilot' else 'main'].add(node_photos.node_id(nd['wiki']))
    for r in _tab.values():
        if r.get('sk') == 'resource' and r.get('wiki'): concept_ids['pilot' if r.get('stage') == 'pilot' else 'main'].add(node_photos.node_id(r['wiki']))   # a main row counts as main whether or not a main place shows it yet (owner, 22 Dec: 101, not 73)
    concept_ids['pilot'] -= concept_ids['main']   # a node concept a main place shows is main's
    have_tiles = {}
    for st in ('main', 'pilot'):
        pre = ''   # the section already says main or pilot (owner, 12 Dec)
        tot = len(ps[st]); no_o = sum(1 for i in ps[st] if i in ow.miss_); no_s = sum(1 for i in ps[st] if not story_of.get(i)); no_n = sum(1 for c in concept_ids[st] if c not in npics)
        have_tiles[st] = [('Place outlines', tot - no_o, tot), ('Place stories', tot - no_s, tot), ('Node pictures (soil, sun, water, climate...)', len(concept_ids[st]) - no_n, len(concept_ids[st]))]   # always shown, so a finished kind does not vanish from the page (owner, 12 Dec)
        missing += [dict(what=pre + w, count=c, have='%d of %d have one' % (n - c, n), done=n - c, total=n, fix=f, item='#887', who='job', stage=st) for w, c, n, f in (
            ('place outlines missing', no_o, tot, 'the weekly job retries'), ('place stories missing', no_s, tot, 'the story pipeline writes a batch every hour'), ('node pictures missing', no_n, len(concept_ids[st]), 'the weekly job retries')) if c]
        if no_env_s[st]: missing.append({'what': 'Places with no abiotic or no decomposer node', 'count': no_env_s[st], 'have': '%d of %d places' % (tot - no_env_s[st], tot), 'done': tot - no_env_s[st], 'total': tot, 'fix': 'add accurate nodes (regenerate adds a sunlight node to a place with plants)', 'item': '#1138', 'who': 'job', 'stage': st})
    pm = pilot_missing(root)
    for k, what in (('species', 'species'), ('plants', 'plants'), ('links', 'eating links'), ('photo', 'a picture')):
        if pm[k]: missing.append({'what': 'Places short of %s for main' % what, 'count': pm[k], 'have': '%d of %d pilot places have enough' % (pm['pilot'] - pm[k], pm['pilot']), 'done': pm['pilot'] - pm[k], 'total': pm['pilot'], 'fix': 'regenerate adds what has a sourced link and moves a place to main when it has everything', 'item': '#1443', 'who': 'job', 'stage': 'pilot'})
    for r in missing: r.setdefault('stage', 'main')   # the dashboard shows main and pilot apart (owner 12 Dec): an item is about one stage
    import species_photos as _sph; _pics = _sph.SpeciesPhotos(root).pics; _pt = [k for k, r in _table(root).items() if r.get('stage') == 'pilot' and r.get('sk', 'taxon') in ('taxon', 'group')]; pilot_nopic = sum(1 for k in _pt if k not in _pics)   # pilot rows need no picture (owner, 12 Dec)
    kinds = collections.Counter(r.get('sk') for r in _table(root).values() if r.get('stage') != 'pilot')   # main only: the pilot rows are counted in the pilot section (owner, 12 Dec)
    main_nodes = sum(1 for n in (nodes or []) if stage_of.get(n['place']) != 'pilot')
    stats = [{'label': 'Species rows', 'value': kinds.get('taxon', 0)}, {'label': 'Group rows', 'value': kinds.get('group', 0)}, {'label': 'Other rows (soil, sun, water...)', 'value': sum(1 for r in _tab.values() if r.get('sk') == 'resource' and r.get('stage') != 'pilot' and node_photos.node_id(r.get('wiki') or '') in concept_ids['main'])}, {'label': 'Place nodes', 'value': main_nodes}, {'label': 'Places', 'value': pm['main']}, {'label': 'Places in pilot', 'value': pm['pilot']}, {'label': 'Places ready for main', 'value': pm['ready'], 'of': pm['pilot']}, {'label': 'Accepted by design (checked and left as they are)', 'value': len(accepted_list(root, rows)), 'note': 'each has a reason; listed in the working detail'}]
    stats += [{'label': k, 'value': ds[k]['have'], 'of': ds[k]['items']} for k in ('Place pictures', 'Species and group pictures') if k in ds]
    for r in stats: r['stage'] = 'pilot' if r['label'] in ('Places in pilot', 'Places ready for main') else 'main'
    _cr = credited(root, _tab)   # a picture with a named author, a licence and its source page counts as sourced (owner, 22 Dec)
    stats += [{'label': l, 'value': _cr[k], 'of': _cr[k], 'stage': 'main'} for l, k in (('Place pictures with a credit', 'places'), ('Species pictures with a credit', 'taxon'), ('Group pictures with a credit', 'group'), ('Node pictures with a credit', 'resource'), ('Journey pictures with a credit', 'journeys'), ('Outlines with a credit', 'outlines'))]
    for st in ('main', 'pilot'): stats += [{'label': l, 'value': h, 'of': t, 'stage': st} for l, h, t in have_tiles.get(st, [])]
    stats += [{'label': 'Species and group rows (a place may not need them)', 'value': len(_pt), 'stage': 'pilot'}, {'label': 'Species and group rows with a stored picture', 'value': len(_pt) - pilot_nopic, 'of': len(_pt), 'stage': 'pilot'}]
    import rows as _rows, contracts as _c; _rw = _rows.Rows(root); _have = collections.Counter(); _n = collections.Counter()   # what main rows have, from the one definition (rows.main_problems): a step is "had" when it is not in the row's problems
    _why = {'picture': 'no picture', 'taxonomy': 'no taxonomy', 'summary': 'no summary', 'trophic': 'no trophic level'}
    for sid, r in _tab.items():
        sk = r.get('sk') or 'taxon'
        if r.get('stage') == 'pilot' or sk not in _c.SPECIES_REQUIRED: continue
        bad = _rw.main_problems(sid, cached=True)
        for step in _c.SPECIES_REQUIRED[sk]:
            _n[(sk, step)] += 1; _have[(sk, step)] += _why[step] not in bad
    G = {'taxon': 'Species and groups', 'resource': 'Other rows (soil, sun, water...)'}
    for sk, step, label in (('taxon', 'taxonomy', 'Species with a taxonomy entry'), ('taxon', 'trophic', 'Species with a trophic level'), ('taxon', 'summary', 'Species with a summary'), ('taxon', 'picture', 'Species with a picture'), ('group', 'summary', 'Groups with a summary'), ('group', 'picture', 'Groups with a picture'), ('resource', 'summary', 'Other rows with a summary'), ('resource', 'picture', 'Other rows with a picture')):
        if _n[(sk, step)]: stats.append({'label': label, 'value': _have[(sk, step)], 'of': _n[(sk, step)], 'stage': 'main', 'group': G.get(sk, 'Species and groups')})
    _grp = {'Species rows': 'Species and groups', 'Group rows': 'Species and groups', 'Species and group pictures': 'Species and groups', 'Other rows (soil, sun, water...)': 'Other rows (soil, sun, water...)', 'Node pictures (soil, sun, water, climate...)': 'Other rows (soil, sun, water...)', 'Journey pictures': 'Journeys'}
    for r in stats:
        if r['stage'] == 'main': r.setdefault('group', _grp.get(r['label'], 'Places'))   # the main tiles are shown in four sections (owner, 13 Dec)
    _main_ids = {i for i, x in stage_of.items() if x != 'pilot'}; ev = _pin.evidence_counts(root, _main_ids)
    ev['record'] = ev['gbif'] + ev['wikipedia']   # either one proves the species is in the place (owner, 23 Dec); a subspecies may only have the page
    for label, key, note in (('with a record', 'record', ''), ('with a GBIF record', 'gbif', ''), ('with a Wikipedia page that names the species', 'wikipedia', 'none recorded yet' if not ev['wikipedia'] else ''), ('with only a bare "search" (no record)', 'search', ''), ('with no evidence yet', 'none', 'the validator limits this one'), ('not yet checked', 'no_outline', 'part of "no evidence yet": the place has no outline')):
        stats.append({'label': label, 'value': ev[key], 'of': ev['pairs'], 'note': note, 'sub': 'Evidence for %s species listings (groups, soil, sun and water are not checked)' % format(ev['pairs'], ','), 'stage': 'main', 'group': 'Places'})   # evidence per (place, species) pair, lib/place_inputs.py evidence_counts: the same count the validator limits
    # What the place nodes are made of (owner, 13 Dec): by kind of row, and the species ones by food web level
    _nk = collections.Counter(); _lv = collections.Counter()
    for n in (nodes or []):
        if stage_of.get(n['place']) == 'pilot': continue
        r = _tab.get(n.get('sp')) or {}; k = r.get('sk') or 'taxon'; _nk[k] += 1
        if k == 'taxon': _lv[r.get('tl')] += 1
    for sub, label, v, of in [('Place nodes by type', l, _nk[k], main_nodes) for k, l in (('taxon', 'Species'), ('resource', 'Soil, sun, water and similar'), ('group', 'Groups'))] + [('Species nodes by food web level', l, _lv[k], _nk['taxon']) for k, l in ((1, 'Level 1: producers'), (2, 'Level 2: plant-eaters and similar'), (3, 'Level 3: predators'), (4, 'Level 4: top predators'))]:
        if of: stats.append({'label': label, 'value': v, 'of': of, 'sub': sub, 'stage': 'main', 'group': 'Places'})
    _pn, _pd, _ps = source_counts(root)
    stats.append({'label': 'Places with a read day on every source', 'value': _pd, 'of': _pn, 'sub': 'Where the facts came from', 'stage': 'main', 'group': 'Places'})
    stats.append({'label': 'Places with a story or a summary', 'value': _ps, 'of': _pn, 'sub': 'Where the facts came from', 'stage': 'main', 'group': 'Places'})
    _sp_about = [r for r in _tab.values() if r.get('stage') != 'pilot' and r.get('about')]
    stats.append({'label': 'Species sentences with their Wikipedia revision', 'value': sum(1 for r in _sp_about if (r.get('aboutFrom') or {}).get('rev')), 'of': len(_sp_about), 'sub': 'Where the facts came from', 'stage': 'main', 'group': 'Species and groups'})
    for label, have, of, grp, sub in record_counts(root, _tab):
        if of: stats.append({'label': label, 'value': have, 'of': of, 'sub': sub, 'stage': 'main', 'group': grp})
    # The same counts for pilot (owner, 22 Dec): pilot is measured like main, so the pilot table can show the same Count, Complete and Sourced. Base nodes are not split by stage and are left out.
    _pn2, _pd2, _ps2 = source_counts(root, 'pilot')
    stats += [{'label': 'Places with a read day on every source', 'value': _pd2, 'of': _pn2, 'stage': 'pilot'}, {'label': 'Places with a story or a summary', 'value': _ps2, 'of': _pn2, 'stage': 'pilot'}]
    # Species in places and eating links, for the pilot places (owner, 23 Dec)
    _ev = _pin.evidence_counts(root, {i for i, x in stage_of.items() if x == 'pilot'}); _have_l, _all_l = place_links(root, _tab, 'pilot')
    stats += [{'label': l, 'value': v, 'of': of, 'stage': 'pilot', 'group': 'Places', 'sub': sub} for l, v, of, sub in (('with a record', _ev['gbif'] + _ev['wikipedia'], _ev['pairs'], 'Evidence for %s species listings' % format(_ev['pairs'], ',')), ('with a GBIF record', _ev['gbif'], _ev['pairs'], 'Evidence for %s species listings' % format(_ev['pairs'], ',')), ('Eating links with their evidence', _have_l, _all_l, 'Every link carries the records it came from')) if of]
    _sa = [r for r in _tab.values() if r.get('stage') == 'pilot' and r.get('about')]
    stats.append({'label': 'Species sentences with their Wikipedia revision', 'value': sum(1 for r in _sa if (r.get('aboutFrom') or {}).get('rev')), 'of': len(_sa), 'stage': 'pilot'})
    for label, have, of, grp, sub in record_counts(root, _tab, 'pilot'):
        if of and not label.startswith(('Eating links', 'Places with all four base')): stats.append({'label': label, 'value': have, 'of': of, 'stage': 'pilot'})
    _crp = credited(root, _tab, 'pilot'); _pr = {'places': 'Place pictures', 'taxon': 'Species pictures', 'group': 'Group pictures', 'resource': 'Node pictures', 'journeys': 'Journey pictures'}
    stats += [{'label': l + ' with a credit', 'value': _crp[k], 'of': _crp[k], 'stage': 'pilot'} for k, l in list(_pr.items()) + [('outlines', 'Outlines')] if k not in ('journeys', 'resource')]
    _hp = collections.Counter(); _np = collections.Counter()
    for sid, r in _tab.items():
        sk = r.get('sk') or 'taxon'
        if r.get('stage') != 'pilot' or sk not in _c.SPECIES_REQUIRED: continue
        bad = _rw.main_problems(sid, cached=True)
        for step in _c.SPECIES_REQUIRED[sk]: _np[(sk, step)] += 1; _hp[(sk, step)] += _why[step] not in bad
    for sk, step, label in (('taxon', 'taxonomy', 'Species with a taxonomy entry'), ('taxon', 'trophic', 'Species with a trophic level'), ('taxon', 'summary', 'Species with a summary'), ('taxon', 'picture', 'Species with a picture'), ('group', 'summary', 'Groups with a summary'), ('group', 'picture', 'Groups with a picture'), ('resource', 'summary', 'Other rows with a summary')):
        if _np[(sk, step)]: stats.append({'label': label, 'value': _hp[(sk, step)], 'of': _np[(sk, step)], 'stage': 'pilot'})
    if pm['pilot']: stats.append({'label': 'Place pictures', 'value': pm['pilot'] - pm['photo'], 'of': pm['pilot'], 'stage': 'pilot'})
    _crp_j = credited(root, _tab, 'pilot')['journeys']
    _jr = []
    for f in sorted(os.listdir(os.path.join(root, 'data', 'journeys'))) if os.path.isdir(os.path.join(root, 'data', 'journeys')) else []:
        if f.endswith('.json') and f != 'config.json':
            try: j = json.load(open(os.path.join(root, 'data', 'journeys', f), encoding='utf-8'))
            except (OSError, ValueError): continue
            if isinstance(j, dict): _jr.append(j)
    import journey_photos; _jp = journey_photos.JourneyPhotos(root).pics
    for st in ('main', 'pilot'):   # journeys have a stage of their own (#1443): each is counted in its own section (owner, 23 Dec)
        js = [j for j in _jr if (j.get('stage') == 'pilot') == (st == 'pilot')]
        if not js: continue
        stops = sum(len(j.get('stops') or []) for j in js)
        stats += [dict({'label': l, 'value': v, 'stage': st, 'group': 'Journeys'}, **{k: x for k, x in (('of', of), ('note', note)) if x}) for l, v, of, note in (('Journeys', len(js), None, ''), ('Journey stops', stops, None, '%.1f per journey' % (stops / len(js))), ('Journeys with a source', sum(1 for j in js if j.get('sources')), len(js), ''), ('Journey pictures', sum(1 for j in js if j.get('id') in _jp), len(js), ''))]
        if st == 'pilot': stats.append({'label': 'Journey pictures with a credit', 'value': _crp_j, 'of': _crp_j, 'stage': 'pilot', 'group': 'Journeys'})
    # Progress (owner, 13 Dec): genus-level rows placed in main places (#1599), and the pilot rows that already meet every main rule (rows.main_problems, #1600)
    import json as _j
    import species as _spc; _tax = _spc.taxonomy_of(_table(root))
    _used = set(); _listed = set()
    for pid, e in _pin.places(root):
        if e.get('stage') != 'pilot': _used.update(_pin.species_of(e, _tab)); _listed.update(n.get('sp') for n in e.get('nodes') or [] if isinstance(n, dict))
    for r in stats:   # species and groups apart: how many of the main rows a main place lists (owner, 14 Dec)
        if r['label'] in ('Species rows', 'Group rows'):
            sk = 'taxon' if r['label'] == 'Species rows' else 'group'
            r['note'] = '%s listed in main places' % format(sum(1 for i, x in _tab.items() if x.get('stage') != 'pilot' and (x.get('sk') or 'taxon') == sk and i in _listed), ',')
    _genus = sorted(x for x in _used if (_tax.get(x) or {}).get('rank') == 'GENUS')
    stats.append({'label': 'Rows that name only a genus, placed in places', 'value': len(_genus), 'of': len(_used), 'note': 'each is swapped for real species (#1599)', 'stage': 'main', 'group': 'Species and groups'})
    _pk = [k for k, r in _tab.items() if r.get('stage') == 'pilot' and (r.get('sk') or 'taxon') in ('taxon', 'group')]
    stats.append({'label': 'Pilot rows that already meet every main rule', 'value': sum(1 for k in _pk if not _rw.main_problems(k, cached=True)), 'of': len(_pk), 'note': 'they move up when a place that uses them is promoted', 'stage': 'pilot', 'group': 'Species and groups'})
    _held = [sum(1 for n in json.load(open(os.path.join(root, 'data', 'held', f), encoding='utf-8'))['nodes'] if (_tab.get(n.get('sp')) or {}).get('sk') != 'resource') for f in (os.listdir(os.path.join(root, 'data', 'held')) if os.path.isdir(os.path.join(root, 'data', 'held')) else []) if f.endswith('.json')]
    stats.append({'label': 'Listings held (no sighting record)', 'value': sum(_held), 'note': 'in %d places; off main until a record is found (#1601)' % sum(1 for x in _held if x), 'stage': 'pilot', 'group': 'Places'})   # owner 14 Dec: held listings are counted with pilot, not main
    for r in stats:   # pilot is laid out like main: the same sections (owner, 13 Dec); a pilot row needs no picture, so that tile is gone
        if r['stage'] == 'pilot' and 'group' not in r: r['group'] = 'Species and groups' if r['label'].startswith('Species and group rows') else 'Other rows (soil, sun, water...)' if r['label'].startswith('Node pictures') else 'Places'
    stats = [r for r in stats if r['label'] not in ('Species and group pictures', 'Other rows with a picture', 'Species and group rows with a stored picture')]
    # What main rows still lack, listed under Missing with who fixes it (the gaps the tiles show)
    _gap = {('taxon', 'taxonomy'): ('Species with no taxonomy entry', 'a data job writes it: data-updatespecies retaxonomy (an add writes it for a new row)', 'job'), ('taxon', 'summary'): ('Species with no summary', 'no job writes a summary for an existing row yet; a new row needs one to be added', 'me'), ('group', 'summary'): ('Groups with no summary', 'no job writes a summary for an existing row yet', 'me'), ('resource', 'summary'): ('Other rows with no summary', 'no job writes one for an existing row yet', 'me'), ('taxon', 'trophic'): ('Species with no trophic level', 'set when the row is added', 'me'), ('taxon', 'picture'): ('Species with no picture', 'the picture job retries', 'job'), ('group', 'picture'): ('Groups with no picture', 'the picture job retries', 'job'), ('resource', 'picture'): ('Other rows with no picture', 'the weekly node picture job retries', 'job')}
    for (sk, step), (what, fix, who) in _gap.items():
        n = _n[(sk, step)] - _have[(sk, step)]
        if n > 0: missing.append({'what': what, 'count': n, 'have': '%d of %d have one' % (_have[(sk, step)], _n[(sk, step)]), 'done': _have[(sk, step)], 'total': _n[(sk, step)], 'fix': fix, 'item': '#1600', 'who': who, 'stage': 'main'})   # the per-kind tiles and the node pictures tile say the same
    ORDER = {'Places': ['Places', 'Place pictures', 'Place outlines', 'Place stories', 'Place nodes', 'Accepted by design (checked and left as they are)', 'Species', 'Soil, sun, water and similar', 'Groups', 'Level 1: producers', 'Level 2: plant-eaters and similar', 'Level 3: predators', 'Level 4: top predators', 'with a GBIF record', 'with a Wikipedia page that names the species', 'with only a bare "search" (no record)', 'with no evidence yet', 'not yet checked'],
             'Species and groups': ['Species rows', 'Group rows', 'Rows that name only a genus, placed in places', 'Species with a taxonomy entry', 'Species with a trophic level', 'Species with a summary', 'Species with a picture', 'Groups with a summary', 'Groups with a picture'],
             'Other rows (soil, sun, water...)': ['Other rows (soil, sun, water...)', 'Node pictures (soil, sun, water, climate...)', 'Other rows with a summary'],
             'Journeys': ['Journeys', 'Journey pictures', 'Journey stops', 'Journeys with a source']}
    PORDER = {'Places': ['Places in pilot', 'Places ready for main', 'Listings held (no sighting record)', 'Place outlines', 'Place stories'], 'Species and groups': ['Species and group rows (a place may not need them)', 'Pilot rows that already meet every main rule'], 'Other rows (soil, sun, water...)': ['Node pictures (soil, sun, water, climate...)']}   # pilot: the same sections, its own order
    # the order tiles are shown: the thing, then what it has, then what sits inside it (owner, 13 Dec)
    def _k(r):
        o = (PORDER if r.get('stage') == 'pilot' else ORDER).get(r.get('group'), []); return (r.get('stage') != 'pilot', list(ORDER).index(r['group']) if r.get('group') in ORDER else 9, o.index(r['label']) if r['label'] in o else 99)
    stats.sort(key=_k)
    return {'problems': problems, 'missing': missing, 'stats': stats, 'oneStep': pm['oneStep']}

def record_counts(root, tab, stage='main'):
    """The tiles for "where did this come from" on main (owner, 22 Dec: add every count): [(label, have, of, group, sub)]. A value counts as recorded when it carries its source or rule and its day; conservation is optional, so it is counted against the rows that have a status."""
    import re
    day = lambda x: bool(re.match(r'^\d{4}-\d\d-\d\d', str((x or {}).get('at') or '')))
    rows = [r for r in tab.values() if (r.get('stage') == 'pilot') == (stage == 'pilot') and (r.get('sk') or 'taxon') == 'taxon']
    cons = [r for r in rows if r.get('cons')]; desc = [r for r in rows if r.get('desc') or (r.get('descFrom') or {}).get('rule') == 'role-v1']   # role-v1 rows store no sentence: the page builds it (#1921)
    out = [('Species with a conservation status', len(cons), len(rows), 'Species and groups', 'Optional: not every species has one'),
           ('Conservation statuses with the day they were read', sum(1 for r in cons if day(r['cons'])), len(cons), 'Species and groups', 'Where the facts came from'),
           ('Species names with their source and day', sum(1 for r in rows if (r.get('nameFrom') or {}).get('src') and day(r.get('nameFrom'))), len(rows), 'Species and groups', 'Where the facts came from'),
           ('Trophic levels with their rule and day', sum(1 for r in rows if (r.get('tlFrom') or {}).get('rule') and day(r.get('tlFrom'))), len(rows), 'Species and groups', 'Where the facts came from'),
           ('Species with a description on the page', len(desc), len(rows), 'Species and groups', 'What the page shows (a stored sentence, or the role sentence the build makes)'),
           ('Species descriptions with their rule', sum(1 for r in desc if (r.get('descFrom') or {}).get('rule')), len(desc), 'Species and groups', 'Where the facts came from')]
    import admission, place_inputs; recs = place_inputs.PlaceInputs(root).recs; d = os.path.join(root, 'data', 'places'); n = txt = st = stored = web = webrec = 0
    for f in sorted(os.listdir(d)):
        if not f.endswith('.json') or f in data_audit.SKIP: continue
        try: e = _load(root, os.path.join(d, f))
        except Exception: continue
        if not isinstance(e, dict) or 'nodes' not in e or (e.get('stage') == 'pilot') != (stage == 'pilot'): continue
        n += 1; r = recs.get(e.get('id')) or {}
        if (e.get('textFrom') or {}).get('rule') and day(e.get('textFrom')): txt += 1
        if e.get('story'): st += 1; stored += admission.story_sourced(r.get('story'))
        webrec += bool((r.get('web') or {}).get('at'))
    import validate_data; gaps = len(validate_data.base_node_gaps(root))
    out += [('Places with all four base nodes (sunlight, rainfall, soil, decomposers)', n - gaps, n, 'Places', 'Every place has its base nodes'),
            ('Card lines (blurb, notes, tip) with their rule and day', txt, n, 'Places', 'Where the facts came from'),
            ('Stories with a record of their source page', stored, st, 'Places', 'Where the facts came from'),
            ('Food webs with a record of what they were built from', webrec, n, 'Places', 'Where the facts came from')]
    links = have = 0; dd = os.path.join(root, 'data', 'diets')
    for sub in sorted(os.listdir(dd)) if os.path.isdir(dd) else []:
        for f in os.listdir(os.path.join(dd, sub)):
            try: prey = (json.load(open(os.path.join(dd, sub, f), encoding='utf-8')) or {}).get('prey') or {}
            except (OSError, ValueError): continue
            for v in prey.values(): links += 1; have += bool(v.get('src') and v.get('at')) or bool(v.get('ev'))
    out.append(('Eating links with their evidence', have, links, 'Places', 'Every link carries the records it came from'))
    return out


def place_links(root, tab, stage):
    """(with evidence, all): the different eating links (food species, eater species) the places of one stage show, and how many carry their evidence, in the eating-link table (data/diets/) or in the place itself."""
    import diets, species
    t = diets.table(root); d = os.path.join(root, 'data', 'places'); seen = {}
    for f in sorted(os.listdir(d)):
        if not f.endswith('.json') or f in data_audit.SKIP: continue
        try: e = json.load(open(os.path.join(d, f), encoding='utf-8'))   # as stored: the node names its species row (`sp`)
        except (OSError, ValueError): continue
        if not isinstance(e, dict) or 'nodes' not in e or (e.get('stage') == 'pilot') != (stage == 'pilot'): continue
        try: nodes = species.join(dict(e, nodes=[dict(n) for n in e['nodes']], raw=[]), tab)['nodes']   # a node's id can come from its species row
        except (KeyError, TypeError, ValueError, SystemExit): continue
        sid = {j.get('id'): n.get('sp') for n, j in zip(e['nodes'], nodes)}; own = e.get('ev') or {}
        for r in e.get('raw') or []:
            if diets.kind_of(r) not in diets.EATS: continue
            pair = (sid.get(r[0]), sid.get(r[1])); k = r[0] + '>' + r[1]; x = t.get(pair) or {}
            ok = bool(own[k]) if k in own else bool(x.get('src') and x.get('at')) or bool(x.get('ev'))
            seen[pair] = seen.get(pair, False) or ok
    return sum(seen.values()), len(seen)


STEPS = (('photo', 'A photo with its credit'), ('links', 'More eating links'), ('species', 'More species'), ('plants', 'More plants'), ('outline', 'An outline with its credit'), ('story', 'A story or summary with its source'),
         ('date', 'A read day on a source'), ('text', 'The rule and day behind the place text'), ('sighting', 'A sighting record for every species'))
STEP_OF = {'a source without its read day': 'date', 'place text without its rule and day': 'text', 'picture without its credit': 'photo', 'outline without its credit': 'outline', 'story without its source page record': 'story', 'park without a story or a valid summary': 'story'}   # the reasons of admission.unsourced


def pilot_missing(root):
    """What the pilot places still lack for main (owner 9 Dec: "we should know what is missing for pilot places"): {'pilot': n, 'main': n, 'species': n, 'plants': n, 'links': n, 'photo': n, 'ready': n}, a place counted once per thing it lacks and in `ready` when it lacks none. The floors are lib/admission.py's `missing`, as the gate and `regenerate` use them; the photo is the list of photos/places/places.json."""
    import admission, species
    tab = _table(root); full = os.path.join(root, 'data', 'places'); c = dict(pilot=0, main=0, species=0, plants=0, links=0, photo=0, ready=0); one = {k: [] for k, _ in STEPS}
    import place_pics
    man = place_pics.load(root)['pics']   # one record file per place (#2020), or the old combined list
    import place_inputs; recs = place_inputs.PlaceInputs(root).recs
    for f in sorted(os.listdir(full)):
        if not f.endswith('.json'): continue
        try: e = json.load(open(os.path.join(full, f), encoding='utf-8'))
        except (OSError, ValueError): continue
        if not isinstance(e, dict) or not e.get('nodes'): continue
        if e.get('stage') != 'pilot': c['main'] += 1; continue
        c['pilot'] += 1
        unseen = admission.unevidenced(e, root, tab)   # first: species.join below replaces each node's species id, and this count would then always be 0
        try: w = admission.missing(species.join(e, tab), lambda n: n.get('tl') or 0)
        except (KeyError, TypeError, ValueError, SystemExit): continue
        ph = e.get('id') in man or e.get('imgwiki') in man
        for k in ('species', 'plants', 'links'): c[k] += any(x.startswith(k) for x in w)
        c['photo'] += not ph
        # every rule the promotion applies (lib/admission.py): floors, picture, sources (#2122) and a sighting record for each species
        left = {x.split()[0] for x in w} & {'species', 'plants', 'links'}
        if not ph: left.add('photo')
        left |= {STEP_OF[x] for x in admission.unsourced(species.join(e, tab), root, recs)}
        if unseen: left.add('sighting')
        c['ready'] += not left
        if len(left) == 1: one[left.pop()].append(e.get('name') or f[:-5])
    c['oneStep'] = sorted(({'what': lab, 'count': len(one[k]), 'places': sorted(one[k])} for k, lab in STEPS if one[k]), key=lambda x: -x['count'])
    return c


def place_rule_counts(root):
    """How many places break each place rule of docs/PROMOTION.md (owner 6 Dec 2026: the rules apply to every place, pilot included): {'places': n, 'pilot': n, 'unsourced': n, 'floors': n, 'any': n, 'no_outline': n}, counted with lib/admission.py as the gate does."""
    import admission, species
    tab = _table(root); full = os.path.join(root, 'data', 'places'); c = dict(places=0, pilot=0, unsourced=0, floors=0, any=0, no_outline=0)
    for f in sorted(os.listdir(full)):
        if not f.endswith('.json'): continue
        try: e = json.load(open(os.path.join(full, f), encoding='utf-8'))
        except (OSError, ValueError): continue
        if not isinstance(e, dict) or not e.get('nodes'): continue
        c['places'] += 1; c['pilot'] += e.get('stage') == 'pilot'
        if not os.path.exists(os.path.join(root, 'data', 'outlines', f)): c['no_outline'] += 1
        try: w = admission.problems(species.join(e, tab), lambda n: n.get('tl') or 0)
        except (KeyError, TypeError, ValueError, SystemExit): continue
        if w: c['any'] += 1
        c['unsourced'] += any('without evidence' in x for x in w)
        c['floors'] += any(x.split(' ')[0] in ('species', 'plants', 'links') for x in w)
    return c


def rules(root):
    """Each data rule about a master-list row, where it is checked (the writer behind data-addspecies, data-updatespecies, data-deletespecies; the gate; the weekly audit) and how many rows break it now. Counts are the gate's own (build/validate_data.py)."""
    import validate_data as v, species
    sp = _table(root)
    def n(errs): return len(errs)
    shared = v.page_errors(root, sp); unused = v.unused_row_errors(root, sp); waiting = v.unused_rows(root, sp)[1]
    W = 'add, update'
    pe = v.place_errors(root); pc = place_rule_counts(root); lim = 'gate: %d places miss a place rule, limit %d, can only go down' % (pc['any'], v.PLACE_ADMISSION_LIMIT)
    return [
        {'rule': 'Place rule 1', 'what': 'Species from an official list, or sightings inside the park outline and up to 2 km around it', 'where': 'add place (jobs/draft.py); not checked on existing places', 'broken': 'not measured; %d of %d places have no outline' % (pc['no_outline'], pc['places'])},
        {'rule': 'Place rule 2', 'what': 'A source behind every feeding link (GloBI, or a Wikipedia sentence)', 'where': 'add, update place (lib/places.py); ' + lim, 'broken': '%d places' % pc['unsourced']},
        {'rule': 'Place rule 5', 'what': 'Floors: species, 3 plants and links (8 and 10, or 12 and 15 without an official list)', 'where': 'add, update place (lib/places.py); ' + lim, 'broken': '%d places' % pc['floors']},
        {'rule': 'Place rules, all', 'what': 'Every place, pilot included, meets the place rules (owner 6 Dec 2026)', 'where': 'gate', 'broken': '%d of %d places (%d in pilot)' % (pc['any'], pc['places'], pc['pilot'])},
        {'rule': 'R1', 'what': 'One page, one row (per kind)', 'where': W + ' (writer); gate', 'broken': 'over the gate limit' if shared else 0},
        {'rule': 'R9', 'what': 'Resource rows in their own folder, with a kind', 'where': W + ' (writer); gate', 'broken': '0'},
        {'rule': 'R10', 'what': 'A row no place uses is in pilot; only a row with bad data is deleted', 'where': 'update (writer); gate (a new row may wait %d days for a place)' % v.UNUSED_GRACE_DAYS, 'broken': ('over the gate limit' if unused else '0') + (', %d new row(s) waiting for a place' % len(waiting) if waiting else '')},
        {'rule': 'R5a', 'what': 'A name no other row holds', 'where': W + ' (writer); audit', 'broken': 'see name check'},
        {'rule': 'R8', 'what': 'A new row arrives complete: picture, summary, taxonomy', 'where': 'add (data-addspecies)', 'broken': 'at creation only'},
        {'rule': 'R12', 'what': 'Row ids never change', 'where': 'update (writer); gate', 'broken': '0'},
        {'rule': 'P1', 'what': 'A place\'s id is its file name', 'where': 'add, update, delete place (lib/places.py); gate', 'broken': str(sum(1 for e in pe if '(P1' in e))},
        {'rule': 'P2', 'what': 'A place id is lowercase letters and digits and starts with a letter', 'where': 'add place (lib/places.py); gate', 'broken': str(sum(1 for e in pe if '(P2' in e))},
        {'rule': 'N6', 'what': 'A node picture entry exists only for a concept some place shows', 'where': 'gate (limit %d, can only go down)' % v.NODE_ORPHAN_LIMIT, 'broken': 'see audit'},
        {'rule': 'D6', 'what': 'A link whose consumer is an obligate scavenger (a vulture) is scavenged, never eaten', 'where': 'add, update place (lib/places.py); gate (limit %d)' % v.OBLIGATE_EATEN_LIMIT, 'broken': str(len(v.obligate_eaten(root)))},
        {'rule': 'Q2', 'what': 'The validator never passes a run that checked nothing', 'where': 'build/validate.py; gate', 'broken': '0'},
        {'rule': 'P3', 'what': 'No two places are the same place (same name within 8 km, or within 5 km sharing a distinctive word)', 'where': 'add place (lib/places.py); gate (%d pairs held, can only go down)' % v.PLACE_DUPLICATE_LIMIT, 'broken': '%d pairs' % len(v.place_pairs(root))},
        {'rule': 'P4', 'what': 'A new place needs its article, outline, picture, enough species and a food web of at least %d nodes' % __import__('contracts').PLACE_MIN_NODES, 'where': 'add place (lib/places.py)', 'broken': 'at creation only'},
        {'rule': 'R2 to R5', 'what': 'The page is a real article about the row, with the right name', 'where': 'audit (web check)', 'broken': 'see name check'},
    ]


def sources():
    """Which source is used for what (#1608): the owner-controlled list, lib/allowed_sources.json."""
    with open(os.path.join(ROOT, 'lib', 'allowed_sources.json'), encoding='utf-8') as h: d = json.load(h)
    return [{'source': k, 'use': v.get('used_for', ''), 'licences': ', '.join(v.get('allowed_licences') or [])} for k, v in d['sources'].items()]

_TABLE = {}
def _table(root):
    """The species table, read from disk once per root (#2012): it is 5,600 row files and this page asked for it eleven times. payload() starts afresh."""
    import species
    if root not in _TABLE: _TABLE[root] = species.table(root)
    return _TABLE[root]

def _load(root, path):
    """A place joined with the species table: species.load reads the whole table for every place (1,549 times, #2012), this uses the one read."""
    import species
    with open(path, encoding='utf-8') as h: return species.join(json.load(h), _table(root))

# The main page's table (owner, 22 Dec, #2089): a row per kind of data; each field is "complete" (the data is there) or "sourced" (a record of where it came from, with the day). Fields are the tiles of `fixfirst(...)['stats']`, found by label (and, for the evidence counts, the start of their heading).
KINDS = [
    ('Places', 'Places', None, [('Place pictures', 'complete'), ('Place outlines', 'complete'), ('Place stories', 'complete'), ('Places with all four base nodes (sunlight, rainfall, soil, decomposers)', 'complete'),
                               ('Places with a read day on every source', 'sourced'), ('Places with a story or a summary', 'sourced'), ('Card lines (blurb, notes, tip) with their rule and day', 'sourced'),
                               ('Stories with a record of their source page', 'sourced'), ('Food webs with a record of what they were built from', 'sourced')]),
    ('Species in places', 'Species', 'Place nodes by type', [('with a record', 'sourced', 'Evidence for')]),
    ('Eating links', None, None, [('Eating links with their evidence', 'sourced')]),
    ('Species', 'Species rows', None, [('Species with a taxonomy entry', 'complete'), ('Species with a trophic level', 'complete'), ('Species with a summary', 'complete'), ('Species with a picture', 'complete'),
                                       ('Species with a conservation status', 'complete'), ('Species sentences with their Wikipedia revision', 'sourced'), ('Conservation statuses with the day they were read', 'sourced'),
                                       ('Species names with their source and day', 'sourced'), ('Trophic levels with their rule and day', 'sourced'), ('Species descriptions with their rule', 'sourced')]),
    ('Groups', 'Group rows', None, [('Groups with a summary', 'complete'), ('Groups with a picture', 'complete')]),
    ('Other nodes (soil, sun, water...)', 'Other rows (soil, sun, water...)', None, [('Node pictures (soil, sun, water, climate...)', 'complete'), ('Other rows with a summary', 'complete')]),
    ('Journeys', 'Journeys', None, [('Journey pictures', 'complete'), ('Journeys with a source', 'sourced')]),
]
PROBLEM_KIND = {'Place nodes that duplicate an existing row': 'Species in places', 'Place nodes whose page may be the wrong kind of thing': 'Species in places', 'Species with no record that they occur in the place': 'Species in places',
                'Species added with no evidence': 'Species in places', 'Node picture entries no place shows': 'Other nodes (soil, sun, water...)', 'Pictures credited to an unknown author': 'Places',
                'Wrong rows kept because a journey ends at their node': 'Journeys'}   # every other kind of bad data is about a species row

def by_kind(stats, problems, stage='main'):
    """[{kind, count, complete: [have, of], sourced: [have, of], fields: [{label, have, of, col}], weakest, problems: [{what, count}]}] for the main table (#2089). A share adds up its fields (a field is a count of rows or places that have the data, `of` how many could)."""
    main = [x for x in stats if (x.get('stage') == 'pilot') == (stage == 'pilot')]; out = []
    def find(label, sub=None):
        for x in main:
            if x['label'] == label and (sub is None or str(x.get('sub') or '').startswith(sub)): return x
    for kind, count_label, count_sub, fields in KINDS:
        f = []
        for fl in fields:
            x = find(fl[0], fl[2] if len(fl) > 2 else None)
            if x and x.get('of'): f.append({'label': fl[0], 'have': x['value'], 'of': x['of'], 'col': fl[1]})
        c = find(count_label, count_sub) if count_label else None
        count = c['value'] if c else (f[0]['of'] if f else 0)
        if stage == 'pilot' and kind == 'Places': count = (find('Places in pilot') or {}).get('value', count)
        share = lambda col: [sum(x['have'] for x in f if x['col'] == col), sum(x['of'] for x in f if x['col'] == col)]
        gaps = [x for x in f if x['have'] < x['of']]; weakest = min(gaps, key=lambda x: x['have'] / x['of']) if gaps else None
        pr = [{'what': p['what'], 'count': p['count']} for p in problems if (p.get('stage') == 'pilot') == (stage == 'pilot') and p['count'] > 0 and PROBLEM_KIND.get(p['what'], 'Species') == kind]
        out.append({'kind': kind, 'count': count, 'complete': share('complete'), 'sourced': share('sourced'), 'fields': sorted(f, key=lambda x: x['have'] / x['of']),
                    'weakest': {'label': weakest['label'], 'have': weakest['have'], 'of': weakest['of']} if weakest else None, 'problems': pr})
    return out

# The field tables (owner, 22 Dec): one line per field with count, complete and sourced, the same columns as the kind table; a data field and its source record share a line. (table, field, complete tile, sourced tile, count tile or None: then the count is the first tile's total)
MAIN_FIELDS = [
    ('Places', 'Stories', 'Place stories', 'Stories with a record of their source page'), ('Places', 'Pictures', 'Place pictures', 'Place pictures with a credit'), ('Places', 'Outlines', 'Place outlines', 'Outlines with a credit'),
    ('Places', 'Base nodes (sun, rain, soil, decomposers)', 'Places with all four base nodes (sunlight, rainfall, soil, decomposers)', None),
    ('Places', 'Place text (story or summary)', 'Places with a story or a summary', 'Places with a story or a summary'),
    ('Places', 'Card lines (blurb, notes, tip)', None, 'Card lines (blurb, notes, tip) with their rule and day'), ('Places', 'Source pages with their read day', None, 'Places with a read day on every source'),
    ('Places', 'Food webs (what they were built from)', None, 'Food webs with a record of what they were built from'),
    ('Species', 'Taxonomy', 'Species with a taxonomy entry', None), ('Species', 'Trophic level', 'Species with a trophic level', 'Trophic levels with their rule and day'),
    ('Species', 'Summary', 'Species with a summary', 'Species sentences with their Wikipedia revision'), ('Species', 'Picture', 'Species with a picture', 'Species pictures with a credit'),
    ('Species', 'Conservation status', 'Species with a conservation status', 'Conservation statuses with the day they were read'), ('Species', 'Name', None, 'Species names with their source and day'),
    ('Species', 'Description', 'Species with a description on the page', 'Species descriptions with their rule'), ('Species', 'Group summary', 'Groups with a summary', None), ('Species', 'Group picture', 'Groups with a picture', 'Group pictures with a credit'),
    ('Species', 'Other nodes: picture (soil, sun, water...)', 'Node pictures (soil, sun, water, climate...)', 'Node pictures with a credit'), ('Species', 'Other nodes: summary', 'Other rows with a summary', None),
    ('Journeys', 'Pictures', 'Journey pictures', 'Journey pictures with a credit'), ('Journeys', 'Source', None, 'Journeys with a source'),
]

def field_tables(stats, missing=None, kinds=None):
    """{'main': {'Places': [...], 'Species': [...], 'Journeys': [...]}, 'pilot': {...}}: a line is {field, count, complete: [have, of] or None, sourced: [have, of] or None}; None is a dash (not measured, or no such record). Main and pilot are separate tables with the same lines (owner, 22 Dec)."""
    out = {}
    for st in ('main', 'pilot'):
        pil = st == 'pilot'; cur = {x['label']: x for x in stats if (x.get('stage') == 'pilot') == pil}
        def get(lab):
            x = cur.get(lab); return [x['value'], x['of']] if x and x.get('of') else None
        tabs = {'Places': [], 'Species': [], 'Journeys': []}
        for t, name, c, sr in MAIN_FIELDS:
            cc, ss = get(c) if c else None, get(sr) if sr else None
            kd = {'Places': 'Places', 'Journeys': 'Journeys'}.get(t) or ('Groups' if name.startswith('Group') else 'Other nodes (soil, sun, water...)' if name.startswith('Other nodes') else 'Species')
            n = (cc or ss)[1] if (cc or ss) else 0
            cc, ss = [[min(x[0], n), n] for x in (cc,)][0] if cc else None, [[min(x[0], n), n] for x in (ss,)][0] if ss else None   # every share is out of the Count column (owner, 22 Dec); a source count that also covers the group rows is cut to it
            if pil and ss and sr and sr.endswith('with a credit') and cc: ss = [min(ss[0], cc[0]), n]   # a credit is counted against the pictures that exist
            if cc or ss: tabs[t].append({'field': name, 'kind': kd, 'count': (cc or ss)[1], 'complete': cc, 'sourced': ss})
        gb, el = get('with a record'), get('Eating links with their evidence')
        if gb: tabs['Places'].append({'field': 'Species listed in places (with a record)', 'kind': 'Species in places', 'count': gb[1], 'complete': None, 'sourced': gb})
        if el: tabs['Places'].append({'field': 'Eating links (with their evidence)', 'kind': 'Eating links', 'count': el[1], 'complete': None, 'sourced': el})
        if pil:
            rd = cur.get('Places ready for main')
            if rd and rd.get('of'): tabs['Places'].append({'field': 'Ready for main (every rule met)', 'kind': 'Places', 'count': rd['of'], 'complete': [rd['value'], rd['of']], 'sourced': None})
        out[st] = tabs
    return out

def pilot_kinds(stats, missing, problems):
    """The same table as `by_kind`, for pilot (owner, 22 Dec): kind, count, complete, sourced (where measured), fields and problems. For pilot, "complete" is the share that already meets what main needs; a dash means that is not measured for pilot yet."""
    pil = {x['label']: x for x in stats if x.get('stage') == 'pilot'}
    short = {m['what']: m['count'] for m in missing if m.get('stage') == 'pilot'}
    npil = pil.get('Places in pilot', {}).get('value', 0)
    f = []
    def add(label, have, of, col='complete'):
        if of: f.append({'label': label, 'have': have, 'of': of, 'col': col})
    for lab, key in (('Place outlines', 'Place outlines'), ('Place stories', 'Place stories')):
        if key in pil and pil[key].get('of'): add(lab, pil[key]['value'], pil[key]['of'])
    for lab, what in (('Place pictures', 'Places short of a picture for main'), ('Places with enough species for main', 'Places short of species for main'), ('Places with enough plants for main', 'Places short of plants for main'), ('Places with enough eating links for main', 'Places short of eating links for main')):
        if what in short: add(lab, npil - short[what], npil)
    if 'Places ready for main' in pil: add('Places ready for main (every rule met)', pil['Places ready for main']['value'], pil['Places ready for main']['of'])
    sp = pil.get('Pilot rows that already meet every main rule'); spf = [{'label': 'Rows that already meet every main rule', 'have': sp['value'], 'of': sp['of'], 'col': 'complete'}] if sp else []
    npic = pil.get('Node pictures (soil, sun, water, climate...)'); onf = [{'label': 'Node pictures (soil, sun, water, climate...)', 'have': npic['value'], 'of': npic['of'], 'col': 'complete'}] if npic and npic.get('of') else []
    def row(kind, count, fields):
        sh = lambda col: [sum(x['have'] for x in fields if x['col'] == col), sum(x['of'] for x in fields if x['col'] == col)]
        pr = [{'what': p['what'], 'count': p['count']} for p in problems if p.get('stage') == 'pilot' and p['count'] > 0 and PROBLEM_KIND.get(p['what'], 'Species') == kind]
        gaps = [x for x in fields if x['have'] < x['of']]; weakest = min(gaps, key=lambda x: x['have'] / x['of']) if gaps else None
        return {'kind': kind, 'count': count, 'complete': sh('complete'), 'sourced': sh('sourced'), 'fields': sorted(fields, key=lambda x: x['have'] / x['of']), 'weakest': {'label': weakest['label'], 'have': weakest['have'], 'of': weakest['of']} if weakest else None, 'problems': pr}
    jf = [{'label': lab, 'have': pil[lab]['value'], 'of': pil[lab]['of'], 'col': col} for lab, col in (('Journey pictures', 'complete'), ('Journeys with a source', 'sourced')) if pil.get(lab, {}).get('of')]
    out = [row('Places', npil, f), row('Species and groups', sp['of'] if sp else 0, spf), row('Other nodes (soil, sun, water...)', npic['of'] if npic else 0, onf)]
    if 'Journeys' in pil: out.append(row('Journeys', pil['Journeys']['value'], jf))
    return out

def payload(root=ROOT):
    _TABLE.clear()
    nodes, rows, dups, S = data_audit.audit(root)
    import species as _s; _pl = {k for k, r in _table(root).items() if r.get('stage') == 'pilot'}
    main_rows = [r for r in rows if r['id'] not in _pl]   # the audit tables below describe main only; pilot rows are counted in the pilot section (owner, 12 Dec)
    _st = {}
    for f in os.listdir(os.path.join(root, 'data', 'places')):
        if f.endswith('.json') and f not in data_audit.SKIP:
            try: _st[f[:-5]] = json.load(open(os.path.join(root, 'data', 'places', f), encoding='utf-8')).get('stage')
            except (OSError, ValueError): pass
    main_nodes_l = [n for n in nodes if _st.get(n['place']) != 'pilot']
    import datetime, subprocess
    try: sha = subprocess.run(['git', '-C', root, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception: sha = ''
    _ff = fixfirst(root, S, rows, nodes); _bk = by_kind(_ff['stats'], _ff['problems']); _tb = field_tables(_ff['stats'], _ff['missing']); _pk = [k for k in by_kind(_ff['stats'], _ff['problems'], 'pilot') if k['complete'][1] or k['sourced'][1]]
    return {
        'builtAt': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), 'commit': sha,
        'fixfirst': _ff,
        'bykind': _bk,
        'tables': _tb,
        'pilotkinds': _pk,
        'web': web(root, rows),
        'identity': identity(root, rows),
        'totals': [{'metric': 'Main rows', 'value': len(main_rows)}, {'metric': 'Nodes of main places', 'value': len(main_nodes_l)},
                   {'metric': 'Main nodes with own name or page', 'value': sum(1 for n in main_nodes_l if n['node_name'] or n['node_page'])}, {'metric': 'Main nodes on a missing row', 'value': sum(1 for n in main_nodes_l if n['row_kind'] == 'MISSING ROW')}],
        'accepted': accepted_list(root, rows),
        'rules': rules(root),
        'sources': sources(),
        'flags': [{'flag': k, 'meaning': S['flag_meaning'][k], 'rows': sum(r[k] for r in main_rows)} for k in FLAGS],
        'outcomes': [{'outcome': k, 'nodes': v} for k, v in collections.Counter(n['outcome'] or 'no override' for n in main_nodes_l).items() if k != 'no override'],
        'dups': dups,
        'overrides': [{k: n[k] for k in ('place', 'node', 'sp', 'node_name', 'node_page', 'row_name', 'row_page', 'row_kind', 'outcome', 'target_row')} for n in main_nodes_l if n['outcome']],
        'rows': [{'id': r['id'], 'kind': r['kind'], 'name': r['name'], 'page': r['page'], 'nodes': r['nodes'], 'places': r['places'], 'flags': ' '.join(f for f in FLAGS if r[f])} for r in main_rows if any(r[f] for f in FLAGS)],
    }

def write(dest, root=ROOT):
    """Write dest/status/index.html and dest/status/audit.json; return the two relative paths."""
    out = os.path.join(dest, 'status'); os.makedirs(out, exist_ok=True)
    with open(os.path.join(root, 'src', 'status', 'index.html'), encoding='utf-8') as h: html = h.read()
    with open(os.path.join(out, 'index.html'), 'w', encoding='utf-8') as h: h.write(html)
    with open(os.path.join(root, 'src', 'status', 'audit.html'), encoding='utf-8') as h: audit = h.read()
    with open(os.path.join(out, 'audit.html'), 'w', encoding='utf-8') as h: h.write(audit)
    with open(os.path.join(out, 'audit.json'), 'w', encoding='utf-8') as h: json.dump(payload(root), h, ensure_ascii=False, separators=(',', ':'))
    return ['status/index.html', 'status/audit.html', 'status/audit.json']

if __name__ == '__main__':
    dest = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'dist', 'status-preview'); print(write(dest), dest)
