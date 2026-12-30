#!/usr/bin/env python3
"""bounds_more.py [id ...]: park outlines for places that bounds.py (PAD-US, US only) did not give one, from two open sources:
  1. Wikidata/Wikimedia Commons: the park's Wikipedia article -> Wikidata item -> its map boundary file (property P3896, CC0).
  2. OpenStreetMap, through Nominatim: a boundary whose Wikidata id is the park's, or else one with a matching name that lies within 30 km of the park's point.
Writes data/outlines/<id>.json = {"n": name, "r": [flat ring, ...], "s": "wikidata" | "osm"} (same shape as bounds.py; "s" is the source), the place's credit record in
data/outline_records.json and, for a place where nothing was found, an entry in data/outline_missing.json with the shared retry policy (lib/photo_registry.negative_entry: a miss is tried again after
its delay, the weekly workflow data-outlines-acquire runs this job; #977). Also jobs/reports/outlines_missing.md listing the places that still have none. Resumable: places with a file are skipped,
and so are places whose miss has not yet expired.
OpenStreetMap data is (c) OpenStreetMap contributors, ODbL: the app's credits say so."""
import difflib, json, math, os, re, sys, time, unicodedata, urllib.parse, urllib.request
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'lib')); import fetch   # every download goes through the allowed-sources guard (lib/fetch.py)
here = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(here)
sys.path.insert(0, os.path.join(ROOT, 'build')); import species, geoids
sys.path.insert(0, os.path.join(ROOT, 'lib')); import outline_records, photo_registry, ecoregions, outline_check as oc
OUT = os.path.join(ROOT, 'data', 'outlines'); UA = 'ConnectedEarth/1.0 (https://connected-earth-5ps.pages.dev/; data job)'
sys.setrecursionlimit(20000)
MAXPTS = 2500    # points per park, keeps a file well under the 400 KB budget
def path(i): return os.path.join(OUT, i + '.json')
def get(url, tries=4, pause=3):
    for t in range(tries):
        try: return fetch.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=90).read().decode('utf-8')
        except Exception as ex: err = ex; time.sleep(pause * (t + 1))
    raise err
def toks(s): return {w for w in re.findall(r'[a-z]+', unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()) if w not in ('national', 'state', 'park', 'the', 'of', 'and', 'reserve', 'nature') and len(w) > 2}
def km(a, b, c, d):
    p = math.pi / 180; x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))
def rdp(pts, tol):
    if len(pts) < 3: return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]; dx, dy = x2 - x1, y2 - y1; n = math.hypot(dx, dy) or 1e-12
    d, k = max(((abs(dy * (x - x1) - dx * (y - y1)) / n), i) for i, (x, y) in enumerate(pts[1:-1], 1))
    if d <= tol: return [pts[0], pts[-1]]
    return rdp(pts[:k + 1], tol)[:-1] + rdp(pts[k:], tol)
def simplify_ring(r, tol):
    if tol == 0 or len(r) < 8: return r
    k = max(range(1, len(r) - 1), key=lambda i: (r[i][0] - r[0][0]) ** 2 + (r[i][1] - r[0][1]) ** 2)   # a closed ring has no chord: split at the point farthest from the start
    return rdp(r[:k + 1], tol)[:-1] + rdp(r[k:], tol)
def rings_of(geom):
    if geom['type'] == 'Polygon': polys = [geom['coordinates']]
    elif geom['type'] == 'MultiPolygon': polys = geom['coordinates']
    else: return []
    return [[(c[0], c[1]) for c in ring] for poly in polys for ring in poly[:1]]   # outer rings only
def pack(rings):
    tol = 0.0001
    while True:
        out = []
        for r in rings:
            s = simplify_ring(r, tol)
            if len(s) >= 4:
                flat = []
                for x, y in s: flat += [round(x, 4), round(y, 4)]
                if flat not in out: out.append(flat)   # one shape stored twice cancels itself in the inside test (#1845)
        if sum(len(f) // 2 for f in out) <= MAXPTS or tol > 0.05: return out
        tol *= 1.6
WHC = []   # the UNESCO World Heritage ids of the place's Wikidata item (property P757): OpenStreetMap maps a site's boundary under ref:whc, which a name search can miss (#1873)
OSMREL = []   # the OpenStreetMap relation the place's Wikidata item names (property P402): the same object, found by id when the name search misses it (Kanha)
OTHER = []   # other names of the place from its Wikidata item (native label, official name, English aliases): OpenStreetMap often names a park in the local language (#1617)
def other_names(ent):
    out = [v['mainsnak']['datavalue']['value'].get('text', '') for p in ('P1705', 'P1448') for v in ent.get('claims', {}).get(p, []) if 'datavalue' in v.get('mainsnak', {})]
    out += [ent.get('labels', {}).get('en', {}).get('value', '')] + [a.get('value', '') for a in ent.get('aliases', {}).get('en', [])]
    return list(dict.fromkeys(n for n in out if n))
def wikidata(e):
    del OTHER[:]; del WHC[:]; del OSMREL[:]
    t = None
    for s in e.get('sources', []):
        m = re.match(r'https://en\.wikipedia\.org/wiki/([^#?]+)', s.get('url', ''))
        if m and not s.get('title', '').startswith('Wikipedia: ' + 'List'): t = urllib.parse.unquote(m.group(1)); break
    if not t: return None, None
    j = json.loads(get('https://www.wikidata.org/w/api.php?action=wbgetentities&sites=enwiki&format=json&props=claims%7Clabels%7Caliases&languages=en&titles=' + urllib.parse.quote(t.replace('_', ' '))))
    for q, ent in j.get('entities', {}).items():
        if not q.startswith('Q'): continue
        OTHER.extend(other_names(ent))
        WHC.extend(str(v['mainsnak']['datavalue']['value']) for v in ent.get('claims', {}).get('P757', []) if 'datavalue' in v.get('mainsnak', {}))
        OSMREL.extend('R' + str(v['mainsnak']['datavalue']['value']) for v in ent.get('claims', {}).get('P402', []) if 'datavalue' in v.get('mainsnak', {}))
        v = ent.get('claims', {}).get('P3896')
        return q, (v[0]['mainsnak']['datavalue']['value'] if v and 'datavalue' in v[0]['mainsnak'] else None)
    return None, None
def from_commons(f):
    j = json.loads(get('https://commons.wikimedia.org/w/index.php?action=raw&title=' + urllib.parse.quote(f)))
    d = j.get('data', j); rings = []
    for ft in d.get('features', [d]) if d.get('type') == 'FeatureCollection' else [d]:
        rings += rings_of(ft.get('geometry', ft))
    return rings
def osm_page(x):
    """Where the matched OpenStreetMap object can be looked at (a reference on the record, never fetched)."""
    t = (x.get('osm_type') or '')[:1].upper()
    return 'https://nominatim.openstreetmap.org/ui/details.html?osmtype=%s&osmid=%s' % (t, x['osm_id']) if t and x.get('osm_id') else None
PINS = os.path.join(here, 'outline_pins.json')   # {place id: "R123" | "W456"}: the OpenStreetMap object a person checked for a place the name search does not find (#1617)
def pins():
    try:
        with open(PINS) as h: return json.load(h)
    except (OSError, ValueError): return {}
def from_pin(ref):
    r = json.loads(get('https://nominatim.openstreetmap.org/lookup?format=jsonv2&polygon_geojson=1&polygon_threshold=0.0005&osm_ids=' + urllib.parse.quote(ref))); time.sleep(1.1)
    for x in r:
        g = x.get('geojson') or {}
        if g.get('type') in ('Polygon', 'MultiPolygon'): return rings_of(g), osm_page(x)
    WHY.append('pin %s: no polygon' % ref)
    return None, None
ECO_PAGE = ecoregions.URL   # the publisher's download, the reference on the record
def from_whc(ids, cap=6):
    """The boundary of a World Heritage site from OpenStreetMap, found by its UNESCO id (tag ref:whc) through the Overpass query service, then read like a pinned object (#1873, owner 20 Dec). Every polygon found joins one outline (a serial site has several); a site with none returns (None, None)."""
    rings, page = [], None
    for i in ids:
        q = '[out:json][timeout:25];(relation["ref:whc"="%s"];way["ref:whc"="%s"];);out ids;' % (i, i)
        try: els = json.loads(get('https://overpass-api.de/api/interpreter?data=' + urllib.parse.quote(q)))['elements']
        except Exception as ex: WHY.append('overpass %s: %s' % (i, ex)); continue
        time.sleep(1.1)
        WHY.append('overpass: %d object(s) tagged ref:whc=%s' % (len(els), i))
        for x in els[:cap]:
            r, pg = from_pin(('R' if x.get('type') == 'relation' else 'W') + str(x['id']))
            if r: rings += r; page = page or pg
    return (rings, page) if rings else (None, None)
def from_parts(e, spec, country=None):
    """A place made of several protected areas (a serial site): one boundary for each named part, all joined into one outline. `spec` is "A|B|C"; a part may list other names for the same area as "A=A2".
    All or nothing, as with ecoregions: a shape short of one part is the wrong shape. Each part must be a boundary polygon in the place's country whose name has the words of a name given for it (owner 30 Dec)."""
    country = geoids.country_name(e.get('country') or '') if country is None else country
    rings, page, lost = [], None, []
    for part in spec.split('|'):
        got = None
        for n in part.split('='):
            url = 'https://nominatim.openstreetmap.org/search?format=jsonv2&polygon_geojson=1&polygon_threshold=0.0005&namedetails=1&limit=8&q=' + urllib.parse.quote(n + ', ' + country if country else n)
            r = json.loads(get(url)); time.sleep(1.1)
            for x in r:
                g = x.get('geojson') or {}; names = [x.get('name') or ''] + list((x.get('namedetails') or {}).values())
                same = any(n.casefold() == m.casefold() or (toks(n) and toks(n) == toks(m)) for m in names)
                if same and g.get('type') in ('Polygon', 'MultiPolygon') and x.get('category') in ('boundary', 'leisure'): got = (rings_of(g), osm_page(x)); break
            if got: break
        if got: rings += got[0]; page = page or got[1]; print('part found', e['id'], n, got[1], flush=True)
        else: lost.append(part)
    if lost: WHY.extend('part not found: %s' % n for n in lost); return None, None
    return rings, page
def from_eco(e, name):
    """A large natural region takes the RESOLVE ecoregion a person named for it, or several ("A|B|C") joined into one shape, only when the place's point lies inside."""
    every = ecoregions.regions(); want = name.split('|')
    lost = [n for n in want if not every.get(n)]
    if lost:   # all or nothing: a region short of one part is the wrong shape
        for n in lost: WHY.append('ecoregion %r not found (close: %s)' % (n, ', '.join(difflib.get_close_matches(n, list(every), 3, 0.6)) or 'none'))
        return None
    rings = every[want[0]] if len(want) == 1 else ecoregions.union([every[n] for n in want])
    if not ecoregions.inside(e['lon'], e['lat'], rings): WHY.append('ecoregion %r does not hold the point' % name); return None
    return rings
TYPE_WORDS = {'national', 'state', 'park', 'parks', 'forest', 'reserve', 'biosphere', 'marine', 'wildlife', 'nature', 'sanctuary', 'archipelago', 'atoll', 'island', 'islands', 'the', 'of', 'and', 'del', 'de', 'la'}
def short_name(name):
    """The name without its kind words and anything in brackets ("Nyungwe Forest National Park" -> "Nyungwe"): OpenStreetMap names a park its own way, and its search wants every word to match."""
    words = re.findall(r"[^\s,():]+", re.sub(r'\([^)]*\)', ' ', name))
    return ' '.join(w for w in words if w.lower() not in TYPE_WORDS)
def osm_queries(e, others=()):
    """[(query, near_only)]: the full name and country first; then the short name with the country; then the short name alone, only inside a box of about 1.5 degrees around the place's point (8 Dec: 19 of 27 misses had 0 results for the full name)."""
    country = geoids.country_name(e.get('country') or ''); qs = [(e['name'] + ', ' + country, False)]; sh = short_name(e['name'])
    if sh and sh.lower() != e['name'].lower(): qs += [(sh + ', ' + country, False), (sh, True)]
    seen = {q.lower() for q, _ in qs} | {e['name'].lower()}
    qs += [(n, True) for n in others if n.lower() not in seen][:3]   # at most three more searches, each only near the point
    return qs
def box(rings):
    xs = [x for r in rings for x, y in r]; ys = [y for r in rings for x, y in r]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None
def inside(e, rings, margin_km):
    """The place's point lies inside the box of the outline, widened by margin_km."""
    b = box(rings)
    if not b: return False
    dy = margin_km / 110.57; dx = margin_km / (111.32 * max(math.cos(math.radians(e['lat'])), 0.05))
    return b[0] - dx <= e['lon'] <= b[2] + dx and b[1] - dy <= e['lat'] <= b[3] + dy
def from_osm(e, qid):
    wants = [toks(n) for n in [e['name']] + OTHER]; exact = {n.casefold() for n in OTHER}   # exact: a name in another script has no a-z words
    for q, near_only in osm_queries(e, OTHER):
        url = 'https://nominatim.openstreetmap.org/search?format=jsonv2&polygon_geojson=1&polygon_threshold=0.0005&extratags=1&namedetails=1&limit=8&q=' + urllib.parse.quote(q)
        if near_only: url += '&bounded=1&viewbox=%.4f,%.4f,%.4f,%.4f' % (e['lon'] - 1.5, e['lat'] + 1.5, e['lon'] + 1.5, e['lat'] - 1.5)
        r = json.loads(get(url)); time.sleep(1.1)
        WHY.append('osm: %d result(s) for %r%s' % (len(r), q, ' near the point' if near_only else ''))
        best = None
        for x in r:
            g = x.get('geojson') or {}; nm = x.get('name', '') or x.get('display_name', '').split(',')[0]
            if g.get('type') not in ('Polygon', 'MultiPolygon'): WHY.append('%s: %s, not a polygon' % (nm[:40], g.get('type'))); continue
            rings = rings_of(g)
            if qid and (x.get('extratags') or {}).get('wikidata') == qid: return rings, osm_page(x)
            d_km = km(e['lat'], e['lon'], float(x['lat']), float(x['lon'])); names = [nm] + list((x.get('namedetails') or {}).values())
            pairs = [(len(w & toks(n)), len(w | toks(n)), len(w)) for w in wants for n in names]
            jac = max([b / u for b, u, _ in pairs if u] or [0]); cont, both = max([(b / n, b) for b, _, n in pairs if n] or [(0, 0)])
            if any(n.casefold() in exact for n in names): jac = 1
            refused = bool(oc.refuses(e['name'], nm)); kind_ok = x.get('category') in ('boundary', 'leisure', 'landuse', 'natural')
            # the name must match and the outline must be where the place is: the centre within 30 km, or the point inside the outline's box (a big park's centre is far from a point on its edge);
            # a looser name (a translation, a missing word) is accepted only when the point is inside the box within 5 km and two words agree
            near = d_km < 30 or inside(e, rings, 30); tight = inside(e, rings, 5)
            ok = not refused and kind_ok and ((near and jac >= 0.5) or (tight and cont >= 0.66 and both >= 2))
            WHY.append('%s%s: %s/%s, %.0f km away%s, name match %.2f%s%s, %.0f km2' % ((x.get('osm_type') or ' ')[:1].upper(), x.get('osm_id', '') and '%s %s' % (x['osm_id'], nm[:40]) or nm[:40], x.get('category'), x.get('type'), d_km, ', point inside its box' if inside(e, rings, 0) else '', jac, ', refused by the kind rule' if refused else '', '' if ok else ' -> no', outline_km2(pack(rings)) if pack(rings) else 0))
            if ok and best is None: best = (rings, osm_page(x))
        if best: return best
    return None, None
def plausible(e, rings):
    # the outline must be about where the place is: the centre of its box within max(30, 0.6 x its width) km of the place's point
    xs = [x for r in rings for x, y in r]; ys = [y for r in rings for x, y in r]
    if not xs: return False
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    span = max(km(min(ys), min(xs), max(ys), min(xs)), km(cy, min(xs), cy, max(xs)))
    return km(e['lat'], e['lon'], cy, cx) <= max(30, 0.6 * span)
def places(root=ROOT, want=()):
    d = os.path.join(root, 'data', 'places')
    for f in sorted(os.listdir(d)):
        if not f.endswith('.json') or f in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        e = json.load(open(os.path.join(d, f)))
        if (e.get('park') or e.get('id') in want) and e.get('lat') is not None and e.get('name'): yield e   # a place named by id is searched even without the park flag (#1617)
WHY = []   # why the last lookup found nothing: one short entry per source or candidate (a miss prints them; 8 Dec: 27 places came back 'none' with no reason in the log)
def outline_for(e):
    """The outline of one place from the two open sources, in order (Wikidata P3896, then OpenStreetMap): -> (packed rings, source, page) or (None, None, None) (#1286: data-addplaces uses it for a place outside the US)."""
    rings = None; src = None; page = None; del WHY[:]
    try:
        ref = pins().get(e['id'])
        if ref == 'none':   # every open outline found was judged wrong (#1617): leave the place without one until a right one is pinned
            print('no outline why', e['id'], 'pinned as none', flush=True); return None, None, None
        if ref and ref.startswith('eco:'):
            rings = from_eco(e, ref[4:]); src = 'resolve'; page = ECO_PAGE
        elif ref and ref.startswith('parts:'):
            rings, page = from_parts(e, ref[6:]); src = 'osm'
            if not rings: print('no outline why', e['id'], ' | '.join(WHY), flush=True); return None, None, None   # one member alone would stand for the whole site
        elif ref and not ref.startswith('name:'):
            rings, page = from_pin(ref); src = 'osm'
        qid, shape = (None, None) if rings else wikidata(e); WHY.append('wikidata: %s' % ('no Wikipedia source on the place' if qid is None and shape is None and not any('en.wikipedia.org/wiki/' in x.get('url', '') for x in e.get('sources', [])) else 'item %s, map boundary %s' % (qid, 'yes' if shape else 'no')))
        if ref and ref.startswith('name:'):   # names a person gave for the place in OpenStreetMap: searched near the point and checked like any other result (#1617)
            OTHER[:0] = ref[5:].split('|')
        if shape:
            rings = from_commons(shape); src = 'wikidata'; page = 'https://www.wikidata.org/wiki/' + qid
        if not rings and OSMREL:
            rings, page = from_pin(OSMREL[0]); src = 'osm'
        if not rings:
            rings, page = from_osm(e, qid); src = 'osm'
        if not rings and WHC:
            rings, page = from_whc(WHC); src = 'osm'
    except Exception as ex: print('ERR', e['id'], ex, flush=True)
    if rings and src != 'resolve' and not plausible(e, rings): print('far from the place, dropped', e['id'], e['name'], src, flush=True); rings = None
    packed = pack(rings) if rings else []
    if not packed:
        try: WHY.append('ecoregion at the point: %s' % (', '.join('%s (%.0f km2)' % (n, outline_km2(pack(ecoregions.regions()[n]))) for n in ecoregions.at_point(e['lat'], e['lon'])) or 'none'))
        except Exception as ex: WHY.append('ecoregions: %s' % ex)
    if not packed: print('no outline why', e['id'], ' | '.join(WHY) or 'no entries', flush=True)
    return (packed, src, page) if packed else (None, None, None)
def outline_km2(rings):
    """Approximate area of flat [lon,lat,...] rings in km2 (every ring counted as land)."""
    total = 0.0
    for r in rings:
        pts = list(zip(r[0::2], r[1::2]))
        if len(pts) < 3: continue
        k = 111.2 * math.cos(math.radians(sum(y for _, y in pts) / len(pts)))
        total += abs(sum(a[0] * k * b[1] * 111.2 - b[0] * k * a[1] * 111.2 for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
    return total
def known_area(e):
    import regenerate   # imported here: regenerate imports this module
    try: return regenerate.wikidata_area(e)
    except Exception as x: print('no area', e['id'], x, flush=True); return None
MIN_KM2 = 5   # with no area on record, a place that is not local needs an outline at least this large
TOO_SMALL = 0.1   # an outline under this share of the area on the place's Wikidata item is one piece of the place, not the place (#1617)
def move_into(root, pid, url, rr):
    """Move the map point of `pid` to the nearest point inside its saved outline, the outline's link as the source. -> (the place as written, None) or (None, why)."""
    import places as PL
    w = PL.Places(root); p = w.places.get(pid)
    at = p and oc.inside_point_near(p['lon'], p['lat'], rr)
    if not at: return None, 'no point inside was found'
    src = '%s (the point of this place lay %.1f km outside this boundary; moved to the nearest point inside it; old point %.4f,%.4f)' % (url, oc.distance_km(p['lon'], p['lat'], rr), p['lat'], p['lon'])
    r = w.update(pid, {'lon': at[0], 'lat': at[1], 'pinsrc': src})
    if r['status'] != 'updated': return None, '; '.join(r.get('errors') or [str(r.get('reason'))])
    return w.places[pid], None


def run(want=(), root=ROOT, now=None, area=None):
    """Find the outline of every park without one (the places named in `want` when given), write the file and its credit record, record a miss for the rest. Returns (got, missing places).
    `id:move` says the shape is the right site and only the map point is rough (a site of several areas): a set-aside outline is kept and the point moves into it, in the same run."""
    moving = {i[:-5] for i in want if i.endswith(':move')}; want = [i[:-5] if i.endswith(':move') else i for i in want]
    out = os.path.join(root, 'data', 'outlines'); os.makedirs(out, exist_ok=True); got = 0; missing = []
    rec = outline_records.OutlineRecords(root); now = now or photo_registry._utcnow()
    every = lambda: places(root, want) if want else places(root)
    had = set(rec.recs)   # outlines recorded before this run; only this run's new ones can be set aside
    for e in every():
        f = os.path.join(out, e['id'] + '.json')
        if (want and e['id'] not in want) or os.path.exists(f): continue
        if not want and photo_registry.cache_active(rec.miss_.get(e['id']), now, inputs=photo_registry.place_inputs(e)): missing.append(e); continue   # tried lately: not again before its delay is over
        packed, src, page = outline_for(e)
        if not packed: missing.append(e); rec.miss(e['id'], 'none', now=now, inputs=photo_registry.place_inputs(e)); print('none', e['id'], e['name'], flush=True); continue
        json.dump({'n': e['name'], 'r': packed, 's': src}, open(f, 'w'), separators=(',', ':'), ensure_ascii=False); got += 1
        rec.record(e['id'], src, page=page, now=now, inputs=outline_records.outline_inputs(e), ref=pins()[e['id']][4:] if src == 'resolve' else None)
        print('ok', src, e['id'], e['name'], len(packed), flush=True); time.sleep(0.5)
    for f in sorted(os.listdir(out)):   # an outline written by bounds.py (PAD-US) in the same run, or by hand, gets its record too: a file always has its credit record
        pid = f[:-5]
        if f.endswith('.json') and not rec.has(pid):
            with open(os.path.join(out, f)) as h: o = json.load(h)
            src = outline_records.source_of(o)
            pf = os.path.join(root, 'data', 'places', pid + '.json')
            rec.record(pid, src, page=outline_records.padus_page(o.get('n')) if src == 'padus' else None, now=now, inputs=outline_records.outline_inputs(json.load(open(pf))) if os.path.exists(pf) else None)
    for d, pid in oc.outside(root, 5.0):   # the validator's rule (#977): one bad outline must not stop the whole run, so set the new one aside for a check (#1617)
        if pid in had or pid in moving: continue
        with open(os.path.join(out, pid + '.json')) as h: rr = json.load(h).get('r') or []   # say what was found, so a person can tell a wrong outline from a rough map point
        xs = [x for r in rr for x in r[0::2]]; ys = [y for r in rr for y in r[1::2]]
        at = (rec.recs.get(pid) or {}).get('inputs') or {}
        print('found but set aside', pid, (rec.recs.get(pid) or {}).get('page'), '%d rings, %.0f km2, lon %.2f..%.2f lat %.2f..%.2f' % (len(rr), outline_km2(rr), min(xs), max(xs), min(ys), max(ys)), flush=True)
        if at.get('lat') is not None: print('nearest point inside', pid, oc.inside_point_near(at['lon'], at['lat'], rr), '(lon, lat)', flush=True)
        rec.drop(pid, 'wrong', now=now); got -= 1; missing += [e for e in every() if e['id'] == pid]
        print('set aside', pid, '(its point is %s km outside)' % d, flush=True)
    for e in every():
        f = os.path.join(out, e['id'] + '.json')
        if e['id'] in had or not os.path.exists(f): continue
        km2 = (area or known_area)(e)
        with open(f) as h: size = outline_km2(json.load(h).get('r') or [])
        if km2 and size >= TOO_SMALL * km2: continue
        if not km2 and (e.get('level') == 'local' or size >= MIN_KM2): continue
        rec.drop(e['id'], 'wrong', now=now); got -= 1; missing.append(e)
        print('set aside', e['id'], '(outline %g km2, the place is %s km2)' % (round(size, 1), round(km2) if km2 else 'of unknown'), flush=True)
    for d, pid in oc.outside(root, 5.0):
        if pid not in moving or pid in had or not rec.has(pid): continue
        with open(os.path.join(out, pid + '.json')) as h: rr = json.load(h).get('r') or []
        moved, why = move_into(root, pid, rec.recs[pid].get('page'), rr)
        if moved:
            rec.recs[pid]['inputs'] = outline_records.outline_inputs(moved); print('moved', pid, 'into its outline: %s,%s' % (moved['lat'], moved['lon']), flush=True); continue
        os.remove(os.path.join(out, pid + '.json')); rec.drop(pid, 'wrong', now=now); got -= 1; missing += [e for e in every() if e['id'] == pid]
        print('set aside', pid, '(the point could not move into it: %s)' % why, flush=True)
    rec.commit()
    return got, missing
if __name__ == '__main__':
    got, missing = run(sys.argv[1:])
    os.makedirs(os.path.join(here, 'reports'), exist_ok=True)
    with open(os.path.join(here, 'reports', 'outlines_missing.md'), 'w') as f:
        f.write('# Places without an outline (%d)\n\n| id | name | country |\n|---|---|---|\n' % len(missing))
        for e in missing: f.write('| %s | %s | %s |\n' % (e['id'], e['name'], geoids.country_name(e.get('country', ''))))
    print(got, 'new outlines;', len(missing), 'still without')
