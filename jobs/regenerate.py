#!/usr/bin/env python3
"""regenerate.py: look for new data for places that already exist and make them better (#1326; owner 6 Dec: "regenerate .. looks for new data for existing place and makes it better, follows all rules"). One operation of the place writer (lib/places.py): `merge` is the pure step, the web is built by jobs/addplace.py `build_web` with today's rules (species from the outline plus 2 km, GloBI and Wikipedia links).
For a place that misses a P7 floor, the species recorded in its area (jobs/draft.py: outline plus 2 km, else the circle) and who eats whom (GloBI, Wikipedia `w`) are built in a scratch folder like a new place. `merge` then adds only what the place does not have: an eating link with evidence between two species it has, and a species with a row of the master list and at least one eating link that carries evidence, with that link and its evidence, and for a plant the link from the sun. Nothing without a source, nothing removed, no node left without a link; the writer refuses the result if admission gets worse.
Shared steps (owner 9 Dec, #1456: regenerate reuses, never copies): the search shape is `search_shape` (over jobs/draft.py), a species in a shape is `gbif_record`, the list of a place's species is `lib/place_inputs.species_of`; a new mode calls these.
Usage: regenerate.py --ids "madagascar|labigcypress" (`id:km` gives a search radius for a place with no outline; `id:base` adds the sunlight, rainfall and soil nodes a place lacks (#1544); `id:check` reports the species of a place with no sighting inside its outline plus 2 km (Rule 1, nothing written); `id:auto` takes it from the place's area on Wikidata, 6 km when none is on record, none when over 50 km) [--dry] [--out result.json]   (run from the repository root)"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def merge(place, gen, rows, cap=34):
    """(nodes, raw, ev, added ids): `place` plus what `gen` (a generated place) has that `place` lacks. `rows` maps a lower-case Latin or common name to a species sid. `place` is not changed.
    A generated node is the place's own node when it names the same species, else a candidate; a candidate is added only when an eating link with evidence ties it to the web, with the sun and decomposer links it brings.
    An eating link with evidence between two species the place already has is added too."""
    local = {n['sp']: n['id'] for n in place['nodes']}; ids = set(local.values()); cand = {}; gmap = {}
    for n in gen['nodes']:
        sid = rows.get((n.get('latin') or n['name']).lower())
        if not sid: continue
        if sid in local: gmap[n['id']] = local[sid]; continue
        nid = n['id']; k = 2
        while nid in ids: nid = '%s%d' % (n['id'], k); k += 1
        ids.add(nid); cand[n['id']] = {'id': nid, 'sp': sid, 'xh': n['xh']}; gmap[n['id']] = nid
    seen = {tuple(r[:2]) for r in place['raw']}; gev = gen.get('ev') or {}; eat = []; keep = set()
    for r in gen['raw']:
        a, b = r[0], r[1]
        if a not in gmap or b not in gmap or len(r) != 2 or '%s>%s' % (a, b) not in gev or (gmap[a], gmap[b]) in seen: continue
        eat.append(r); seen.add((gmap[a], gmap[b])); keep |= {x for x in (a, b) if x in cand}
    raw = [list(r) for r in place['raw']] + [[gmap[r[0]], gmap[r[1]]] for r in eat]
    ev = dict(place.get('ev') or {}); ev.update({'%s>%s' % (gmap[r[0]], gmap[r[1]]): gev['%s>%s' % (r[0], r[1])] for r in eat})
    for r in gen['raw']:   # the sun, rain, soil and decomposer links of a kept node; the other end joins when the place has no such node yet
        if len(r) == 3 and r[2] in ('r', 'd') and r[0] in gmap and r[1] in gmap and (r[0] in keep or r[1] in keep) and (gmap[r[0]], gmap[r[1]]) not in seen:
            keep |= {x for x in (r[0], r[1]) if x in cand}
            raw.append([gmap[r[0]], gmap[r[1]], r[2]]); seen.add((gmap[r[0]], gmap[r[1]]))
    nodes = [dict(n) for n in place['nodes']] + [cand[g] for g in cand if g in keep]
    have = sum(1 for n in place['nodes'] if not n.get('cat'))
    kept = [g['id'] for g in gen['nodes'] if g['id'] in cand and g['id'] in keep]
    if cap and have + len(kept) > cap:   # a place holds at most `cap` species (build/validate.py): take the first ones the builder ranked and merge again with only those
        room = max(0, cap - have); allow = set(kept[:room])
        slim = dict(gen, nodes=[n for n in gen['nodes'] if n['id'] in allow or n['id'] not in cand])
        return merge(place, slim, rows, cap=None)
    return nodes, raw, ev, sorted(cand[g]['id'] for g in cand if g in keep)


BASE = (('sunlight', 'sun', 0.12), ('rainfall', 'rain', 0.34), ('soil-and-nutrients', 'soil', 0.58))   # the same ids and positions `jobs/autogen.py` gives a generated place


def base_nodes(place, tab):
    """([nodes], [raw links]) that give `place` the base nodes it lacks, sunlight, rainfall, soil and nutrients (#1544, owner 12 Dec: regenerate adds nodes too): the abiotic inputs of every food web, valid for every place, so they need no source. Each is linked to every plant (a producer group such as phytoplankton takes them too) and to nothing else; a place with no plant gets none, since a node with no link breaks N3. A place that has a more specific soil (thin alpine soil) keeps it and gets no second one. The decomposer node is in every place, so it is not handled here."""
    have = [n.get('sp') or '' for n in place.get('nodes') or []]
    plants = [n['id'] for n in place['nodes'] if (tab.get(n.get('sp')) or {}).get('tl') == 1 and (tab.get(n.get('sp')) or {}).get('sk') in ('taxon', 'group')]
    if not plants: return [], []
    ids = {n['id'] for n in place['nodes']}; nodes = []; raw = []
    for sp, base, xh in BASE:
        if sp not in tab or sp in have or (sp == 'soil-and-nutrients' and any('soil' in h for h in have)): continue
        nid = base; k = 2
        while nid in ids: nid = '%s%d' % (base, k); k += 1
        ids.add(nid); nodes.append({'id': nid, 'sp': sp, 'xh': xh}); raw += [[nid, x, 'r'] for x in plants]
    return nodes, raw


def restore(place, held, tab, has_picture, found=frozenset()):
    """(changes, [node ids put back]) from a place's held record (data/held/<id>.json): the soil, water, climate and other resource rows (sk `resource`) that now have a picture go back with their links to nodes the place has (#1544, owner 23 Dec). A held species goes back the same way, with the links it was held with, when its sighting record has been found (`found`, species rows). A base node that took the old node's place, or the plain soil when a specific soil returns, gives way to it."""
    nodes = [dict(n) for n in place.get('nodes') or []]; raw = [list(r) for r in place.get('raw') or []]; ev = dict(place.get('ev') or {}); back = []
    plain = {sp for sp, _, _ in BASE}
    todo = list(held.get('nodes') or []); i = 0
    while i < len(todo):   # a species fed only by another held one waits until that one is back
        h = todo[i]; i += 1
        row = tab.get(h.get('sp')) or {}
        ready = has_picture(row) if row.get('sk') == 'resource' else h.get('sp') in found
        there = next((n['id'] for n in nodes if n.get('sp') == h['sp']), None)
        old = h['id']; ids = {n['id'] for n in nodes}
        if there is not None:   # the species is already back as a new node (the polar bear, Wrangel): its held links move to that node
            if row.get('sk') == 'resource': continue
            for r in held.get('raw') or []:
                if old not in r[:2]: continue
                k = [there if x == old else x for x in r[:2]]
                if k[0] in ids and k[1] in ids and k not in [x[:2] for x in raw]:
                    raw.append(k + r[2:]); v = (held.get('ev') or {}).get('%s>%s' % (r[0], r[1]))
                    if v: ev['%s>%s' % tuple(k)] = v
            back.append((old, there)); todo.remove(h); i = 0; continue
        if not ready: continue
        out = {n['id'] for n in nodes if n.get('sp') in plain and (n['id'] == old or (n['sp'] == 'soil-and-nutrients' and 'soil' in h['sp']))}
        nid = old; k = 2
        while nid in ids - out: nid = '%s%d' % (old, k); k += 1
        here = (ids - out) | {nid}
        moved = dict({m: t for m, t in back if m != t}, **{old: nid})
        links = [[moved.get(x, x) for x in r[:2]] + r[2:] for r in held.get('raw') or [] if old in r[:2]]
        links = [r for r in links if r[0] in here and r[1] in here]
        if not any(len(r) < 3 or r[2] != 'd' for r in links): continue   # nothing left that it feeds
        nodes = [n for n in nodes if n['id'] not in out] + [dict(h, id=nid)]
        raw = [r for r in raw if r[0] not in out and r[1] not in out]
        raw += [r for r in links if r[:2] not in [x[:2] for x in raw]]
        ev = {k2: v for k2, v in ev.items() if not out & set(k2.split('>'))}
        for k2, v in (held.get('ev') or {}).items():
            a, b = (moved.get(x, x) for x in k2.split('>'))
            if nid in (a, b) and a in here and b in here: ev['%s>%s' % (a, b)] = v
        back.append((old, nid)); todo.remove(h); i = 0
    if not back: return {}, []
    return {'nodes': nodes, 'raw': raw, 'ev': ev}, back


def restore_held(w, pid, tab, dry=False, has_picture=None, evidence=None):
    """Put back what `restore` finds for one place through the place writer, and take it off the held record. Returns the node ids put back."""
    f = os.path.join(w.root, 'data', 'held', pid + '.json')
    if not os.path.exists(f): return []
    held = json.load(open(f, encoding='utf-8'))
    if has_picture is None:
        import node_photos; pics = node_photos.NodePhotos(w.root)
        has_picture = lambda row: bool(row.get('wiki')) and pics.has(node_photos.node_id(row['wiki']))
    p = w.places[pid]; got = {}
    species_held = [h for h in held.get('nodes') or [] if (tab.get(h.get('sp')) or {}).get('sk') != 'resource']
    if species_held:   # they were held for want of a record: look again in the place's own area
        o = os.path.join(w.root, 'data', 'outlines', pid + '.json'); rings = json.load(open(o)).get('r') if os.path.exists(o) else None
        try: got = (evidence or gbif_evidence)(dict(p, nodes=species_held), rings, w.root, have={})[0]
        except Exception as ex: print('held species of %s not looked up: %s' % (pid, ex))
    changes, back = restore(p, held, tab, has_picture, frozenset(got))
    if not back: return []
    ids = {nid for old, nid in back}; area = {n['sp']: got[n['sp']] for n in changes['nodes'] if n['id'] in ids and n['sp'] in got}
    if w.update(pid, promote(w, p, changes), dry=dry, **({'area': area} if area else {}))['status'] != 'updated': return []
    if not dry:
        done = {old for old, _ in back}
        held['nodes'] = [n for n in held['nodes'] if n['id'] not in done]
        held['raw'] = [r for r in held['raw'] if not done & set(r[:2])]
        held['ev'] = {k: v for k, v in held['ev'].items() if not done & set(k.split('>'))}
        if held['nodes']:
            with open(f, 'w', encoding='utf-8') as fh: json.dump(held, fh, ensure_ascii=False, separators=(',', ':'))
        else: os.remove(f)
    return [nid for _, nid in back]


def usable(place, rows, tab, writer):
    """`rows` (name to sid) that may join this place. A main place cannot take a pilot row that is not ready for main: adding one made the writer refuse the whole place, with its new species and source days (#1662). The row is skipped instead; a pilot place takes any row."""
    if place.get('stage') == 'pilot' or writer is None: return rows
    return {k: sid for k, sid in rows.items() if (tab.get(sid) or {}).get('stage') != 'pilot' or not writer.main_problems(sid)}


def cd_links(place, tab, pairs):
    """([new raw links], {link key: evidence}) between nodes `place` already has that CarniDIET 1.0 backs (code `cd`, #1439; CarniDIET is not part of the generated web, so its links are found here). `tab` is the species table {sid: row}, `pairs` {consumer Latin name: {prey Latin names}} (lib/carnidiet.py, lower case). A link is [eaten id, eater id]; the evidence is [cd, eater Latin name, eaten Latin name] like GloBI's `g`: [cd, consumer, prey]. Only an animal eating something of a lower trophic level; the place writer still refuses an implausible link."""
    by = {}
    for n in place['nodes']:
        r = tab.get(n.get('sp')) or {}; lat = (r.get('latin') or '').strip().lower()
        if lat: by[lat] = (n['id'], r.get('tl') or 0, r.get('latin'))
    have = {tuple(r[:2]) for r in place['raw']}; raw = []; ev = {}
    for c, (cid, ctl, clat) in sorted(by.items()):
        if ctl < 2: continue
        for q in sorted(pairs.get(c, ())):
            if q not in by: continue
            pid, ptl, plat = by[q]
            if pid == cid or ptl >= ctl or (pid, cid) in have: continue
            raw.append([pid, cid]); have.add((pid, cid)); ev['%s>%s' % (pid, cid)] = ['cd', clat, plat]
    return raw, ev


def own_links(place, tab, eats):
    """([new raw links], {link key: evidence}) between species `place` already has, from what GloBI says each of its animals eats. The builder only asks about the species it picks afresh, a part of a big place, so these are asked here. `eats(latin)` -> names eaten, or None on a failed request. Same rules as the builder (lib/feeding.py); a link is [eaten id, eater id], its evidence [code, eater, eaten]."""
    import feeding, admission
    classes = {'Aves': 'Birds', 'Mammalia': 'Mammals', 'Amphibia': 'Amphibians', 'Insecta': 'Insects', 'Squamata': 'Reptiles', 'Testudines': 'Reptiles', 'Crocodylia': 'Reptiles', 'Reptilia': 'Reptiles'}
    nodes = []
    for n in place['nodes']:
        r = tab.get(n.get('sp')) or {}; lat = (r.get('latin') or '').strip(); t = r.get('tax') or {}
        if r.get('sk') != 'taxon' or len(lat.split()) < 2 or not r.get('tl') or not t: continue
        g = 'Plants' if t.get('kingdom') == 'Plantae' else classes.get(t.get('class')) or ('Fish' if t.get('phylum') == 'Chordata' else 'Other')
        nodes.append({'id': n['id'], 'latin': lat, 'tl': r['tl'], 'g': g, 'genus': lat.split()[0], 'family': t.get('family'), 'order': t.get('order'), 'tax': t})
    have = {tuple(r[:2]) for r in place['raw']}; fed = {r[1] for r in place['raw']}; eaters = {}
    for r in place['raw']: eaters[r[0]] = eaters.get(r[0], 0) + 1
    found = []
    for c in nodes:
        if c['tl'] < 2: continue
        names = {x.lower() for x in eats(c['latin']) or ()}
        for s in nodes:
            if s['id'] == c['id'] or s['tl'] >= c['tl'] or (s['id'], c['id']) in have or not feeding.plausible(c, s) or admission.implausible_link(s['tax'], c['tax']): continue
            lv = feeding.level(s, names)
            if lv: found.append((lv == 'gf', s['id'], c['id'], lv, c['latin'], s['latin']))
    raw = []; ev = {}
    for _, a, b, lv, eater, food in sorted(found):   # species and genus records first
        if eaters.get(a, 0) >= feeding.MAX_EATERS and b in fed: continue
        eaters[a] = eaters.get(a, 0) + 1; fed.add(b); link = [a, b]
        if (next(x for x in nodes if x['id'] == b)['family']) == 'Cathartidae': link.append('s')
        raw.append(link); ev['%s>%s' % (a, b)] = [lv, eater, food]
    return raw, ev


def scavenged(raw, nodes, tax):
    """`raw` with every eating link of an obligate scavenger marked `s` (D6, lib/contracts.py): the place writer refuses it otherwise, and the whole place with it (Comoe and Uzbekistan, 30 Dec)."""
    import contracts
    eats = {n['id'] for n in nodes if contracts.obligate_scavenger(tax.get(n.get('sp')))}
    return [list(r) + ['s'] if len(r) == 2 and r[1] in eats else r for r in raw]


def missing(place, gen, rows):
    """Species the generated web has, with an eating link that carries evidence to a species the place has, but no row in the master list: what `merge` has to skip (owner 6 Dec: add the species first, through the species writer, then regenerate again). [{latin, name}]: no level (the species writer, jobs/addspecies.py, works it out from the page and the order: lib/trophic.py)."""
    have = {n['sp'] for n in place['nodes']}; gev = gen.get('ev') or {}; names = {n['id']: n for n in gen['nodes']}
    sid = lambda n: rows.get((n.get('latin') or n['name']).lower())
    diet = {}   # eater -> the species it eats (a raw link is [eaten, eater])
    for r in gen['raw']:
        if len(r) == 2 and '%s>%s' % (r[0], r[1]) in gev: diet.setdefault(r[1], set()).add(r[0])
    out = {}
    for r in gen['raw']:
        if len(r) != 2 or '%s>%s' % (r[0], r[1]) not in gev: continue
        for x, y in ((r[0], r[1]), (r[1], r[0])):
            if x in names and y in names and not sid(names[x]) and sid(names[y]) in have and (names[x].get('latin') or names[x]['name']) and x not in out:
                n = names[x]   # no level: the species writer (jobs/addspecies.py, lib/trophic.py) works it out for every species, plants and animals alike (owner 8 Dec). An animal has no level from here: its links in this web are only the ones a record was found for, so having only plant links does not make it a plant-eater (7 Dec: a shrew, a tit-babbler and a bulbul were given 2); a person or a rule sets it
                out[x] = {'latin': n.get('latin') or n['name'], 'name': n['name']}
    return sorted(out.values(), key=lambda m: m['latin'])


MAX_LIVE = 300   # ids a live run accepts; a run stops at its time budget (`--minutes`) and lists the places it did not reach, so the limit is time, not a count (owner 11 Dec: "the limit should be what max possible"; a place takes about 50 seconds)


def where(p):
    """(candidate extras, full name of where the place is) for a stored place: a US state name, or the country's name; (None, None) when unknown."""
    import geoids
    if p.get('states'):
        full = geoids.state_name(str(p['states'][0]))
        return ({'state': full}, full) if full and full != str(p['states'][0]) else (None, None)
    name = geoids.country_name(str(p.get('country') or ''))
    return ({'country': name}, name) if name and not str(name).isdigit() else (None, None)


DEFAULT_KM = 6.0   # the search radius when a place has no outline and no area on record (the circle default of jobs/addplace.py)
AUTO_CAP_KM = 50.0   # a place whose equal-area circle is wider than this is not searched by a circle (owner 8 Dec: start with places of about 50 km radius or less)
UNIT_KM2 = {'Q712226': 1.0, 'Q35852': 0.01, 'Q25343': 1e-6}   # Wikidata units: square kilometre, hectare, square metre


def radius_from_area(area_km2, default=DEFAULT_KM, cap=AUTO_CAP_KM):
    """(km, why) for a place with no outline: the radius of the circle with the place's area (owner 8 Dec: decide the radius from the estimated area; a default when no area is on record). km is None for a place too large for a circle."""
    import math
    if not area_km2 or area_km2 <= 0: return default, 'no area on record: the default of %g km' % default
    r = max(1.0, round(math.sqrt(area_km2 / math.pi), 1))
    if r > cap: return None, 'area %g km2 gives a radius of %g km, over %g km: not searched by a circle' % (area_km2, r, cap)
    return r, 'area %g km2 gives a radius of %g km' % (area_km2, r)


def wikidata_area(p):
    """The area in km2 on the Wikidata item of a place's Wikipedia page (P2046), or None. Runs on GitHub (the sandbox cannot reach Wikidata)."""
    import json as _json, re, urllib.parse
    import bounds_more as bm
    qid, _ = bm.wikidata(p)
    if not qid: return None
    j = _json.loads(bm.get('https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=claims&ids=' + urllib.parse.quote(qid)))
    for c in ((j.get('entities') or {}).get(qid) or {}).get('claims', {}).get('P2046', []):
        v = (c.get('mainsnak') or {}).get('datavalue', {}).get('value') or {}
        unit = (v.get('unit') or '').rsplit('/', 1)[-1]
        if unit in UNIT_KM2:
            try: return float(v['amount']) * UNIT_KM2[unit]
            except (KeyError, ValueError): pass
    return None


def _recs(w):   # the place input records, read once per writer
    if not hasattr(w, '_srecs'):
        import place_inputs; w._srecs = place_inputs.PlaceInputs(w.root).recs
    return w._srecs


def promote(w, place, changes):
    """`_promoted`, and a place that moves to main takes the base nodes it lacks with it: main has none without them (N7, owner 23 Dec, Yellowstone)."""
    out = _promoted(w, place, changes)
    if out.get('stage') != 'main': return out
    full = dict(place, **out); bn, br = base_nodes(full, getattr(w, 'tab', {}))
    return dict(out, nodes=list(full['nodes']) + bn, raw=list(full.get('raw') or []) + br) if bn else out


def _promoted(w, place, changes):
    """`changes` plus `stage: main` when the place is pilot and, with the changes, has no missing data (the floors) and no bad data: the missing part is gathered, so it moves to main (owner 8 Dec 2026). The place writer checks it again."""
    if place.get('stage') != 'pilot': return changes
    full = dict(place, **changes)
    import admission
    if admission.unsourced(full, w.root, _recs(w)): return changes   # owner 22 Dec (#2122): no backfilling; a place stays in pilot until everything it shows is recorded with its source
    pil = {n['id'] for n in full.get('nodes') or [] if isinstance(n, dict) and (getattr(w, 'tab', {}).get(n.get('sp')) or {}).get('stage') == 'pilot'}
    if pil and (full.get('tip') or {}).get('id') not in pil:   # owner 12 Dec (#1443): a pilot place may move to main by skipping its pilot species (a row without its picture), with their links; the floors are then checked without them
        keep = {'nodes': [n for n in full['nodes'] if n['id'] not in pil], 'raw': [r for r in full.get('raw') or [] if r[0] not in pil and r[1] not in pil]}
        keep['ev'] = {k: v for k, v in (full.get('ev') or {}).items() if k.split('>')[0] not in pil and k.split('>')[-1] not in pil}
        if not w.admission(dict(full, **keep, stage='main')): return dict(changes, **keep, stage='main')
    if w.admission(dict(full, stage='main')): return changes
    return dict(changes, stage='main')


def species_keys_in_area(wkt, getj=None, limit=2000):
    """(set of GBIF speciesKey recorded inside `wkt`, truncated?) from one facet query."""
    import urllib.parse, json as _json
    getj = getj or _gbif_json
    import licences
    d = getj('https://api.gbif.org/v1/occurrence/search?limit=0&hasCoordinate=true&occurrenceStatus=PRESENT%s&geometry=%s&facet=speciesKey&facetLimit=%d' % (licences.gbif_query(), urllib.parse.quote(wkt), limit))
    counts = (((d or {}).get('facets') or [{}])[0]).get('counts', [])
    return {int(c['name']) for c in counts}, len(counts) >= limit, d is not None


def _gbif_json(url):
    import json as _json, bounds_more as bm, urllib.error, re
    try: return _json.loads(bm.get(url))
    except urllib.error.HTTPError as ex:
        # a single record GBIF has deleted is an answer, not a failed request: it has no licence, so relicense replaces it (#2453)
        return {'gone': True} if ex.code in (404, 410) and re.search(r'/occurrence/\d+$', url) else None
    except Exception: return None


def rule1_check(place, rings, root, getj=None):
    """Rule 1 for a stored place (owner 9 Dec, #1440): which of its species (species-rank rows with a GBIF key) have no sighting inside the outline plus 2 km. An official-list place is not checked (its species come from the list). {'checked': n, 'outside': [latin], 'why': str|None}."""
    import outlinegeom, species as _sp
    if (place.get('notes') or '').lower().count('official') and 'checklist' in (place.get('notes') or '').lower(): return {'checked': 0, 'outside': [], 'why': 'official list'}
    wkt = search_shape(place, rings)[0] if rings else None
    if not wkt: return {'checked': 0, 'outside': [], 'why': 'the outline gives no search shape'}
    getj = getj or _gbif_json
    tab = _sp.table(root); tax = _sp.taxonomy_of(tab)
    mine = []
    for n in place['nodes']:
        r = tab.get(n.get('sp')) or {}; t = tax.get(n.get('sp')) or {}
        if t.get('rank') == 'SPECIES' and t.get('key') and (r.get('tl') or 0) > 0: mine.append((r.get('latin') or n['sp'], int(t['key'])))
    keys, truncated, ok = species_keys_in_area(wkt, getj)
    if not ok: return {'checked': 0, 'outside': [], 'why': 'GBIF did not answer'}
    import urllib.parse
    out = []
    for latin, k in mine:
        if k in keys: continue
        if truncated:   # the facet was cut off: ask for this species alone
            n = gbif_record(k, wkt, getj)[0]
            if n is None or n > 0: continue
        out.append(latin)
    far = []   # outside even within 25 km of the outline: the real suspects; the others have only no sighting recorded close to it (GBIF coverage of a small park is thin)
    if out:
        wide = search_shape(place, rings, margin=25.0)[0]
        wk = species_keys_in_area(wide, getj)[0] if wide else set()
        far = [l for l, k in mine if l in out and k not in wk and (gbif_record(k, wide, getj)[0] or 0) == 0]
    return {'checked': len(mine), 'outside': out, 'far': far, 'why': None}


def search_shape(place, rings, km=6.0, margin=2.0):
    """(WKT, label) of where a species counts as recorded in a place: the outline plus `margin` km, else a circle of `km` round the point. One definition for the build (jobs/draft.py), Rule 1 and the evidence (#1456)."""
    import draft
    wkt, how = draft.search_area({'outline': rings, 'margin': margin})
    return (wkt, 'outline') if wkt else (draft.circ(place['lat'], place['lon'], km), 'circle%g' % km)


def gbif_record(key, wkt, getj=None):
    """(number of records, ID of the first) of a species (GBIF taxon key) inside `wkt`; None for the count when GBIF did not answer. The one species query of this module."""
    import urllib.parse
    import licences
    d = (getj or _gbif_json)('https://api.gbif.org/v1/occurrence/search?limit=1&hasCoordinate=true&occurrenceStatus=PRESENT%s&taxonKey=%d&geometry=%s' % (licences.gbif_query(), int(key), urllib.parse.quote(wkt)))
    if d is None: return None, None
    r = d.get('results') or []
    return d.get('count', len(r)), (r[0].get('key') if r else None)


def genus_candidates(place, rings, root, getj=None, km=6.0, top=5, have=None):
    """`id:genus` (stage 1 of replacing genus rows, owner 13 Dec; nothing is written): for each genus-rank row of the place with no real area evidence, the species of that genus that GBIF records inside the place's shape, most recorded first (at most `top`). Each carries its taxon key, its record count, the GBIF name and `row`, the species row of the master list with that key (None when the species has no row yet). Returns {genus row: [candidate]} and the number of rows that are not genus rank (no taxonomy, a group or a subspecies), which this mode leaves alone."""
    import urllib.parse, species as _sp, place_inputs
    getj = getj or _gbif_json
    wkt, shape = search_shape(place, rings, km)
    tax = _sp.taxonomy(root)
    by_key = {int(t['key']): s for s, t in tax.items() if t.get('rank') == 'SPECIES' and t.get('key')}
    have = have if have is not None else ((place_inputs.PlaceInputs(root).recs.get(place['id']) or {}).get('area') or {})
    out, other = {}, 0
    for sid in place_inputs.species_of(place, _sp_rows(root)):
        if place_inputs._evidence_ok(have.get(sid)): continue
        t = tax.get(sid) or {}
        if t.get('rank') != 'GENUS' or not t.get('key'): other += 1; continue
        import licences
        d = getj('https://api.gbif.org/v1/occurrence/search?limit=0&hasCoordinate=true&occurrenceStatus=PRESENT%s&taxonKey=%d&geometry=%s&facet=speciesKey&facetLimit=%d' % (licences.gbif_query(), int(t['key']), urllib.parse.quote(wkt), top))
        counts = (((d or {}).get('facets') or [{}])[0]).get('counts', [])
        c = []
        for x in counts[:top]:
            k = int(x['name']); nm = (getj('https://api.gbif.org/v1/species/%d' % k) or {}).get('canonicalName') if k not in by_key else None
            c.append({'key': k, 'records': x['count'], 'name': nm or (tax[by_key[k]].get('gname') if k in by_key else None), 'row': by_key.get(k)})
        out[sid] = c
    return out, other


def _sp_rows(root):
    import place_inputs
    return place_inputs._tab(root)


def gbif_evidence(place, rings, root, getj=None, km=6.0, have=None):
    """A GBIF record for each species of the place that has no area evidence yet (#1456): `gbif:<taxon key>:<shape>:<occurrence ID>`, verifiable at gbif.org/occurrence/<ID>. The shape is the outline plus 2 km (`outline`) or a circle round the point (`circle<km>`). Species and subspecies rank (a subspecies needs a record of that subspecies). Returns ({species row: evidence}, [latin of species with no record in the shape]); a species without a record is not removed, only listed."""
    import species as _sp, place_inputs
    getj = getj or _gbif_json
    wkt, shape = search_shape(place, rings, km)
    tab = _sp.table(root); tax = _sp.taxonomy_of(tab)
    have = have if have is not None else ((place_inputs.PlaceInputs(root).recs.get(place['id']) or {}).get('area') or {})
    got, none = {}, []
    for sid in place_inputs.species_of(place, _sp_rows(root)):
        if sid in have: continue
        t = tax.get(sid) or {}
        if t.get('rank') not in ('SPECIES', 'SUBSPECIES') or not t.get('key'): continue   # a subspecies row is checked by its own key: a record of that subspecies, not of its species (owner 13 Dec)
        n, occ = gbif_record(t['key'], wkt, getj)
        if occ: got[sid] = 'gbif:%d:%s:%s' % (int(t['key']), shape, occ)
        elif n is not None: none.append((tab.get(sid) or {}).get('latin') or sid)
    return got, none


def not_shown_absent(place, rings, root, getj=None, km=6.0):
    """Species rows of the place with no area evidence that a hold must leave alone (#2476): GBIF did not answer, or has a record. Only an answered search that finds nothing shows a species missing. A row GBIF cannot be asked about (no species key) is not listed."""
    import species as _sp, place_inputs
    tax = _sp.taxonomy_of(_sp.table(root)); have = (place_inputs.PlaceInputs(root).recs.get(place['id']) or {}).get('area') or {}
    wkt = None; out = set()
    for sid in place_inputs.species_of(place, _sp_rows(root)):
        t = tax.get(sid) or {}
        if sid in have or t.get('rank') not in ('SPECIES', 'SUBSPECIES') or not t.get('key'): continue
        wkt = wkt or search_shape(place, rings, km)[0]
        if gbif_record(t['key'], wkt, getj)[0] != 0: out.add(sid)
    return out


def relicense(place, rings, root, dry=False, getj=None, km=6.0):
    """`id:relicense` (#2453): every stored GBIF record that is not CC0 or CC BY is replaced by one that is, of the same species in the place's own search area (the searches filter by licence, #2451).
    A record with no replacement stays and is counted (owner 30 Dec: nothing is removed and no place moves). A request that fails changes nothing."""
    import place_inputs, licences, re
    getj = getj or _gbif_json
    pid = place['id']; pi = place_inputs.PlaceInputs(root)
    allowed = ('publicdomain/zero', 'licenses/by/')
    got, ok, none, failed = {}, 0, 0, 0
    for sid, v in sorted(((pi.recs.get(pid) or {}).get('area') or {}).items()):
        m = re.fullmatch(r'gbif:(\d+):([a-z0-9.]+):(\d+)', v) if isinstance(v, str) else None
        if not m: continue
        d = getj('https://api.gbif.org/v1/occurrence/' + m.group(3))
        if d is not None and any(x in (d.get('license') or '') for x in allowed): ok += 1; continue
        if d is None: failed += 1; continue   # not read: try again another time
        c = re.fullmatch(r'circle([0-9.]+)', m.group(2))   # a place with no outline keeps the radius its record was found in
        wkt, shape = search_shape(place, rings, float(c.group(1)) if c else km)
        n, occ = gbif_record(int(m.group(1)), wkt, getj)
        if occ: got[sid] = 'gbif:%s:%s:%s' % (m.group(1), shape, occ)
        elif n is None: failed += 1
        else: none += 1
    if got and not dry: pi.add_area(pid, got); pi.commit()
    return {'id': pid, 'status': 'recorded' if got else 'unchanged', 'replaced': len(got), 'allowed': ok, 'no_replacement': none, 'failed': failed}


def _wiki_text(title, getj=None):
    """The plain text of an English Wikipedia page (redirects followed), '' when there is none; through lib/fetch via bounds_more.get."""
    import urllib.parse, json as _json
    getj = getj or _gbif_json
    d = getj('https://en.wikipedia.org/w/api.php?action=query&prop=extracts&explaintext=1&redirects=1&format=json&titles=' + urllib.parse.quote(title))
    pages = ((d or {}).get('query') or {}).get('pages') or {}
    return ' '.join((p.get('extract') or '') for p in pages.values())


def _sentences(text, words, limit=3, size=300):
    import re
    out = []
    for sent in re.split(r'(?<=[.!?])\s+|\n+', text):
        low = sent.lower()
        if any(w and w.lower() in low for w in words) and sent.strip(): out.append(sent.strip()[:size])
        if len(out) >= limit: break
    return out


def wiki_evidence(place, species, getj=None):
    """What English Wikipedia says about each species at this place (#1440): the sentences of the species page that name the place, its state or its country, and the sentences of the place page that name the species. Read by the agent, who decides present, absent or unclear; nothing is written. {latin: {'range': [...], 'place_page': [...], 'page': bool}}."""
    import re
    terms = [place.get('name', '')] + [t.strip() for t in re.split(r'[,()]', place.get('place') or '') if len(t.strip()) > 2]
    terms = [t for t in terms if t.lower() not in ('usa', 'united states')] + (['United States'] if 'USA' in (place.get('place') or '') else [])
    ptext = _wiki_text(place.get('imgwiki') or place.get('name', ''), getj)
    out = {}
    for latin in species:
        text = _wiki_text(latin, getj)
        out[latin] = {'page': bool(text), 'range': _sentences(text, terms), 'place_page': _sentences(ptext, [latin])}
    return out


def wiki_proof(place, root, getj=None, tab=None):
    """`id:wikiproof` (#2453): for each species whose only proof is a GBIF record that is not CC0 or CC BY, the sentence of the place's Wikipedia article that names it. Nothing is written: the agent reads each sentence and records the ones that show the species is there (data-updateplaces evidence)."""
    import re, urllib.parse, place_inputs, species as _sp
    getj = getj or _gbif_json
    pid = place['id']; tab = tab if tab is not None else _sp.table(root)
    title = place.get('imgwiki') or place.get('name', '')
    text = _wiki_text(title, getj)
    found, failed = [], 0
    for sid, v in sorted(((place_inputs.PlaceInputs(root).recs.get(pid) or {}).get('area') or {}).items()):
        m = re.fullmatch(r'gbif:(\d+):([a-z0-9.]+):(\d+)', v) if isinstance(v, str) else None
        if not m or not text: continue
        r = tab.get(sid) or {}
        said = None
        for name in (r.get('latin'), r.get('name')):
            if not name: continue
            word = re.compile(r'\b%s(e?s)?\b' % re.escape(name), re.I)
            said = next((x.strip() for x in re.split(r'(?<=[.!?])\s+|\n+', text) if word.search(x)), None)
            if said: break
        if not said: continue
        d = getj('https://api.gbif.org/v1/occurrence/' + m.group(3))   # the licence is asked only for the species the article names
        if d is None: failed += 1; continue
        if any(x in (d.get('license') or '') for x in ('publicdomain/zero', 'licenses/by/')): continue
        found.append({'species': sid, 'name': r.get('name') or r.get('latin'), 'sentence': said[:300]})
    return {'id': pid, 'status': 'checked', 'stage': place.get('stage', 'main'), 'article': 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(title.replace(' ', '_')), 'proof': found, 'failed': failed}


def stamp_source(place, prefix, today):
    """The place's `sources` with the entry whose title starts with `prefix` ("GBIF", "GloBI") dated `today`, or None when there is no such entry or it already has a day (#1959, #1544: a source is dated only when it was really read, never guessed)."""
    import re
    srcs = [dict(x) for x in place.get('sources') or []]; hit = False
    for x in srcs:
        if str(x.get('title') or '').startswith(prefix) and not re.match(r'^\d{4}-\d\d-\d\d$', str(x.get('at') or '')): x['at'] = today; hit = True
    return srcs if hit else None


def read_clean(work, pid):
    """True when the draft step (jobs/draft.py) read GBIF and GloBI for `pid` in `work` with no failed request (#1544): only then were the sources really read, so only then are they dated. No draft file, or one that lists failed requests, is False."""
    try: d = json.load(open(os.path.join(work, 'drafts', pid + '.json')))
    except Exception: return False
    return not d.get('failed')


def stamp_read(place, today):
    """The place's `sources` with its GBIF and GloBI entries dated `today` (stamp_source for each), or None when neither needed a day."""
    srcs = None
    for prefix in ('GBIF', 'GloBI'):
        got = stamp_source(dict(place, sources=srcs if srcs is not None else place.get('sources')), prefix, today)
        if got is not None: srcs = got
    return srcs


def evidence_only(place, rings, root, dry=False, evidence=None, km=6.0, w=None, today=None):
    """`id:evidence` (#1456, owner 11 Dec): record a GBIF record for each species of the place that has no real evidence, and replace `search` (a claim with no record to check) by one; nothing else is written. A species GBIF has no record of keeps what it had and is listed in `no_record`."""
    import place_inputs
    pi = place_inputs.PlaceInputs(root); have = dict((pi.recs.get(place['id']) or {}).get('area') or {})   # a copy: add_area changes the record
    real = {k: v for k, v in have.items() if v not in ('search', 'gbif')}
    ge, none = (evidence or gbif_evidence)(place, rings, root, km=km, have=real)
    if ge and not dry: pi.add_area(place['id'], ge); pi.commit()
    dated = False
    if w is not None and today:   # GBIF was just read for this place: the GBIF source entry gets the day (#1959). GloBI is not read here, so its entry is left alone.
        srcs = stamp_source(place, 'GBIF', today)
        if srcs:
            r = w.update(place['id'], {'sources': srcs}, dry=dry); dated = r.get('status') == 'updated' or bool(dry)
    return {'id': place['id'], 'status': 'recorded', 'recorded': len(ge), 'replaced': sum(1 for k in ge if have.get(k) in ('search', 'gbif')), 'no_record': none, **({'gbif_dated': True} if dated else {})}


def write_move(w, pid, place, changes, unpromoted, area, dry=False):
    """Write `changes`; when they move a pilot place to main and the writer refuses, keep what was found, in pilot (#2343). -> (result, changes written, area)."""
    r = w.update(pid, changes, dry=dry, area=area)
    if r['status'] != 'updated' and not dry and place.get('stage') == 'pilot' and changes.get('stage') == 'main':
        changes, area = unpromoted, (area if isinstance(area, dict) else 'search')
        r = w.update(pid, changes, dry=dry, area=area)
    return r, changes, area


def move(w, root, p, point, full, extra, tab, dry, build, evidence):
    """`id:move=lat,lon,source address` (#2390): the map point moves and the species, links and tip are drawn again at the new point, in one write. Only species with a record there stay."""
    import datetime, shutil, tempfile, addplace
    lat, lon, src = point; pid = p['id']
    if os.path.exists(os.path.join(root, 'data', 'outlines', pid + '.json')): return {'id': pid, 'status': 'refused', 'reason': 'the outline belongs to the old point'}
    at = dict(p, lat=lat, lon=lon)
    work = tempfile.mkdtemp(prefix='regenerate-')
    try: gen, why = build(dict(name=p['name'], lat=lat, lon=lon, kind=p.get('kind'), **extra), pid, full, work, None)
    finally: shutil.rmtree(work, ignore_errors=True)
    if not gen: return {'id': pid, 'status': 'refused', 'reason': 'web: %s' % why}
    nodes, raw, ev, _ = addplace.resolve_nodes(gen, tab)
    import place_inputs
    got = evidence(dict(at, nodes=nodes), None, root, km=6.0, have=set())[0]
    none = {n['id'] for n in nodes if n['sp'] in set(place_inputs.species_of(dict(at, nodes=nodes), tab)) - set(got)}
    nodes, raw, ev = addplace.without(nodes, raw, ev, none)
    tip = gen.get('tip') if (gen.get('tip') or {}).get('id') in {n['id'] for n in nodes} else None
    if not tip: return {'id': pid, 'status': 'refused', 'reason': 'the new web has no tip'}
    kept = set(place_inputs.species_of(dict(at, nodes=nodes), tab))
    changes = {'lat': lat, 'lon': lon, 'pinsrc': src, 'nodes': nodes, 'raw': raw, 'ev': ev, 'tip': tip, 'stage': 'pilot', 'textFrom': dict(p.get('textFrom') or {'rule': 'autogen-v1'}, at=datetime.date.today().isoformat())}
    r = w.update(pid, changes, dry=dry, area={s: got[s] for s in kept})
    return {'id': pid, 'status': r['status'], 'species': len(kept), 'reason': r.get('reason'), 'errors': r.get('errors')}


def run(root, ids, dry=False, build=None, radii=None, area_of=None, check=None, evidence=None, cd_pairs=None, budget=None, left=None, eats=None):
    """One result per id from the place writer: the place with the sourced species and links it lacked, or why nothing was added. `build(cand, pid, full, work, outline)` is addplace.build_web unless a test passes another. `radii` maps a place id to a search radius in km, or to 'auto' (the radius of the circle with the place's area, `radius_from_area`; `area_of(place)` gives the km2, Wikidata by default), used only when the place has no outline (the circle is the fallback of rule 1; a place with an outline is searched by its outline)."""
    import sys, tempfile, shutil
    here = os.path.dirname(os.path.abspath(__file__)); [sys.path.insert(0, os.path.join(os.path.dirname(here), d)) for d in ('lib', 'build', 'jobs')]
    import places as PL, species
    if build is None:
        import addplace; build = addplace.build_web
    if eats is None:
        import draft; eats = draft.eats_names
    infos = {}; evs = {}; restored = {}
    tab = species.table(root); w = PL.Places(root); rows = {species.name_key(r): r['sid'] for r in tab.values()}; out = []
    for k, pid in enumerate(ids):
        if budget is not None and out and budget.late():   # time is up: stop at a place boundary, keep what is done, list the rest (at least one place is always tried)
            if left is not None: left.extend(ids[k:])
            break
        p = w.places.get(pid) if hasattr(w, 'places') else None
        if not p: out.append({'id': pid, 'status': 'refused', 'reason': 'no such place'}); continue
        extra, full = where(p)
        if not full: out.append({'id': pid, 'status': 'refused', 'reason': 'unknown state or country'}); continue
        point = (radii or {}).get(pid)
        if isinstance(point, tuple) and point[0] == 'move':
            out.append(move(w, root, p, point[1], full, extra, species.table(root), dry, build, evidence or gbif_evidence)); continue
        if not isinstance((radii or {}).get(pid), (str, tuple)) or (radii or {}).get(pid) == 'auto':   # a build run also puts back held resource rows that now have a picture (#1544)
            back = restore_held(w, pid, tab, dry=dry, evidence=evidence)
            if back: restored[pid] = back; p = w.places[pid]
        o = os.path.join(root, 'data', 'outlines', pid + '.json'); rings = json.load(open(o)).get('r') if os.path.exists(o) else None
        cand = dict(name=p['name'], lat=p['lat'], lon=p['lon'], kind=p.get('kind'), **extra)
        want = (radii or {}).get(pid)
        if isinstance(want, tuple) and want[0] == 'wiki':   # `id:wiki=Latin name,Latin name`: what Wikipedia says about those species at this place, nothing is written
            out.append(dict(id=pid, status='checked', stage=p.get('stage', 'main'), wiki=wiki_evidence(p, want[1]))); continue
        if want == 'base':   # `id:base` (#1544): the base nodes (sunlight, rainfall, soil) a place lacks, with their links to the plants; nothing else changes
            bn, br = base_nodes(p, tab)
            if not bn: out.append({'id': pid, 'status': 'unchanged', 'reason': 'has every base node or no plant to link'}); continue
            r = w.update(pid, promote(w, p, {'nodes': list(p['nodes']) + bn, 'raw': list(p.get('raw') or []) + br}), dry=dry)
            out.append({'id': pid, 'status': r['status'], 'added': [n['id'] for n in bn], 'links': len(br), 'reason': r.get('reason'), 'errors': r.get('errors')}); continue
        if want == 'genus':   # `id:genus`: the species of each genus row that GBIF records in the place; nothing is written
            g, other = genus_candidates(p, rings, root)
            out.append({'id': pid, 'status': 'checked', 'stage': p.get('stage', 'main'), 'genus': g, 'not_genus': other}); continue
        if want == 'evidence':   # `id:evidence`: only the area evidence is recorded (no species, no link, no stage change)
            import datetime; out.append(evidence_only(p, rings, root, dry, evidence, w=w, today=datetime.date.today().isoformat())); continue
        if want == 'relicense': out.append(relicense(p, rings, root, dry)); continue
        if want == 'wikiproof': out.append(wiki_proof(p, root)); continue
        if want == 'check':   # `id:check`: Rule 1 for what is stored, nothing is built or written
            rr = json.load(open(os.path.join(root, 'data', 'outlines', pid + '.json'))).get('r') if os.path.exists(os.path.join(root, 'data', 'outlines', pid + '.json')) else None
            if not rr: out.append({'id': pid, 'status': 'refused', 'reason': 'no outline to check against'}); continue
            c = (check or rule1_check)(p, rr, root); out.append(dict(id=pid, status='checked', stage=p.get('stage', 'main'), **c)); continue
        try:   # #1456: whenever regenerate runs it records GBIF evidence for the species the place has no evidence for
            ge, gnone = (evidence or gbif_evidence)(p, rings, root, km=(want if isinstance(want, float) else 6.0))
            if ge and not dry:
                import place_inputs; pi = place_inputs.PlaceInputs(root); pi.add_area(pid, ge); pi.commit()
            evs[pid] = {'recorded': len(ge), 'no_record': gnone}
        except Exception as ex: evs[pid] = {'error': str(ex)}
        if not rings and want == 'auto':
            try: area = (area_of or wikidata_area)(p)
            except Exception as ex: area = None; print('area lookup failed for %s: %s' % (pid, ex))
            km, why = radius_from_area(area); infos[pid] = {'km': km, 'why': why}
            if km is None: out.append({'id': pid, 'status': 'refused', 'reason': 'radius: ' + why}); continue
            cand['radius'] = km
        elif not rings and want: cand['radius'] = want
        work = tempfile.mkdtemp(prefix='regenerate-')
        try: gen, why = build(cand, pid, full, work, rings); clean = read_clean(work, pid)
        finally: shutil.rmtree(work, ignore_errors=True)
        import datetime; dated = stamp_read(p, datetime.date.today().isoformat()) if gen and clean else None   # GBIF and GloBI were just read without a failed request: their entries get the day (#1544)
        if not gen: out.append({'id': pid, 'status': 'refused', 'reason': 'web: %s' % why}); continue
        nodes, raw, ev, added = merge(p, gen, usable(p, rows, tab, getattr(w, 'rows', None))); miss = missing(p, gen, rows)
        if cd_pairs is None:
            import carnidiet; cd_pairs = carnidiet.load()
        cd_raw, cd_ev = cd_links(dict(p, nodes=nodes, raw=raw), tab, cd_pairs)   # CarniDIET links between nodes the place has (#1439)
        raw = raw + cd_raw; ev = dict(ev, **cd_ev)
        own_raw, own_ev = own_links(dict(p, nodes=nodes, raw=raw), tab, eats)
        raw = raw + own_raw; ev = dict(ev, **own_ev)
        import species as _sp
        raw = scavenged(raw, nodes, _sp.taxonomy_of(tab))
        area = 'search'; no_record = []
        import place_inputs, addplace
        old = set(place_inputs.species_of(p, _sp_rows(root)))
        new = set(place_inputs.species_of(dict(p, nodes=nodes), _sp_rows(root))) - old
        if new:   # a new species is written only with its GBIF record (#2432): the bare word `search` fails the data check, so one with no record is left out
            try: got = (evidence or gbif_evidence)(dict(p, nodes=nodes), rings, root, km=(want if isinstance(want, float) else 6.0), have=old)[0]
            except Exception as ex: got = {}; evs.setdefault(pid, {})['upgrade_error'] = str(ex)
            gone = {n['id'] for n in nodes if n.get('sp') in new - set(got)}
            nodes, raw, ev = addplace.without(nodes, raw, ev, gone)
            no_record = sorted(set(added) & gone); kept = {n['id'] for n in nodes}; added = [x for x in added if x in kept]
            area = {x: got[x] for x in set(place_inputs.species_of(dict(p, nodes=nodes), _sp_rows(root))) - old} or 'search'
        if not added and len(raw) == len(p['raw']):   # no new species or link: nothing new to add: a pilot place that already has everything for main still moves (owner 9 Dec); the writer checks it again
            moved = promote(w, p, {'sources': dated} if dated else {})
            if moved.get('stage') == 'main':
                r = w.update(pid, moved, dry=dry)
                out.append({'id': pid, 'status': r['status'], 'added': [], 'promoted': r['status'] in ('updated',) or dry, 'reason': r.get('reason'), 'errors': r.get('errors')}); continue
            if dated:   # nothing new to add, but the sources were read today: record the day alone
                r = w.update(pid, {'sources': dated}, dry=dry)
                out.append({'id': pid, 'status': r['status'], 'added': [], 'dated': True, 'reason': r.get('reason'), 'errors': r.get('errors')}); continue
            out.append(dict({'id': pid, 'status': 'unchanged', 'reason': 'no new species with a sourced link'}, **({'missing': miss} if miss else {}), **({'no_record': no_record} if no_record else {}))); continue
        unpromoted = dict({'nodes': nodes, 'raw': raw, 'ev': ev}, **({'sources': dated} if dated else {}))
        changes = promote(w, p, unpromoted)
        r, changes, area = write_move(w, pid, p, changes, unpromoted, area, dry)
        out.append({'id': pid, 'status': r['status'], 'added': added, **({'cd_links': len(cd_raw)} if cd_raw else {}), **({'promoted': True} if changes.get('stage') == 'main' else {}), 'reason': r.get('reason'), 'errors': r.get('errors'), **({'missing': miss} if miss else {}), **({'no_record': no_record} if no_record else {})})
    for r in out:
        if r['id'] in infos: r['radius'] = infos[r['id']]
        if r['id'] in evs: r['evidence'] = evs[r['id']]
        if r['id'] in restored: r['restored'] = restored[r['id']]; r['status'] = 'updated' if r['status'] == 'unchanged' else r['status']
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--ids', required=True); ap.add_argument('--dry', action='store_true'); ap.add_argument('--out'); ap.add_argument('--minutes', type=float, default=25)   # time budget; the workflow timeout is the safety net
    a = ap.parse_args(argv); ids = []; radii = {}
    for t in [i for i in a.ids.split('|') if i]:   # `id` or `id:km`
        i, _, km = t.partition(':'); ids.append(i)
        if km in ('auto', 'check', 'evidence', 'base', 'genus', 'relicense', 'wikiproof'): radii[i] = km; continue
        if km.startswith('move='):
            try: y, x, src = km[5:].split(',', 2); radii[i] = ('move', (float(y), float(x), src.strip())); continue
            except ValueError: print('input error: give %s:move=lat,lon,source address' % i); return 1
        if km.startswith('wiki='): radii[i] = ('wiki', [x.strip() for x in km[5:].split(',') if x.strip()]); continue
        if km:
            try: radii[i] = float(km)
            except ValueError: print('input error: %r is not a radius in km' % km); return 1
            if not 0 < radii[i] <= 1000: print('input error: the radius of %s is %s km; give 1 to 1000' % (i, km)); return 1
    if not ids or (not a.dry and len(ids) > MAX_LIVE): print('input error: give 1 to %d place ids' % MAX_LIVE); return 1
    import sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib')); import runbudget
    left = []; res = run('.', ids, a.dry, radii=radii, budget=runbudget.Budget(a.minutes), left=left)
    for r in res: print(json.dumps(r, ensure_ascii=False))
    n = {}; [n.__setitem__(r['status'], n.get(r['status'], 0) + 1) for r in res]
    print('summary: %s%s' % (', '.join('%d %s' % (v, k) for k, v in sorted(n.items())), ' (dry run: nothing written)' if a.dry else ''))
    if left: print('stopped at the time budget; not run: %s' % '|'.join(left))
    print(runbudget.more_line(len(left)))
    if a.out: json.dump(res, open(a.out, 'w'), ensure_ascii=False)
    return 0 if any(r['status'] in ('updated', 'unchanged', 'checked', 'recorded') for r in res) or a.dry else 1


if __name__ == '__main__':
    import sys; sys.exit(main())
