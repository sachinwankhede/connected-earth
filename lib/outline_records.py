#!/usr/bin/env python3
"""outline_records.py: the one writer for the credit records of park outlines (#977, docs/DATA-PLAN.md "Credits").

An outline is the file `data/outlines/<place id>.json` ({n, r} and `s` for the two open sources); its credit record is a row in `data/outline_records.json`, keyed by place id, in the shared
credit shape: source, licence, licence link, page (where it was found), built (when we stored it), checkedAt (when the source was last confirmed). No author (optional for an outline: the OpenStreetMap
credit is one shared line in the app) and no `expires`. A place with no outline is in `data/outline_missing.json` (one retry policy, photo_registry.negative_entry).
commit() writes the outline file first, the lists last. check() finds a file without a record, a record without a file, a source that disagrees with the file's own `s`, and a licence that is not the source's."""
import glob, json, os, re, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_registry as pr
from place_photos import _read, _write_json

OLD_RECORDS = ('data', 'outline_records.json'); MISSING = ('data', 'outline_missing.json'); DIR = ('data', 'outlines')
RECORDS = ('data', 'outline-records')   # #2026: one credit file per place, `data/outline-records/<first two letters of id>/<id>.json`. Not inside data/outlines/: the app fetches those files, so a credit there would be downloaded with every outline.
ID_RE = re.compile(r'^[a-z0-9]+$')
# source -> (licence, licence link). The links are the authoritative licence pages (hosts approved by the owner, 16 Nov); they are references on the record, never fetched.
# The outline file carries `s` for the two open sources; a file without `s` is PAD-US.
SOURCES = {
    'padus': ('Public domain (US Geological Survey)', 'https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-overview'),
    'wikidata': ('CC0 1.0', 'https://creativecommons.org/publicdomain/zero/1.0/'),
    'osm': ('ODbL 1.0', 'https://opendatacommons.org/licenses/odbl/1-0/'),
    'resolve': ('CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/'),
}


# From this day every new record links its exact source (owner, 14 Dec, #1662); earlier records are filled in separately.
LINK_FROM = '2026-12-15'
PADUS_QUERY = 'https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Fee_Managers_PADUS/FeatureServer/0/query'


def padus_page(unit):
    """A link that shows the PAD-US rows of one unit by its name (a reference on the record, not fetched here)."""
    return PADUS_QUERY + '?' + urllib.parse.urlencode({'where': "Unit_Nm='%s'" % (unit or '').replace("'", "''"), 'outFields': '*', 'returnGeometry': 'false', 'f': 'html'})


def outline_inputs(place):
    """What an outline is built for: the place's point (rounded) and name. Stored on the record as `inputs` (#977, step 5b), so a place that moved or was renamed shows as stale."""
    i = pr.place_inputs(place or {}); return {'lat': i['lat'], 'lon': i['lon'], 'name': i['name']}


def same_place(old, new):
    """True when an outline built for `old` still fits a place that now has `new` (same name, point moved less than the shared INPUT_MOVE_KM)."""
    return pr.same_inputs(dict(old or {}, title=None), dict(new or {}, title=None))


def record_path(root, pid): return os.path.join(root, *RECORDS, pid[:2], pid + '.json')


def has_records(root='.'): return os.path.isdir(os.path.join(root, *RECORDS))


def read_all(root='.'):
    """{place id: credit record}: from the per-place files, or from the old combined file until the first live run moves it (#2026)."""
    if has_records(root):
        out = {}
        for f in glob.glob(os.path.join(root, *RECORDS, '*', '*.json')):
            with open(f, encoding='utf-8') as h: out[os.path.basename(f)[:-5]] = json.load(h)
        return out
    return _read(os.path.join(root, *OLD_RECORDS))


def source_of(outline):
    """The source an outline file names (`s`), PAD-US when it names none."""
    return (outline or {}).get('s') or 'padus'


class OutlineRecords:
    def __init__(self, root='.'):
        self.root = root; p = lambda parts: os.path.join(root, *parts)
        self.recs = read_all(root); self._saved = json.loads(json.dumps(self.recs)) if has_records(root) else {}; self.miss_ = _read(p(MISSING))

    def has(self, pid): return pid in self.recs
    def is_missing(self, pid): return pid in self.miss_

    def record(self, pid, source, page=None, now=None, inputs=None, ref=None):
        """Set the credit record of this place's outline; `built` stays when the record is replaced. `inputs` (outline_inputs of the place) is what it was built for."""
        if not ID_RE.match(pid or ''): raise ValueError('%r is not a place id' % pid)
        if source not in SOURCES: raise ValueError('unknown outline source %r' % source)
        licence, link = SOURCES[source]; stamp = (now or pr._utcnow()).isoformat()
        e = {'source': source, 'licence': licence, 'built': (self.recs.get(pid) or {}).get('built', stamp), 'checkedAt': stamp}
        if link: e['licence link'] = link
        if page: e['page'] = page
        if ref: e['ref'] = ref   # which entry inside the source, when the link is to a whole dataset (RESOLVE: the ecoregion name)
        if inputs: e['inputs'] = inputs
        self.recs[pid] = e; self.miss_.pop(pid, None)

    def miss(self, pid, status, attempts=None, now=None, inputs=None):
        if pid in self.recs: raise ValueError('%r has an outline record: drop it first' % pid)
        prev = self.miss_.get(pid, {}); n = attempts if attempts is not None else int(prev.get('attempts', 0)) + 1
        self.miss_[pid] = pr.negative_entry(status, n, now, inputs)

    def drop(self, pid, status='wrong', now=None):
        """Remove this place's outline file and credit record and put the place in the missing list, so the acquire job looks again after its delay (#1004: an outline that is the wrong unit).
        Remove the file first, the lists last, as commit() does."""
        f = os.path.join(self.root, *DIR, pid + '.json')
        if os.path.exists(f): os.remove(f)
        self.recs.pop(pid, None); self.miss_.pop(pid, None); self.miss(pid, status, now=now)

    def follow_points(self):
        """A place whose point moved but still lies inside the outline that was built for it keeps that outline: the record's `inputs` take the new point (#1862). A point that now lies outside it, or a renamed place, stays stale (the validator warns; dropoutlines.py puts it back on the list). Returns the ids whose record changed; the caller commits."""
        import outline_check as oc
        out = []
        for pid, why in self.stale():
            if why != 'moved': continue
            pf = os.path.join(self.root, 'data', 'places', pid + '.json'); of = os.path.join(self.root, *DIR, pid + '.json')
            if not os.path.exists(of): continue
            with open(pf) as fh: place = json.load(fh)
            with open(of) as fh: rings = [r for r in (json.load(fh).get('r') or []) if isinstance(r, list) and len(r) >= 4 and len(r) % 2 == 0]
            now = outline_inputs(place)
            if rings and oc.inside(now['lon'], now['lat'], rings): self.recs[pid]['inputs'] = now; out.append(pid)
        return out

    def commit(self):
        for pid, rec in self.recs.items():   # only the places whose record changed are written (#2026)
            if self._saved.get(pid) != rec: _write_json(record_path(self.root, pid), rec, indent=1)
        for pid in set(self._saved) - set(self.recs):
            try: os.remove(record_path(self.root, pid))
            except OSError: pass
        _write_json(os.path.join(self.root, *MISSING), self.miss_, indent=0)
        os.makedirs(os.path.join(self.root, *RECORDS), exist_ok=True)
        try: os.remove(os.path.join(self.root, *OLD_RECORDS))   # the old combined file goes once every record is written
        except OSError: pass
        self._saved = json.loads(json.dumps(self.recs))

    def stale(self):
        """(place id, why) for each outline whose place has a different name or has moved since it was built (record `inputs`), sorted. A place that no longer exists is not listed here (the validator reports it)."""
        out = []
        for pid, e in sorted(self.recs.items()):
            pf = os.path.join(self.root, 'data', 'places', pid + '.json')
            if not os.path.exists(pf) or not isinstance(e.get('inputs'), dict): continue
            with open(pf) as fh: now = outline_inputs(json.load(fh))
            if not same_place(e['inputs'], now):
                old = e['inputs']; out.append((pid, 'renamed' if old.get('name') != now['name'] else 'moved'))
        return out

    def check(self):
        """Problems between the outline files and the records. Nothing to check until the record file exists."""
        errs = []; d = os.path.join(self.root, *DIR)
        if not has_records(self.root) and not os.path.exists(os.path.join(self.root, *OLD_RECORDS)): return errs
        files = {f[:-5] for f in os.listdir(d) if f.endswith('.json')} if os.path.isdir(d) else set()
        for pid, e in sorted(self.recs.items()):
            if pid not in files: errs.append('%s: has an outline record but data/outlines/%s.json is missing' % (pid, pid)); continue
            if e.get('source') not in SOURCES: errs.append('%s: unknown outline source %r' % (pid, e.get('source'))); continue
            if (e.get('licence'), e.get('licence link')) != SOURCES[e['source']]: errs.append('%s: licence is not the one for source %s' % (pid, e['source']))
            try:
                with open(os.path.join(d, pid + '.json')) as fh: s = source_of(json.load(fh))
            except (OSError, ValueError): errs.append('%s: outline file unreadable' % pid); continue
            if s != e['source']: errs.append('%s: record says %s but the file says %s' % (pid, e['source'], s))
            if not e.get('checkedAt') or not e.get('built'): errs.append('%s: record lacks built or checkedAt' % pid)
            elif e['built'] >= LINK_FROM and not (e.get('page') and (e['source'] != 'resolve' or e.get('ref'))): errs.append('%s: a new outline record must link its source (page, and ref for resolve)' % pid)
            if pid in self.miss_: errs.append('%s: has an outline and is also in outline_missing.json' % pid)
            i = e.get('inputs')
            if not isinstance(i, dict) or not {'lat', 'lon', 'name'} <= set(i): errs.append('%s: record does not say which place point and name the outline was built for (inputs)' % pid)
        for pid in sorted(files - set(self.recs)): errs.append('data/outlines/%s.json has no record in data/outline-records/' % pid)
        return errs
