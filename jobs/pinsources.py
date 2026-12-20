#!/usr/bin/env python3
"""pinsources.py: where did each place's map point come from? (owner 14 and 17 Dec, #1662)
Places made before the source rule have a map point and no record of where it came from. For each such place this finds a source only when it can be verified, in this order, and writes `updateplaces` lines ({"id", "set": {"pinsrc": ...}}) for the place writer, which records it next to the place (data/place_inputs/):
  1. the point is the one the old job report gave it (jobs/reports/us-parks.json, missouri-parks.json: the PAD-US unit's point), no network;
  2. the point lies inside the place's outline (data/outlines/), which was taken from PAD-US, OpenStreetMap or Wikidata (data/outline_records.json), no network;
  3. the place's English Wikipedia article has a Wikidata coordinate within 5 km of the point (through lib/wm.py).
Whatever none confirms is written as `unknown`; nothing is guessed. Usage: pinsources.py --out lines.json [--max 300]. Writes no data itself."""
import json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))

WD_KM = 5.0
WDR = 'https://www.wikidata.org/w/api.php?action=wbgetentities&format=json&props=claims&ids='

def km(lat1, lon1, lat2, lon2):
    p = math.pi / 180; a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))

def report_sources(root):
    """{place id: source} for places whose point is still the one an old job report gave it (to 3 decimals)."""
    import outline_records
    out = {}
    for f, label in (('us-parks.json', 'US parks'), ('missouri-parks.json', 'Missouri parks')):
        try: rows = json.load(open(os.path.join(root, 'jobs', 'reports', f), encoding='utf-8'))
        except (OSError, ValueError): continue
        for r in rows:
            if isinstance(r, dict) and r.get('id') and r.get('lat') is not None: out[r['id']] = (r['lat'], r['lon'], '%s (old job report jobs/reports/%s, %s: the unit\'s point)' % (outline_records.padus_page(r.get('name')), f, label))
    return out

def outline_source(root, pid, e, records):
    """'inside its <source> outline' when the point lies in the place's outline, else None."""
    import outline_check
    try: o = json.load(open(os.path.join(root, 'data', 'outlines', pid + '.json'), encoding='utf-8'))
    except (OSError, ValueError): return None
    if not outline_check.inside(e['lon'], e['lat'], o.get('r') or []): return None
    rec = records.get(pid) or {}; import sourcelinks; url = sourcelinks.outline_link(rec, o)
    if not url: return None   # a boundary with no link is a check, not a source (owner 18 Dec, #1662)
    return '%s (the point lies inside the %s boundary recorded there)' % (url, rec.get('source') or 'recorded')

def wikidata_sources(places, get, km_max=WD_KM, seen=None):
    """{place id: source} for places whose English Wikipedia article has a Wikidata coordinate within `km_max` of the point. places: [(pid, entry)]."""
    import rowtitles as RT
    titles = {pid: e.get('imgwiki') for pid, e in places if e.get('imgwiki')}
    found = RT.titles_of(sorted(set(titles.values())), get)
    q = {pid: (found.get(t) or ['', ''])[1] for pid, t in titles.items()}
    ids = sorted({v for v in q.values() if v}); coord = {}
    for i in range(0, len(ids), 20):
        for k, v in ((get(WDR + '|'.join(ids[i:i + 20])) or {}).get('entities') or {}).items():
            for c in (v.get('claims') or {}).get('P625') or []:
                val = ((c.get('mainsnak') or {}).get('datavalue') or {}).get('value')
                if isinstance(val, dict) and 'latitude' in val: coord[k] = (val['latitude'], val['longitude']); break
    out = {}
    for pid, e in places:
        c = coord.get(q.get(pid))
        if seen is not None: seen[pid] = (titles.get(pid), q.get(pid) or None, c, round(km(e['lat'], e['lon'], c[0], c[1]), 1) if c else None)   # what the lookup saw, for the trial report on places it cannot confirm (#1845)
        if c and km(e['lat'], e['lon'], c[0], c[1]) <= km_max: out[pid] = 'https://en.wikipedia.org/wiki/%s (Wikidata coordinate %s within %d km of the point)' % (titles[pid].replace(' ', '_'), q[pid], km_max)
    return out

def moved_source(root, pid, e, seen_one, records):
    """A point to MOVE to (owner 19 Dec, #1845): the place has a recorded boundary (official: PAD-US, OpenStreetMap or Wikidata), our point lies outside it, and the Wikidata coordinate of its Wikipedia article lies inside it. The boundary and Wikidata agree, so our point is the odd one out and the coordinate replaces it.
    Returns {'lat', 'lon', 'pinsrc'} or None. The boundary's own link and the article link are in the source, with the reason."""
    import outline_check, sourcelinks
    title, qid, c, d = seen_one or (None, None, None, None)
    if not (title and qid and c): return None
    try: o = json.load(open(os.path.join(root, 'data', 'outlines', pid + '.json'), encoding='utf-8'))
    except (OSError, ValueError): return None
    if outline_check.inside(e['lon'], e['lat'], o.get('r') or []) or not outline_check.inside(c[1], c[0], o.get('r') or []): return None
    rec = records.get(pid) or {}; url = sourcelinks.outline_link(rec, o)
    if not url: return None   # a boundary with no link is a check, not a source
    return {'lat': round(c[0], 4), 'lon': round(c[1], 4), 'pinsrc': 'https://en.wikipedia.org/wiki/%s (Wikidata coordinate %s lies inside the %s boundary at %s; the old point %.4f,%.4f lay outside it, %s km away)' % (title.replace(' ', '_'), qid, rec.get('source') or 'recorded', url, e['lat'], e['lon'], d)}

SNAP_KM = 5.0   # a point this close to its recorded boundary is moved just inside it (owner 19 Dec, #1845 regions: the boundary is the source, the point is where the place is drawn)

def snap_source(root, pid, e, records):
    """A point to MOVE to (#1845): the place has a recorded boundary with a link (PAD-US, OpenStreetMap or Wikidata), our point lies outside it by less than SNAP_KM and no Wikipedia coordinate decided it. The new point is the nearest point inside the boundary; the source is the boundary's own link with the reason, the old point and the distance. Returns {'lat', 'lon', 'pinsrc'} or None."""
    import outline_check, sourcelinks
    try: o = json.load(open(os.path.join(root, 'data', 'outlines', pid + '.json'), encoding='utf-8'))
    except (OSError, ValueError): return None
    rings = [r for r in (o.get('r') or []) if isinstance(r, list) and len(r) >= 4 and len(r) % 2 == 0]
    url = sourcelinks.outline_link(records.get(pid) or {}, o)
    if not rings or not url or outline_check.inside(e['lon'], e['lat'], rings): return None   # a boundary with no link is a check, not a source
    d = outline_check.distance_km(e['lon'], e['lat'], rings)
    if d >= SNAP_KM: return None
    p = outline_check.inside_point_near(e['lon'], e['lat'], rings)
    if not p: return None
    return {'lat': p[1], 'lon': p[0], 'pinsrc': '%s (the point of this place lay %.1f km outside this boundary; moved to the nearest point inside it; old point %.4f,%.4f)' % (url, d, e['lat'], e['lon'])}

def osm_sources(places, get_text, km_max=WD_KM, pause=1.1):
    """{place id: source} for places that have no Wikidata coordinate: the OpenStreetMap name search (nominatim.openstreetmap.org, ODbL) is asked for the place's name in a box of about 0.5 degrees round the point, and a result whose point lies within `km_max` of ours, or whose bounding box holds our point, is the source (the link is the OpenStreetMap page of that object). places: [(pid, entry)]. get_text(url) -> the response text."""
    import time, urllib.parse
    out = {}
    for pid, e in places:
        d = 0.25; box = '%s,%s,%s,%s' % (round(e['lon'] - d, 4), round(e['lat'] + d, 4), round(e['lon'] + d, 4), round(e['lat'] - d, 4))
        url = 'https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5&bounded=1&viewbox=%s&q=%s' % (box, urllib.parse.quote(e.get('name') or ''))
        try: res = json.loads(get_text(url))
        except Exception: res = []
        if pause: time.sleep(pause)
        for x in res or []:
            try: la, lo = float(x['lat']), float(x['lon']); bb = [float(v) for v in x.get('boundingbox') or []]
            except (KeyError, ValueError, TypeError): continue
            near = km(e['lat'], e['lon'], la, lo) <= km_max
            inside = len(bb) == 4 and bb[0] <= e['lat'] <= bb[1] and bb[2] <= e['lon'] <= bb[3]
            t = (x.get('osm_type') or '')[:1].upper()
            if (near or inside) and t and x.get('osm_id'):
                out[pid] = 'https://nominatim.openstreetmap.org/ui/details.html?osmtype=%s&osmid=%s (OpenStreetMap place of this name; %s)' % (t, x['osm_id'], 'the point lies in its box' if inside and not near else 'within %d km of the point' % km_max); break
    return out

def decide(root, get, cap=300, retry_unknown=False, seen=None, osm_get=None):
    """(lines, counts): updateplaces lines for at most `cap` places whose map point has no source LINK (none, `unknown`, or only an `inside its outline` check); counts by how."""
    import place_inputs
    pin = {pid: (r.get('pin') or {}) for pid, r in place_inputs.PlaceInputs(root).recs.items()}
    linked = lambda p: str((p or {}).get('src') or '').startswith('http')   # a source is a link we can follow back (owner 18 Dec, #1662, #1793); `inside its outline` and `unknown` are not
    todo = [(pid, e) for pid, e in place_inputs.places(root) if not linked(pin.get(pid)) and (pin.get(pid) or {}).get('src') != 'region']   # a `region` point is its own settled source (owner 19 Dec, #1845): never re-checked, never reset to `unknown`
    todo.sort(key=lambda x: (pin.get(x[0]) or {}).get('src') == 'unknown')   # places whose point is not yet checked come first; the ones recorded `unknown` are tried again last, when a new way to find a link may exist
    try: records = json.load(open(os.path.join(root, 'data', 'outline_records.json'), encoding='utf-8'))
    except (OSError, ValueError): records = {}
    rep = report_sources(root); how = {}; left = []
    for pid, e in todo:
        r = rep.get(pid)
        if r and abs(r[0] - e['lat']) < 1e-3 and abs(r[1] - e['lon']) < 1e-3: how[pid] = ('report', r[2]); continue
        s = outline_source(root, pid, e, records)
        if s: how[pid] = ('outline', s); continue
        left.append((pid, e))
    seen = {} if seen is None else seen
    wd = wikidata_sources(left[:cap], get, seen=seen) if get else {}
    rest = []
    for pid, e in left[:cap]:
        if pid in wd: how[pid] = ('wikipedia', wd[pid]); continue
        mv = moved_source(root, pid, e, seen.get(pid), records) or snap_source(root, pid, e, records)
        if mv: how[pid] = ('moved', mv); continue
        rest.append((pid, e))
    om = osm_sources(rest, osm_get) if osm_get else {}   # the name search is the last way to find a link (#1845): only for what the three before could not confirm
    for pid, e in rest: how[pid] = ('osm', om[pid]) if pid in om else ('unknown', 'unknown')
    order = [pid for pid, _ in todo if pid in how][:cap]
    counts = {}
    for pid in order: counts[how[pid][0]] = counts.get(how[pid][0], 0) + 1
    return [{'id': pid, 'set': how[pid][1] if how[pid][0] == 'moved' else {'pinsrc': how[pid][1]}} for pid in order], counts

def main(argv):
    import wm
    out = argv[argv.index('--out') + 1] if '--out' in argv else 'pinsources.json'
    cap = int(argv[argv.index('--max') + 1]) if '--max' in argv else 300
    import fetch, urllib.request
    osm = (lambda u: fetch.urlopen(urllib.request.Request(u, headers={'User-Agent': 'ConnectedEarth/1.0 (https://connected-earth-5ps.pages.dev/; data job)'}), timeout=60).read().decode('utf-8')) if '--no-osm' not in argv else None
    seen = {}; lines, counts = decide(ROOT, wm.get, cap, '--retry-unknown' in argv, seen, osm)
    json.dump(lines, open(out, 'w'))
    import place_inputs; at = dict(place_inputs.places(ROOT))   # trial report (#1845): for each place left `unknown`, what the Wikipedia/Wikidata lookup saw (article, item, its coordinate and how far from the point)
    for x in lines:
        if 'lat' in x['set']: print('  moved %s to %s,%s: %s' % (x['id'], x['set']['lat'], x['set']['lon'], x['set']['pinsrc']))
        if x['set']['pinsrc'] == 'unknown' and x['id'] in seen: t, q, c, d = seen[x['id']]; print('  unknown %s pin=%s,%s article=%s item=%s wikidata=%s distance_km=%s' % (x['id'], at[x['id']]['lat'], at[x['id']]['lon'], t or 'none', q or 'none', ('%s,%s' % c) if c else 'none', d if d is not None else '-'))
    print('%d places: %s' % (len(lines), ', '.join('%d %s' % (v, k) for k, v in sorted(counts.items())) or 'none'))

if __name__ == '__main__': main(sys.argv[1:])
