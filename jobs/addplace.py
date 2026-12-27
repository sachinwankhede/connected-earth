#!/usr/bin/env python3
"""addplace.py: add places through the place writer (lib/places.py, docs/ADD-PLACE.md, #1214). Run from the repository root.

Usage: addplace.py --candidates '[{"name": "Moraine Hills State Park", "state": "IL", "lat": 42.3, "lon": -88.2, "kind": "Lakes & wetlands", "radius": 6, "prefix": "il"}, ...]' | --file c.json  [--dry] [--out result.json]

A candidate is a place and nothing about its species. Identity runs first (a duplicate stops the candidate before any download). For each new candidate `gather` runs every step and records it:
  web      the species recorded near the point (GBIF) and who eats whom (GloBI), built by jobs/draft.py and jobs/autogen.py in a scratch folder, with common names (jobs/names.py)
  species  every node's organism is the row of the master list (by Latin name or name); a node whose species has no row is LEFT OUT (add the species with data-addspecies first, then run again); the place keeps
           only the nodes that have a row and must still have at least contracts.PLACE_PILOT_MIN_NODES of them (a new place is pilot)
  article  the place's own Wikipedia article (jobs/wikinames.py: the title must name a park, lie within 25 km and be close to the name); no article, no place
  outline  the boundary (jobs/bounds.py, PAD-US)
  picture  a licensed place picture (jobs/placepictures.py sources, lib/place_sources.py), looked for in a scratch folder
  story    the story and why-it-matters, written by the model from the research text (jobs/research.py build) and read by a second model (jobs/ai_task.py Judge); refused when rejected or flagged; the research hash goes to data/place_inputs.json. Needs GEMINI_API_KEY; a dry run makes no call.
The writer refuses the candidate unless every required step was found, and writes nothing then (the refusal and every step go to data/ledger/place.json). When all passed, commit() writes the picture, the
outline and its record and the order entry, and the writer writes the place file last. Nothing is written in a dry run. After a live run the workflow runs `pack` (food-web records) and the validator.
Exit 0 when at least one place was added (or a dry run found nothing wrong), 1 when every candidate was refused or the input is wrong."""
import argparse, datetime, json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import contracts, places as PL, creation_ledger, species

STATES = {}


def parse(text):
    items = json.loads(text)
    if not isinstance(items, list) or not items: raise ValueError('give a non-empty JSON list of candidates')
    for c in items:
        if not isinstance(c, dict) or not c.get('name') or c.get('lat') is None or c.get('lon') is None or not (c.get('state') or c.get('country')) or not str(c.get('pinsrc') or '').strip(): raise ValueError('each candidate needs name, lat, lon, pinsrc (where the point came from) and a state (two letters, US) or a country (English name, as in data/geo/geo.json): %r' % (c,))
    return items


def state_name(code):
    if not STATES:
        import state; STATES.update(state.STATES)
    return STATES.get(str(code).upper())


def where_of(cand):
    """The full name of where the candidate is: a US state's name (candidate `state`), or the country's name (candidate `country`, an English name known to data/geo/geo.json; #1286). None when unknown."""
    if cand.get('state'): return state_name(cand['state'])
    import geoids
    name = str(cand.get('country') or '').strip(); cid = geoids.country_id(name)
    return geoids.country_name(cid) if str(cid).isdigit() else None


def run(cmd, env, cwd=ROOT):
    r = subprocess.run(cmd, cwd=cwd, env=dict(os.environ, **env), capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)[-400:]


FEDERAL = re.compile(r'\bNational (Forest|Grassland|Monument|Wildlife Refuge|Seashore|Lakeshore|Recreation Area|Preserve|Historic\w*)')


def level_for(name, us):
    """The place's `level`, as the places on file have it: a national park and any place outside the US has none (None), another US federal site is 'national', the rest of the US
    (state and smaller places) is 'local', which the app loads on demand and no journey stops at (#406)."""
    if not us or re.search(r'\bNational Park', name or ''): return None
    return 'national' if FEDERAL.search(name or '') else 'local'


def early_outline(cand, us):
    """The park outline looked up from the candidate's own name and point, before the species are drawn (rule 1, #1326: sightings inside the outline and up to 2 km around it), or None
    (the web then uses the circle and its notes say so). The same lookups as the outline step below; a failure is not an error here."""
    stub = dict(name=cand['name'], short=cand['name'][:20], lat=cand['lat'], lon=cand['lon'])
    if level_for(cand['name'], us): stub['level'] = level_for(cand['name'], us)
    try:
        if us:
            import bounds
            o = bounds.outline_for(dict(stub, states=[cand.get('state')]))
            rings = o[1] if o else None
        else:
            import bounds_more
            rings = bounds_more.outline_for(dict(stub, country=cand.get('country')))[0]
        import outline_check
        return None if not rings or outline_check.too_far(cand['lon'], cand['lat'], rings) else rings
    except Exception: return None


def build_web(cand, pid, full, work, outline=None):
    """The generated place (jobs/autogen.py output) for one candidate, or (None, why)."""
    park = dict(id=pid, name=cand['name'], short=cand['name'][:20], kind=cand.get('kind') or 'Forest', lat=cand['lat'], lon=cand['lon'], radius=cand.get('radius', 6.0))
    if outline: park['outline'] = outline
    if cand.get('state'): park['states'] = [full]
    else: park['country'] = full; park['region'] = cand.get('region') or ''
    os.makedirs(os.path.join(work, 'out'), exist_ok=True); json.dump([park], open(os.path.join(work, 'parks.json'), 'w')); env = {'WORK': work}
    for cmd in (['python3', 'jobs/draft.py', 'all'], ['python3', 'jobs/autogen.py'], ['python3', 'jobs/names.py', '--from-data', os.path.join(work, 'out')], ['python3', 'jobs/autogen.py']):
        rc, tail = run(cmd, env)
        if rc: return None, '%s failed: %s' % (' '.join(cmd[1:3]), tail.strip().replace('\n', ' ')[-200:])
    f = os.path.join(work, 'out', pid + '.json')
    if not os.path.exists(f):
        try: why = [r.get('skipped') for r in json.load(open(os.path.join(work, 'report.json'))) if r.get('id') == pid][0]
        except Exception: why = 'no food web was built'
        return None, why or 'no food web was built'
    return json.load(open(f)), None


def resolve_nodes(place, tab):
    """Point every node at its row (by Latin name, or by name for a resource); a node with no row is left out with its links. Returns (nodes, raw, ev, left_out names)."""
    byname = {species.name_key(r): r for r in tab.values()}; slim = []; out = []; gone = set()
    for n in place['nodes']:
        row = byname.get((n.get('latin') or n['name']).lower())
        if not row: out.append(n.get('latin') or n['name']); gone.add(n['id']); continue
        s = {'id': n['id'], 'sp': row['sid'], 'xh': n['xh']}
        if n.get('desc') and n['desc'] != row.get('desc'): s['desc'] = n['desc']
        slim.append(s)
    raw = [r for r in place['raw'] if r[0] not in gone and r[1] not in gone]
    slim, raw, ev = without(slim, raw, place.get('ev', {}), gone)
    return slim, raw, ev, out


def without(nodes, raw, ev, gone):
    """(nodes, raw, ev) without the node ids `gone`, their links, and any node left with no link (sunlight and rainfall when no plant stays; build/validate.py refuses such a node)."""
    gone = set(gone)
    raw = [r for r in raw if r[0] not in gone and r[1] not in gone]
    used = {x for r in raw for x in r[:2]}
    gone |= {n['id'] for n in nodes if n['id'] not in used}
    nodes = [n for n in nodes if n['id'] not in gone]
    raw = [r for r in raw if r[0] not in gone and r[1] not in gone]
    return nodes, raw, {k: v for k, v in ev.items() if not (set(k.split('>')) & gone)}


def keep_recorded(place, rings, root, evidence=None):
    """Leave out the species with no GBIF record inside the outline (#2343: the main list needs a record for every species). Changes `place`; -> ({species row: record}, [Latin names left out]). A lookup that failed leaves the species in."""
    if evidence is None:
        import regenerate
        evidence = regenerate.gbif_evidence
    found, none = evidence(place, rings, root)
    if none:
        tab = species.table(root); names = set(none)
        gone = {n['id'] for n in place['nodes'] if (tab.get(n['sp']) or {}).get('latin') in names}
        place['nodes'], place['raw'], place['ev'] = without(place['nodes'], place['raw'], place.get('ev', {}), gone)
        if (place.get('tip') or {}).get('id') not in {n['id'] for n in place['nodes']}: place.pop('tip', None)
    return found, none


def article_step(place, full, wiki=None):
    import wikinames, wm
    wikinames.wm = wm
    if wiki: return wikinames.explicit(wiki, full, place['lat'], place['lon'])
    pg, note = wikinames.choose(place['name'], full, place['lat'], place['lon'], wikinames.lookup(place['name'], full))
    if not pg: return None, note
    return pg, note


def cite_article(place, page, today, rev=None):
    """Point the draft's Wikipedia source at the article that was found, with the day it was read and its revision (#1662). The draft marks that entry `unknown`: it was built from the name alone, before any page was read."""
    import wikinames
    for s in place.get('sources', []):
        if not s.get('title', '').startswith('Wikipedia:'): continue
        s.update(title='Wikipedia: ' + wikinames.base(page), url=wikinames.wurl(page), at=today)
        if rev: s['rev'] = rev
        else: s.pop('rev', None)


def put_picture(w, pid, entry, jpg):
    """Store the picture and, when there is one, its larger copy, in one commit."""
    entry = dict(entry); big = entry.pop('large', None)
    w.put(pid, entry, jpg)
    if big: w.put_large(pid, big)
    w.commit()


def picture_step(place, scratch):
    """Look for a licensed picture in a scratch folder; returns (entry, jpg bytes, why). The larger copy is made at the same time and travels in entry['large'] (WebP bytes; owner 25 Dec: every size at once, #2353)."""
    import place_photos as pp, placepictures as pic
    w = pp.PlacePhotos(scratch)
    unit = dict(id=place['id'], title=place['imgwiki'], name=place['name'], short=place.get('short') or '', lat=place['lat'], lon=place['lon'], place=place.get('place') or '', region=place.get('place') or '', country='')
    pic.acquire(w, [unit], dry=False, large=pic.make_large, log=lambda *a, **k: None)
    if not w.has(place['id']): return None, None, 'no source had a licensed picture with a named author'
    entry = w.pics[place['id']]
    lg = os.path.join(scratch, 'photos', 'places-lg', place['id'] + '.webp')
    big = open(lg, 'rb').read() if os.path.exists(lg) else None
    return dict(entry, large=big) if big else entry, open(os.path.join(scratch, 'photos', 'places', entry['f']), 'rb').read(), None


MAX_LIVE = 25   # a live run adds at most this many places (a batch the owner can read in one sitting; also the cap on Gemini calls: two per place, 15 s apart)


def story_step(place, tab, key, dry, pid, log=lambda *a: None):
    """The story and why-it-matters: written by the model from the research text, then read by a second model against the same text (the stories and judge tasks of jobs/ai_task.py).
    Returns (entry or None, research text, step). A draft the checks reject or the judge flags is refused; nothing is edited by hand. A dry run makes no call (result 'dry')."""
    if dry: return None, None, {'result': 'dry', 'detail': 'dry run: no story is written (no Gemini call)'}
    if not key: return None, None, {'result': 'missing', 'detail': 'GEMINI_API_KEY is not set'}
    import research, llm, ai_task, gemini_stories as g
    import copy
    text = research.build(species.join(copy.deepcopy(place), tab), pid)   # join assigns the joined nodes back onto the dict it is given; the place being added must keep its slim nodes
    art = g.article_read(text)
    if not art: return None, text, {'result': 'missing', 'detail': 'no Wikipedia article was read for this place: no story is written'}
    where = place.get('place') or ', '.join(place.get('states') or []) or ''
    prov = llm.get('gemini')
    r = llm.complete(prov, llm.chain_for(prov, ','.join(g.MODELS)), g.SYSTEM, 'PLACE: %s (%s; %s)\n\nSOURCE TEXT:\n%s' % (place['name'], where, place.get('kind') or '', text[:g.RESEARCH_CHARS]), g.SCHEMA, key, 0.2, g.MAX_OUT, log=log)
    if 'error' in r: return None, text, {'result': 'missing', 'detail': 'the writer model gave no draft: %s' % r['error']}
    why = g.check(r['answer'], text)
    if why: return None, text, {'result': 'missing', 'detail': 'draft rejected by the checks: %s' % why}
    story, matters = r['answer']['story'].strip(), r['answer']['matters'].strip()
    j = ai_task.Judge(); j.texts = {}
    jr = llm.complete(prov, llm.chain_for(prov, ','.join(j.models)), j.system, 'PLACE: %s\n\nSTORY: %s\n\nWHY IT MATTERS: %s\n\nSOURCE TEXT:\n%s' % (place['name'], story, matters, text[:30000]), j.schema, key, 0, j.max_out, log=log)
    if 'error' in jr: return None, text, {'result': 'missing', 'detail': 'the judge model gave no verdict: %s' % jr['error']}
    flag = j.check(jr['answer'], text, None)
    if flag: return None, text, {'result': 'missing', 'detail': 'the judge flagged the draft: %s | story: %s | why: %s' % (flag, story, matters)}
    return {'story': story, 'matters': matters, 'writer': r['model'], 'judge': jr['model'], 'title': art[0]}, text, {'result': 'found', 'detail': 'story by %s, passed by %s | story: %s | why: %s' % (r['model'], jr['model'], story, matters)}   # the text goes into the pull request body for the spot check


def gather_for(root, key='', dry=False):
    tab = species.table(root)

    def gather(cand, pid):
        full = where_of(cand); steps = {}; us = bool(cand.get('state'))
        skip = lambda *names: steps.update({n: {'result': 'skipped', 'detail': 'an earlier step failed'} for n in names})
        if not full:
            steps['web'] = {'result': 'missing', 'detail': 'unknown %s %r' % ('state' if us else 'country', cand.get('state') or cand.get('country'))}; skip('species', 'article', 'outline', 'picture'); return steps, None, lambda: None
        scratch = tempfile.mkdtemp(prefix='addplace-')
        try:
            place, why = build_web(cand, pid, full, scratch, early_outline(cand, us))
            if not place: steps['web'] = {'result': 'missing', 'detail': why}; skip('species', 'article', 'outline', 'picture'); return steps, None, lambda: None
            steps['web'] = {'result': 'found', 'detail': '%d nodes built' % len(place['nodes'])}
            nodes, raw, ev, out = resolve_nodes(place, tab)
            steps['species'] = {'result': 'found' if len(nodes) >= contracts.PLACE_PILOT_MIN_NODES else 'missing', 'detail': '%d nodes have a row; left out (no row, add with data-addspecies): %s' % (len(nodes), ', '.join(out) or 'none')}
            place.update(nodes=nodes, raw=raw, ev=ev, park=True, stage='pilot'); place.pop('level', None)
            if level_for(cand['name'], us): place['level'] = level_for(cand['name'], us)
            for x in place.get('sources', []): x.setdefault('at', datetime.date.today().isoformat())   # the day the page was read (#1662)
            if (place.get('tip') or {}).get('id') not in {n.get('id') for n in nodes}: place.pop('tip', None)   # the opening tip names a node; one left out for want of a row takes the tip with it (the tip is optional, build/validate.py)
            pg, note = article_step(place, full, cand.get('wiki'))
            if pg:
                import wikinames
                title = wikinames.base(pg['title']); place['name'] = title; place['short'] = wikinames.short(title); place['imgwiki'] = title
                import speciessource, wm
                cite_article(place, pg['title'], datetime.date.today().isoformat(), speciessource.revision_of(wm.get, pg['title']))
                steps['article'] = {'result': 'found', 'detail': pg['title']}
            else: steps['article'] = {'result': 'missing', 'detail': note}; skip('outline', 'picture'); return steps, place, lambda: None
            osrc = None; opage = None
            if us:
                import bounds
                try: o = bounds.outline_for(place)
                except Exception as ex: o = None; why = str(ex)[:120]
                osrc = 'padus'; nowhy = 'no PAD-US unit matches the name' if o is None else why
            else:
                import bounds_more
                try:
                    packed, osrc, opage = bounds_more.outline_for(place); o = (place['name'], packed) if packed else None
                except Exception as ex: o = None; nowhy = str(ex)[:120]
                else: nowhy = 'no boundary on Wikidata or OpenStreetMap matches the name near the point'
            import outline_check
            if o and outline_check.too_far(place['lon'], place['lat'], o[1]): o = None; nowhy = 'the boundary found lies more than %d km from the map point' % outline_check.FAR_KM
            steps['outline'] = {'result': 'found', 'detail': '%s, %d rings (%s)' % (o[0], len(o[1]), osrc)} if o else {'result': 'missing', 'detail': nowhy}
            area = {}
            if o:
                try:
                    place['id'] = pid
                    area, none = keep_recorded(place, o[1], root)
                except Exception as ex: print('area records not checked for %s: %s' % (pid, str(ex)[:120]), file=sys.stderr)
                else:
                    if none: steps['species'] = {'result': 'found' if len(place['nodes']) >= contracts.PLACE_PILOT_MIN_NODES else 'missing', 'detail': steps['species']['detail'] + '; no record inside the outline: ' + ', '.join(none)}
            entry, jpg, pwhy = picture_step(place, scratch)
            steps['picture'] = {'result': 'found', 'detail': '%s | %s' % (entry.get('l', ''), entry.get('a', ''))} if entry else {'result': 'missing', 'detail': pwhy}
            if all(steps[k]['result'] == 'found' for k in ('species', 'article', 'outline', 'picture')): sty, rtext, steps['story'] = story_step(place, tab, key, dry, pid)
            else: sty, rtext = None, None; steps['story'] = {'result': 'skipped', 'detail': 'an earlier step failed (no paid call is made for a place that is refused anyway)'}
            if sty: place.update(story=sty['story'], matters=sty['matters'])
            held = {'area': area, 'entry': entry, 'jpg': jpg, 'outline': o, 'story_by': (sty['writer'], sty['judge']) if sty else None, 'story_title': sty.get('title') if sty else None, 'osrc': osrc, 'opage': opage}

            def commit():
                import place_photos as pp, outline_records as orc, journeydata
                if held['entry']:
                    put_picture(pp.PlacePhotos(root), pid, held['entry'], held['jpg'])
                if held['outline']:
                    f = os.path.join(root, 'data', 'outlines', pid + '.json'); os.makedirs(os.path.dirname(f), exist_ok=True)
                    json.dump(dict({'n': held['outline'][0], 'r': held['outline'][1]}, **({} if held['osrc'] == 'padus' else {'s': held['osrc']})), open(f, 'w'), separators=(',', ':'), ensure_ascii=False)
                    rec = orc.OutlineRecords(root); rec.record(pid, held['osrc'], page=orc.padus_page(held['outline'][0]) if held['osrc'] == 'padus' else held['opage'], inputs=orc.outline_inputs(place)); rec.commit()
                if held['story_by']:
                    import place_inputs; pi = place_inputs.PlaceInputs(root); pi.set_story(pid, *held['story_by'], title=held.get('story_title') or place.get('imgwiki')); pi.commit()   # which models wrote and passed the story; the research text is not kept (#1301)
                if held['area']:
                    import place_inputs; pi = place_inputs.PlaceInputs(root); pi.add_area(pid, held['area']); pi.commit()
                journeydata.add_segment(root, [pid], 'addplace')
            return steps, place, commit
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
    return gather


def run_all(root, items, dry=False, gather=None, key=None):
    w = PL.Places(root); ledger = creation_ledger.Ledger('place', root); gather = gather or gather_for(root, os.environ.get('GEMINI_API_KEY', '') if key is None else key, dry)
    return [w.ensure(dict(c, wiki=c.get('wiki'), prefix=c.get('prefix', str(c['state']).lower() if c.get('state') else 'x')), gather, ledger, dry=dry) for c in items]


def promote_added(root, res, run=None, budget=None):
    """Right after a live add, the places just added get the regenerate run: it gathers what they lack and moves to main those that meet every rule; the rest stay pilot (owner 25 Dec).
    One result per added place, or a note: a failure here never loses the add."""
    ids = [r['id'] for r in res if r.get('status') == 'added' and r.get('id')]
    if not ids: return []
    try:
        if run is None:
            import regenerate, runbudget
            run = regenerate.run; budget = budget or runbudget.Budget(90)
        return run(root, ids, budget=budget)
    except Exception as ex:
        return [{'id': '|'.join(ids), 'status': 'not checked', 'reason': 'the main check failed, run data-regenerateplaces on these: %s' % str(ex)[:200]}]


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--candidates'); ap.add_argument('--file'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out')
    a = ap.parse_args(argv)
    try: items = parse(open(a.file).read() if a.file else a.candidates or '')
    except ValueError as ex: print('input error: %s' % ex); return 1
    if not a.dry and len(items) > MAX_LIVE: print('input error: a live run adds at most %d places (got %d)' % (MAX_LIVE, len(items))); return 1
    res = run_all('.', items, a.dry)
    for r in res: print(json.dumps(r, ensure_ascii=False))
    if not a.dry:
        checked = promote_added('.', res)
        for r in checked: print(json.dumps(r, ensure_ascii=False))
        if checked: print('moved to main: %s' % (', '.join(r['id'] for r in checked if r.get('promoted')) or 'none'))
    n = {}; [n.__setitem__(r['status'], n.get(r['status'], 0) + 1) for r in res]
    print('summary: %s%s' % (', '.join('%d %s' % (v, k) for k, v in sorted(n.items())), ' (dry run: nothing written)' if a.dry else ''))
    refused = {}; [refused.__setitem__(r['reason'], refused.get(r['reason'], 0) + 1) for r in res if r['status'] == 'refused']
    if refused: print('refused by reason: %s' % ', '.join('%s %d' % kv for kv in sorted(refused.items())))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 1 if n.get('refused', 0) == len(res) else 0


if __name__ == '__main__': sys.exit(main())
