#!/usr/bin/env python3
"""places.py: the one place a place is looked up, created, changed and removed (docs/ADD-PLACE.md; owner decisions 18 and 30 Nov, #1214).

Layers: a place asks the species process (lib/species_rows.py) for the row of every organism and never creates a row; this module is the only code that writes a place file.

  identify(cand)   who a candidate is, before anything is written, against ALL places: the same Wikipedia article (the place's `imgwiki`), the same distinctive name within
                   contracts.PLACE_SAME_NAME_KM, or a point within PLACE_NEAR_KM that shares a distinctive word. A doubt is a refusal that names the other place; `override=True`
                   skips the two distance rules (two parks 3 km apart with similar names exist), never the article rule.
  new_id(cand)     the id: `<prefix><slug of the name>`; a clash with a different place gets a number, never an overwrite and never a silent skip.
  check_place(p)   the problems a place as it would be written has (empty = ok): id, name, point, outline-free fields, food web size, every node's `sp` an existing row, no node with
                   its own name or page (docs/NODE-IDENTITY.md).
  ensure(cand, gather, ...)  add a place whole or not at all. `gather(cand, pid)` (jobs/addplace.py in production, fakes in the tests) runs every step but identity without writing and returns
                   (steps, place, commit): steps {species, web, outline, picture, article: {result, detail}}, the place file's content, and commit(), which writes what belongs to it (outline,
                   picture, food-web records). Every required step is run and recorded; if one is missing the candidate is refused and written to the ledger (data/ledger/place.json).
  admission(p)     bad data (a link with no record) is refused for every place; missing data (the floors) only for a place that is not pilot, so a pilot place may be short and a change to stage main must meet the floors (lib/admission.py; owner 8 Dec): an add must meet them, an update must not add a problem.
  update(pid, changes)   change fields of a place; the place as it would be afterwards is checked before the file is written.
  delete(pid)      remove a place, refused while a journey ends in it; the file, its order entry, outline and picture records go together.

Every result has the one shape of the other add calls: {kind, op, status: added|exists|refused|updated|unchanged|removed|kept, id, dry, steps, reason, errors}."""
import datetime, json, math, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for _d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, _d))
import admission, contracts, rows as rowwriter, journeys
from creation_ledger import Ledger
from place_photos import _write_json

KIND = 'place'
ID_RE = re.compile(r'^[a-z0-9]+$')
STOP = set('national state park forest recreation area historic site natural preserve conservation the of and lake reservoir reservior wildlife management fort reservation'.split())
LISTS = (('photos', 'places', 'places.json'), ('photos', 'places', 'missing.json'), ('photos', 'places_large.json'), ('photos', 'places_tried.json'),
         ('data', 'outline_missing.json'))   # every list that has a line per place (a place's inputs are one file each, lib/place_inputs.py)
EDITABLE = ('name', 'short', 'place', 'lat', 'lon', 'side', 'country', 'states', 'kind', 'blurb', 'tip', 'sources', 'notes', 'imgwiki', 'icon', 'tier', 'stage', 'park', 'level', 'nodes', 'raw', 'ev', 'textFrom', 'summary')   # not `id`


FAR_KM = 25   # #2390: a map point moved further than this is another place on the ground, so nothing recorded for the old one counts
def _km(a, b):
    import math
    y1, x1, y2, x2 = map(math.radians, (a.get('lat'), a.get('lon'), b.get('lat'), b.get('lon')))
    return 12742 * math.asin(math.sqrt(math.sin((y2 - y1) / 2) ** 2 + math.cos(y1) * math.cos(y2) * math.sin((x2 - x1) / 2) ** 2))
def _norm(t): return re.sub(r'[\s_]+', ' ', str(t or '')).strip().lower()
def toks(name): return {w for w in re.findall(r'[a-z]+', str(name or '').lower().replace("'s", 's')) if w not in STOP and len(w) > 2}
def slug(name): return re.sub(r'[^a-z0-9]', '', re.sub(r' (State )?(Park|Recreation Area|Historic Site|Natural Area)$', '', name or '', flags=re.I).lower())[:16]
def km(a, b, c, d):
    p = math.pi / 180; x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def _res(op, status, pid=None, dry=False, steps=None, reason=None, errors=None):
    return {'kind': KIND, 'op': op, 'status': status, 'id': pid, 'dry': dry, 'steps': steps or {}, 'reason': reason, 'errors': errors or []}



def _improved(w, before):
    """True when problem `w` is one the place already had, only smaller: `links 9<15` after `links 8<15` is progress, not a new problem (#1326). The text of a problem carries its numbers, so the exact string is not the test."""
    import re
    m = re.match(r'^(\d+) (links without evidence)$', w) or re.match(r'^(species|plants|links) (\d+)(?:%)?([<>])', w)
    if not m: return False
    for b in before:
        n = re.match(r'^(\d+) (links without evidence)$', b) or re.match(r'^(species|plants|links) (\d+)(?:%)?([<>])', b)
        if not n: continue
        if w.endswith('links without evidence'):
            if b.endswith('links without evidence') and int(m.group(1)) <= int(n.group(1)): return True
        elif m.group(1) == n.group(1) and b.split(' ')[0:1] == w.split(' ')[0:1]:
            x, y = int(m.group(2)), int(n.group(2))
            if (m.group(3) == '<' and x >= y) or (m.group(3) == '>' and x <= y): return True
    return False

def _source_read(place, title):
    """(article title, revision, day) that `place`'s own source entry records for the story's source page, else (None, None, None) (#1795). The entry for `title` (the place's imgwiki) is used when there is one; when the place has no entry for it (imgwiki is a guess or has a typo) but has exactly one dated Wikipedia entry, that entry is the page its research text was read from. With two or more other entries nothing is guessed. The story's source is checked against the same page version."""
    import datetime, urllib.parse
    got = []
    for x in place.get('sources') or []:
        m = re.search(r'wikipedia\.org/wiki/([^#?]+)', x.get('url') or '')
        if m and isinstance(x.get('rev'), int) and re.match(r'^\d{4}-\d{2}-\d{2}$', str(x.get('at') or '')): got.append((urllib.parse.unquote(m.group(1)).replace('_', ' '), x['rev'], datetime.date.fromisoformat(x['at'])))
    own = [g for g in got if g[0] == (title or '')] or (got if len(got) == 1 else [])
    return own[0] if own else (None, None, None)


class Places:
    def __init__(self, root='.'):
        self.root = root; self.dir = os.path.join(root, 'data', 'places'); self.rows = rowwriter.Rows(root); self.tab = self.rows.tab
        self.places = {}
        for f in sorted(os.listdir(self.dir)) if os.path.isdir(self.dir) else []:
            if not f.endswith('.json'): continue
            try: e = json.load(open(os.path.join(self.dir, f), encoding='utf-8'))
            except (OSError, ValueError): continue
            if isinstance(e, dict): self.places[f[:-5]] = e
        self._index()

    def _index(self):
        self.by_article = {}
        for pid, e in self.places.items():
            if e.get('imgwiki'): self.by_article.setdefault(_norm(e['imgwiki']), []).append(pid)

    def path(self, pid): return os.path.join(self.dir, pid + '.json')

    # --- identity
    def identify(self, cand, override=False):
        """{'status': 'new'|'exists'|'conflict', 'id', 'ids', 'by'}."""
        art = sorted(self.by_article.get(_norm(cand.get('wiki')), [])) if cand.get('wiki') else []
        if len(art) == 1 and not (cand.get('id') and cand['id'] != art[0] and cand['id'] in self.places):
            return {'status': 'exists', 'id': art[0], 'ids': art, 'by': 'article'}
        if len(art) > 1: return {'status': 'conflict', 'id': None, 'ids': art, 'by': 'article (held by more than one place)'}
        if cand.get('id') in self.places and not override:
            return {'status': 'conflict', 'id': None, 'ids': [cand['id']], 'by': 'id (another place has it)'}
        hits = {}
        if not override and cand.get('lat') is not None and cand.get('lon') is not None:
            ct = toks(cand.get('name'))
            for pid, e in self.places.items():
                if e.get('lat') is None or e.get('lon') is None: continue
                d = km(cand['lat'], cand['lon'], e['lat'], e['lon']); et = toks(e.get('name'))
                if d <= contracts.PLACE_SAME_NAME_KM and ct and et and len(ct & et) / len(ct | et) > 0.5: hits[pid] = 'same name within %d km' % contracts.PLACE_SAME_NAME_KM
                elif d <= contracts.PLACE_NEAR_KM and ct & et: hits.setdefault(pid, 'within %d km and shares a word' % contracts.PLACE_NEAR_KM)
        if hits: return {'status': 'conflict', 'id': None, 'ids': sorted(hits), 'by': '; '.join(sorted(set(hits.values())))}
        return {'status': 'new', 'id': None, 'ids': [], 'by': None}

    def new_id(self, cand):
        base = cand.get('id') or (cand.get('prefix', '') + slug(cand.get('name'))).lower()
        if not base: return None
        if cand.get('id') or base not in self.places: return base
        n = 2
        while '%s%d' % (base, n) in self.places: n += 1
        return '%s%d' % (base, n)

    @staticmethod
    def undated(p):
        """The source entries of a place with no date (`at`, an ISO day): every entry records the day the page was read (#1662)."""
        return [x for x in (p.get('sources') or []) if not re.match(r'^\d{4}-\d{2}-\d{2}$', str(x.get('at') or ''))]

    # --- checks
    def check_place(self, p):
        """Problems with a place as it would be written (empty = ok)."""
        errs = []
        pid = p.get('id') or ''
        if not ID_RE.match(pid): errs.append('id %r is not lowercase letters and digits' % pid)
        for k in ('name', 'short', 'kind'):
            if not p.get(k): errs.append('no %s' % k)
        if not isinstance(p.get('lat'), (int, float)) or not isinstance(p.get('lon'), (int, float)) or not (-90 <= p['lat'] <= 90 and -180 <= p['lon'] <= 180): errs.append('the point is not a latitude and longitude')
        if not p.get('imgwiki'): errs.append('no Wikipedia article (imgwiki)')
        import placetext; errs += placetext.problems(p)   # #1941: where the text of an auto-built place came from
        import placesummary; errs += placesummary.problems(p)   # #1969: the park summary and its source
        nodes = p.get('nodes') or []
        pilot = p.get('stage') == 'pilot'; lo_nodes = contracts.PLACE_PILOT_MIN_NODES if pilot else contracts.PLACE_MIN_NODES; lo_sp = contracts.PLACE_PILOT_MIN_SPECIES if pilot else 10
        if len(nodes) < lo_nodes: errs.append('food web too small: %d nodes, at least %d' % (len(nodes), lo_nodes))
        ids = [n.get('id') for n in nodes]
        if len(set(ids)) != len(ids): errs.append('two nodes share an id')
        if p.get('tip') and (p['tip'].get('id') not in set(ids)): errs.append('tip.id not a node')   # the validator's rule (build/validate.py), kept at the one door
        try:
            import species
            if not hasattr(self, '_stab'): self._stab = species.table(self.root)
            nsp = sum(1 for n in species.join(json.loads(json.dumps(p)), self._stab).get('nodes') or [] if not n.get('cat'))
            if not lo_sp <= nsp <= 34: errs.append('species count %d outside %d-34 (build/validate.py)' % (nsp, lo_sp))   # the validator's range (#1378): a change that leaves it is refused here, not by the gate
        except (KeyError, TypeError, ValueError, SystemExit): pass   # a node without a row is reported above
        roled = sorted(n.get('id') for n in nodes if n.get('cat') and (self.tab.get(n.get('sp')) or {}).get('sk') in ('taxon', 'group'))
        if roled: errs.append('a species node carries a role label (cat): %s; only soil, sun, water and similar rows have one (13 Dec, #1600)' % ', '.join(map(str, roled[:5])))
        if not pilot:   # a pilot species row (no picture needed) may only be used by a pilot place (owner 12 Dec, #1443)
            bad = sorted({n.get('sp') for n in nodes if (self.tab.get(n.get('sp')) or {}).get('stage') == 'pilot'})
            why = {x: self.rows.main_problems(x) for x in bad}   # a pilot row that meets every main rule is promoted with the place (owner 13 Dec): one definition, lib/rows.py main_problems
            blocked = [x for x in bad if why[x]]
            if blocked: errs.append('a main place may not use pilot species rows that are not ready for main: %s' % '; '.join('%s (%s)' % (x, ', '.join(why[x])) for x in blocked[:5]))
        for n in nodes:
            if not n.get('sp'): errs.append('node %s has no species row (sp)' % n.get('id'))
            elif n['sp'] not in self.tab: errs.append('node %s: %s is not a species row' % (n.get('id'), n['sp']))
            if n.get('name') or n.get('wiki'): errs.append('node %s has its own name or page: a node is its row (docs/NODE-IDENTITY.md)' % n.get('id'))
        known = set(ids)
        for a, b in ((r[0], r[1]) for r in (p.get('raw') or []) if len(r) >= 2):
            if a not in known or b not in known: errs.append('link %s -> %s names a node the place does not have' % (a, b))
        sp = {n.get('id'): n.get('sp') for n in nodes}
        for r in (p.get('raw') or []):   # #1410: a link the taxonomy shows cannot be right
            why = len(r) >= 2 and admission.implausible_link(self._tax().get(sp.get(r[0])), self._tax().get(sp.get(r[1])))
            if why: errs.append('link %s -> %s: %s' % (r[0], r[1], why))
        for r in (p.get('raw') or []):   # D6: an obligate scavenger only scavenges
            if len(r) >= 2 and (len(r) < 3 or r[2] != 's') and contracts.obligate_scavenger(self._tax().get(sp.get(r[1]))):
                errs.append('link %s -> %s: %s is an obligate scavenger, so the link is scavenged (kind s), not eaten (D6)' % (r[0], r[1], sp.get(r[1])))
        return errs

    def admission(self, p, has_picture=None):
        """What keeps a place off the main app (docs/PROMOTION.md, DATA-RULES P7): the floors, a record behind every link. `lib/admission.py` is the one function.
        The place is first joined with the shared tables, as the build reads it (a node's trophic level from its row, the evidence the table holds beyond the place's own `ev`)."""
        import species
        if not hasattr(self, '_stab'): self._stab = species.table(self.root)
        try: full = species.join(json.loads(json.dumps(p)), self._stab)
        except (KeyError, TypeError, ValueError, SystemExit): full = p   # a place with a node that has no row is refused by check_place; here it only means the join cannot run
        if has_picture is None: has_picture = admission.pictured(full, self.root)   # a stored picture is a floor for main (owner 11 Dec, #1524); the plain icon no longer counts
        return admission.problems(full, lambda n: n.get('tl') or 0, pilot=full.get('stage') == 'pilot', has_picture=has_picture)   # bad data is refused everywhere; the floors only for a place that is not pilot (owner 8 Dec)

    def _tax(self):
        if not hasattr(self, '_taxo'):
            self._taxo = {sid: r['tax'] for sid, r in (self._stab if hasattr(self, '_stab') else species.table(self.root)).items() if r.get('tax')}   # each species row's own match (#1802)
        return self._taxo

    # --- add
    def ensure(self, cand, gather, ledger=None, now=None, dry=False, override=False):
        """Add a place whole or not at all. `cand` = {name, lat, lon, wiki, prefix?, id?, ...}. Returns the result shape of the module docstring."""
        day = now or datetime.date.today(); key = cand.get('wiki') or cand.get('name')
        ident = self.identify(cand, override)
        if ident['status'] == 'exists':
            return _res('add', 'exists', ident['id'], dry, {'identity': {'result': 'found', 'detail': 'place %s (same %s)' % (ident['id'], ident['by'])}})
        if ident['status'] == 'conflict':
            steps = {'identity': {'result': 'missing', 'detail': 'conflict with %s (%s)' % (', '.join(ident['ids']), ident['by'])}}
            self._refuse(ledger, key, steps, 'duplicate', day, dry)
            return _res('add', 'refused', None, dry, steps, 'duplicate')
        if not str(cand.get('pinsrc') or '').strip():   # owner 15 Dec (#1662): no place without where its map point came from
            steps = {'pin': {'result': 'missing', 'detail': 'the map point has no source (pinsrc)'}}
            return _res('add', 'refused', None, dry, steps, 'pin', ['a new place needs the source of its map point (pinsrc)'])
        import place_inputs
        if not place_inputs.pin_ok(cand['pinsrc']):   # #2395: refused here, not after a whole run at the data check
            return _res('add', 'refused', None, dry, {'pin': {'result': 'missing', 'detail': 'the map point source is not a link'}}, 'pin', ['pinsrc must be a link (or `unknown`, `region`), not %r' % str(cand['pinsrc'])])
        pid = self.new_id(cand)
        if not pid or not ID_RE.match(pid):
            steps = {'identity': {'result': 'missing', 'detail': 'no usable id for %r' % cand.get('name')}}
            self._refuse(ledger, key, steps, 'id', day, dry)
            return _res('add', 'refused', None, dry, steps, 'id')
        steps, place, commit = gather(cand, pid)
        steps = {'identity': {'result': 'found', 'detail': 'new'}, 'id': {'result': 'found', 'detail': pid}, **steps}
        ok = ('found', 'dry') if dry else ('found',)   # 'dry': a step that needs a paid call (the story) is not made in a dry run, and is not a failure there
        failed = [s for s in contracts.PLACE_REQUIRED if steps.get(s, {}).get('result') not in ok]
        if failed:
            self._refuse(ledger, key, steps, failed[0], day, dry)
            return _res('add', 'refused', None, dry, steps, failed[0])
        place = dict(place or {}); place['id'] = pid
        errs = self.check_place(place)
        if place.get('auto') and any(place.get(k) for k in ('blurb', 'tip', 'notes')) and not place.get('textFrom'): errs.append('a new auto-built place needs `textFrom` (the rule and day that made its blurb, tip and notes, #1941)')
        if self.undated(place): errs.append('a new place needs the day each source was read (`at` on every entry of sources, #1662): %s' % ', '.join(str(x.get('title')) for x in self.undated(place)[:3]))
        held = sorted(self.by_article.get(_norm(place.get('imgwiki')), []))   # the article is found by the gather, so the duplicate test on it happens here, before anything is written
        if held:
            steps['identity'] = {'result': 'missing', 'detail': 'conflict with %s (article %r is theirs)' % (', '.join(held), place.get('imgwiki'))}
            self._refuse(ledger, key, steps, 'duplicate', day, dry)
            return _res('add', 'refused', None, dry, steps, 'duplicate')
        if errs:
            steps['place'] = {'result': 'missing', 'detail': '; '.join(errs)}
            self._refuse(ledger, key, steps, 'place', day, dry)
            return _res('add', 'refused', None, dry, steps, 'place', errs)
        adm = self.admission(place, has_picture=(steps.get('picture') or {}).get('result') == 'found')   # an add writes its picture with the place (commit), so its step result stands for it
        if adm:
            steps['admission'] = {'result': 'missing', 'detail': '; '.join(adm)}
            self._refuse(ledger, key, steps, 'admission', day, dry)
            return _res('add', 'refused', None, dry, steps, 'admission', adm)
        steps['admission'] = {'result': 'found', 'detail': 'floors and link evidence met'}
        if not dry:
            commit(); self._promote_used(place); self._write(pid, place)
            import place_inputs; pi = place_inputs.PlaceInputs(self.root); pi.set_pin(pid, str(cand['pinsrc']).strip(), place.get('lat'), place.get('lon')); pi.commit()   # with the place, never later
            if ledger is not None: ledger.clear(key); ledger.commit()
        return _res('add', 'added', pid, dry, steps)

    def _promote_used(self, place):
        """The pilot rows a main place uses become main rows, through the row writer; check_place has already refused a row that is not ready."""
        if place.get('stage') == 'pilot': return
        for x in sorted({n.get('sp') for n in place.get('nodes') or []}):
            if (self.tab.get(x) or {}).get('stage') == 'pilot': self.rows.update(x, {'stage': None})

    def _write(self, pid, place):
        """The place file: written last, after the files that belong to it, atomically."""
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.path(pid) + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(place, f, ensure_ascii=False)
        os.replace(tmp, self.path(pid))
        self.places[pid] = place; self._index()

    @staticmethod
    def _refuse(ledger, key, steps, reason, day, dry):
        if ledger is not None and not dry: ledger.record(key, steps, reason, day); ledger.commit()

    def _only_drops_unsourced_links(self, old, new):
        """True when the change only removes (1) feeding links that had no evidence (no `ev` entry, or code `a`) and (2) nodes that have no link left at all, and changes nothing else about the web."""
        ro = [tuple(r[:2]) for r in old.get('raw') or []]; rn = {tuple(r[:2]) for r in new.get('raw') or []}
        gone = [k for k in ro if k not in rn]
        on = {n['id']: n for n in old.get('nodes') or []}; nn = {n['id']: n for n in new.get('nodes') or []}
        dropped = [i for i in on if i not in nn]
        if not gone and not dropped: return False
        if any(nn.get(i) != on[i] for i in nn) or any(i not in on for i in nn): return False
        touched = {x for r in new.get('raw') or [] for x in r[:2]}
        if any(i in touched for i in dropped): return False               # a dropped node must have no link left
        if len(rn) != len(set(ro)) - len(set(gone)): return False
        import species
        if not hasattr(self, '_stab'): self._stab = species.table(self.root)
        try: ev = species.join(json.loads(json.dumps(old)), self._stab).get('ev') or {}   # the evidence as the build reads it: the place's own plus the shared table's
        except (KeyError, TypeError, ValueError, SystemExit): return False
        return all('%s>%s' % k not in ev or (ev['%s>%s' % k] or [''])[0] == 'a' for k in gone)

    # --- update

    def _area_problems(self, old, new, area):
        """Species a change adds to a place need evidence that they occur in its area (#1450, Rule 1). `area` is 'search' (the species came from a search of the area, as regenerate does) or {species row: evidence}, the evidence being 'gbif' (a sighting within 25 km, `regenerate id:check` `far`) or an English Wikipedia address that says it. Returns the problems, empty when every added species has some."""
        import place_inputs
        added = sorted(set(place_inputs.species_of(new, self.tab)) - set(place_inputs.species_of(old, self.tab)))
        if not added or area == 'search': return []
        ev = area if isinstance(area, dict) else {}
        return ['%s: no evidence that it occurs in the area (give area: {"%s": a GBIF record id gbif:<key>:<shape>:<occurrence id>, or an en.wikipedia.org address})' % (x, x) for x in added if not place_inputs._evidence_ok(ev.get(x))]

    def _record_area(self, place, area, old_sp):
        """Write the evidence for the species just added to data/place_inputs/<id>.json (#1453)."""
        import place_inputs
        added = sorted(set(place_inputs.species_of(place, self.tab)) - old_sp)
        if not added: return
        import place_inputs
        pi = place_inputs.PlaceInputs(self.root); pi.add_area(place['id'], {x: ('search' if area == 'search' else area[x]) for x in added}); pi.commit()

    def without(self, pid, sids):
        """(changes, error): the nodes, links and evidence of place `pid` with every node of the species rows `sids` taken out, as `update` takes them (owner 13 Dec: one place for this, used by the species job that moves a row to pilot and by the swap of a genus row). A node that was linked and is left with no link goes too (N3: every node is linked), and a species that is the place's tip cannot go: the error says so and nothing is changed."""
        e = self.places.get(pid)
        if e is None: return None, 'no place %r' % pid
        drop = {n['id'] for n in e.get('nodes') or [] if n.get('sp') in set(sids)}
        if not drop: return {}, None
        if (e.get('tip') or {}).get('id') in drop: return None, 'the tip of %s is this species: it cannot leave the place' % pid
        raw = [r for r in e.get('raw') or [] if r[0] not in drop and r[1] not in drop]
        was = {x for r in e.get('raw') or [] for x in r[:2]}   # a node that had no link before is not this job's to judge
        while True:   # a node whose only links were to the dropped ones is left with none, so it goes too: a consumer whose only recorded food left, a resource that only fed the dropped plant
            linked = {x for r in raw for x in r[:2]}; lone = {n['id'] for n in e['nodes'] if n['id'] not in drop and n['id'] in was and n['id'] not in linked}
            if not lone: break
            drop |= lone; raw = [r for r in raw if r[0] not in drop and r[1] not in drop]
        if (e.get('tip') or {}).get('id') in drop: return None, 'the tip of %s would be left with no link: it cannot stay in the place' % pid
        for cat in ('abiotic', 'decomp'):   # build/validate.py (#1138): a place keeps a sun-or-water node and a decomposer node; a resource whose only links were to the dropped plants must not take the last one with it
            had = [n for n in e['nodes'] if (self.tab.get(n.get('sp')) or {}).get('cat') == cat]
            if had and all(n['id'] in drop for n in had): return None, 'taking these out would leave %s with no %s node (a resource only fed them): it stays as it is' % (pid, cat)
        return {'nodes': [n for n in e['nodes'] if n['id'] not in drop], 'raw': raw,
                'ev': {k: v for k, v in (e.get('ev') or {}).items() if k.split('>')[0] not in drop and k.split('>')[-1] not in drop}}, None

    def drop_species(self, pid, sids, dry=False):
        """Take the species rows `sids` out of one place (the swap of a genus row, once its replacement has joined). Refused, with nothing written, when the place would get worse (a floor, a link, a tip)."""
        ch, err = self.without(pid, sids)
        if err: return _res('update', 'refused', pid, dry, reason='drop', errors=[err])
        if not ch: return _res('update', 'unchanged', pid, dry)
        return self.update(pid, ch, dry=dry)

    def hold_unsupported(self, pid, dry=False, keep=frozenset()):
        """Take the species with no evidence out of one place and keep them in data/held/<id>.json with their nodes and links (owner 14 Dec, #1601: a missing record is not proof of absence, so the listing is held, not thrown away). Only a place with an outline (the others are not yet checked). All or nothing: refused when the place would break a rule. A held species comes back when regenerate finds a record and a sourced link for it."""
        e = self.places.get(pid)
        if e is None: return _res('hold', 'refused', pid, dry, reason='no such place', errors=['no place %r' % pid])
        if not os.path.exists(os.path.join(self.root, 'data', 'outlines', pid + '.json')): return _res('hold', 'refused', pid, dry, reason='outline', errors=['no outline, so the place is not yet checked'])
        import place_inputs
        area = (place_inputs.PlaceInputs(self.root).recs.get(pid) or {}).get('area') or {}
        sids = [x for x in place_inputs.species_of(e, self.tab) if area.get(x) is None]
        if not sids: return _res('hold', 'unchanged', pid, dry)
        if len(sids) >= 5 and len(sids) == len(set(place_inputs.species_of(e, self.tab))):   # not one species found in the whole area is a search that failed (the Amazon, 23 Dec), not a place with no species
            return _res('hold', 'refused', pid, dry, reason='search', errors=['no species of %s has a record: the search is suspect, nothing is held' % pid])
        sids = [x for x in sids if x not in keep]   # not shown to be absent: the search failed, or found a record (#2476)
        if not sids: return _res('hold', 'unchanged', pid, dry)
        ch, err = self.without(pid, sids)
        if err: return _res('hold', 'refused', pid, dry, reason='drop', errors=[err])
        old = json.loads(json.dumps(e)); r = self.update(pid, ch, dry=dry)
        if r['status'] != 'updated': return dict(r, op='hold')
        kept = {n['id'] for n in ch['nodes']}; gone = [n for n in old['nodes'] if n['id'] not in kept]
        if not dry: self.keep(pid, gone, old.get('raw') or [], old.get('ev') or {})
        return dict(r, op='hold', held=len(gone))

    def keep(self, pid, gone, raw, ev):
        """Record the nodes `gone` from one place, with their links and evidence, in data/held/<id>.json, so they can come back (#1601, #1544). `raw` and `ev` are the place's before the removal; only what touches a gone node is kept."""
        if not gone: return
        f = os.path.join(self.root, 'data', 'held', pid + '.json'); os.makedirs(os.path.dirname(f), exist_ok=True)
        was = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {'nodes': [], 'raw': [], 'ev': {}}
        out = {n['id'] for n in gone}
        was['nodes'] = [n for n in was['nodes'] if n['id'] not in out] + gone
        was['raw'] += [x for x in raw if (x[0] in out or x[1] in out) and x not in was['raw']]
        was['ev'].update({k: v for k, v in ev.items() if k.split('>')[0] in out or k.split('>')[-1] in out})
        _write_json(f, was)

    def update(self, pid, changes, dry=False, area=None):
        if pid not in self.places: return _res('update', 'refused', pid, dry, reason='no such place', errors=['no place %r' % pid])
        changes = dict(changes); pinsrc = str(changes.pop('pinsrc', '') or '').strip()   # recorded in data/place_inputs/, not in the place file
        dropstory = bool(changes.pop('dropstory', None))   # 'yes': the story and its "why it matters" come off the place (a flagged story, #1438); the story job writes a new one from the page
        storysrc = bool(changes.pop('storysrc', None))   # 'yes': record the place's own Wikipedia article as the source of its story (#1898); recorded in data/place_inputs/ too
        nosrc = bool(changes.pop('dropstorysrc', None))   # 'yes': take off a story's source page that was never read (no article existed); the story stays
        bad = [k for k in changes if k not in EDITABLE]
        if bad: return _res('update', 'refused', pid, dry, reason='field', errors=['%s cannot be changed (the id never changes)' % ', '.join(bad)])
        new = dict(self.places[pid]); new.update(changes)
        if dropstory: new.pop('story', None); new.pop('matters', None)
        moved = (new.get('lat'), new.get('lon')) != (self.places[pid].get('lat'), self.places[pid].get('lon'))
        if pinsrc:
            import place_inputs
            if not place_inputs.pin_ok(pinsrc): return _res('update', 'refused', pid, dry, reason='pin', errors=['pinsrc must be a link (or `unknown`, `region`), not %r' % pinsrc])
        if moved and not pinsrc: return _res('update', 'refused', pid, dry, reason='pin', errors=['a moved map point needs its source (pinsrc)'])
        far = moved and _km(self.places[pid], new) > FAR_KM
        if far and new.get('stage') != 'pilot': return _res('update', 'refused', pid, dry, reason='pin', errors=['a map point moved over %d km takes the place to pilot (stage)' % FAR_KM])
        if storysrc and not new.get('story'): return _res('update', 'refused', pid, dry, reason='story', errors=['the place has no story to give a source'])
        if new == self.places[pid] and not pinsrc and not storysrc and not nosrc: return _res('update', 'unchanged', pid, dry)
        errs = self.check_place(new)
        old = self.places[pid]
        if new.get('auto') and 'textFrom' not in changes and any(new.get(k) != old.get(k) for k in ('blurb', 'tip', 'notes')): errs.append('a change to the blurb, tip or notes of an auto-built place needs `textFrom` (rule and day) in the same change (#1941)')
        if len(self.undated(new)) > len(self.undated(self.places[pid])): errs.append('a source entry with no date (`at`, the day the page was read) cannot be added (#1662)')
        art = _norm(new.get('imgwiki'))
        other = sorted(x for x in self.by_article.get(art, []) if x != pid)
        if other: errs.append('the article %r is already the article of %s' % (new.get('imgwiki'), ', '.join(other)))
        if errs: return _res('update', 'refused', pid, dry, reason='place', errors=errs)
        import place_inputs; old_sp = set(place_inputs.species_of(self.places[pid], self.tab))
        import outline_check as oc
        of = os.path.join(self.root, 'data', 'outlines', pid + '.json')
        into = far and os.path.exists(of) and oc.inside(new.get('lon'), new.get('lat'), json.load(open(of)).get('r') or [])   # a rough point moved into the place's own outline: the area is the outline, so it is the same place (#1443, owner 28 Dec)
        elsewhere = far and not into
        base = dict(self.places[pid], nodes=[]) if elsewhere else self.places[pid]   # another area: every species needs a record from it (#2390)
        if elsewhere and old_sp and set(place_inputs.species_of(new, self.tab)) and area == 'search': area = None
        errs = self._area_problems(base, new, area)
        if errs: return _res('update', 'refused', pid, dry, reason='area', errors=errs)
        un = 0
        if self.places[pid].get('stage') == 'pilot' and new.get('stage') != 'pilot':   # a place enters main only when every one of its species has a record that it occurs in the area (owner 17 Dec, #1599; a genus row with none is one of them)
            brought = {x for x, v in area.items() if place_inputs._evidence_ok(v)} if isinstance(area, dict) else set()   # evidence that comes with this very change counts
            un = admission.unevidenced(new, self.root, self.tab, extra=brought)
        before = set(self.admission(self.places[pid])); worse = [w for w in self.admission(new) if w not in before and not _improved(w, before)]
        if worse and self._only_drops_unsourced_links(self.places[pid], new):   # removing links that had no source is never "making it worse" (#1326): the floor it then misses is the place's own gap to repair, and fewer unsourced links is not a new problem
            kind = lambda w: 'unsourced' if w.endswith('without evidence') else w.split(' ')[0]
            seen = {kind(w) for w in before} | {'links', 'species', 'plants'}; worse = [w for w in worse if kind(w) not in seen]
        if un: worse.append('%d species without area evidence' % un)
        if worse and not elsewhere: return _res('update', 'refused', pid, dry, reason='admission', errors=worse)   # far: the old web's floors were met with another area's species
        if self.places[pid].get('stage') == 'pilot' and new.get('stage') != 'pilot' and not os.path.exists(os.path.join(self.root, 'data', 'outlines', pid + '.json')):   # a species is verified against the outline, so a place enters main only with one (#1617)
            return _res('update', 'refused', pid, dry, reason='outline', errors=['a place needs an outline to enter main'])
        if self.places[pid].get('stage') == 'pilot' and new.get('stage') != 'pilot':   # sourced before it moves (owner 22 Dec, #2122), held here too and not only by the callers (owner 25 Dec); places already on main are not re-judged on edits
            un_src = admission.unsourced(new, self.root)
            if un_src: return _res('update', 'refused', pid, dry, reason='admission', errors=['not sourced: %s' % w for w in un_src])
        if new.get('stage') == 'pilot' and self.places[pid].get('stage') != 'pilot':   # the main build draws every main journey, so its stops stay on main (#1617)
            js = self.journeys_ending_in(pid, main_only=True)
            if js: return _res('update', 'refused', pid, dry, reason='journey', errors=['main journeys stop in this place: %s (change them first)' % ', '.join(js)])
        if not dry:
            if far:
                pi = place_inputs.PlaceInputs(self.root)
                if pi.recs.get(pid, {}).pop('area', None) is not None: pi.commit()
            self._promote_used(new); self._write(pid, new); self._record_area(self.places[pid], area, set() if elsewhere else old_sp)
            if pinsrc:
                import place_inputs; pi = place_inputs.PlaceInputs(self.root); pi.set_pin(pid, pinsrc, new.get('lat'), new.get('lon')); pi.commit()
            if dropstory and 'story' not in new:
                import place_inputs; pi = place_inputs.PlaceInputs(self.root); pi.drop_story(pid); pi.commit()
            if nosrc:
                import place_inputs; pi = place_inputs.PlaceInputs(self.root); pi.drop_story_from(pid); pi.commit()
            if storysrc:
                import place_inputs; pi = place_inputs.PlaceInputs(self.root)
                page, rev, day = _source_read(new, new.get('imgwiki'))   # the page, version and day the place's own source entry records (#1795): a pointer, no text
                if not pi.set_story_from(pid, page or new.get('imgwiki'), now=day, rev=rev): return _res('update', 'refused', pid, dry, reason='story', errors=['the place has no article to name as the source of its story'])
                pi.commit()
        return _res('update', 'updated', pid, dry)

    # --- delete
    def journeys_ending_in(self, pid, main_only=False):
        d = os.path.join(self.root, 'data', 'journeys'); out = []
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if not f.endswith('.json') or f in ('config.json', 'links.json', 'pilot-order.json'): continue
            try: j = json.load(open(os.path.join(d, f), encoding='utf-8'))
            except (OSError, ValueError): continue
            if main_only and isinstance(j, dict) and j.get('stage') == 'pilot': continue
            if isinstance(j, dict) and any(e.get('eco') == pid for e in journeys.network(j)[0]): out.append(j.get('id') or f[:-5])
        return out

    def delete(self, pid, reason='', dry=False):
        if pid not in self.places: return _res('delete', 'refused', pid, dry, reason='no such place', errors=['no place %r' % pid])
        if not reason: return _res('delete', 'refused', pid, dry, reason='reason', errors=['a delete needs a reason'])
        js = self.journeys_ending_in(pid)
        if js: return _res('delete', 'kept', pid, dry, reason='journey', errors=['journeys end in this place: %s (change them first)' % ', '.join(js)])
        if dry: return _res('delete', 'removed', pid, dry)
        os.remove(self.path(pid)); self.places.pop(pid); self._index()
        for rel in (('data', 'outlines', pid + '.json'), ('data', 'outline-records', pid[:2], pid + '.json'), ('data', 'held', pid + '.json'), ('photos', 'places', pid + '.jpg'), ('photos', 'places-lg', pid + '.webp')):
            p = os.path.join(self.root, *rel)
            if os.path.exists(p): os.remove(p)
        od = os.path.join(self.root, 'data', 'order')
        for f in sorted(os.listdir(od)) if os.path.isdir(od) else []:
            p = os.path.join(od, f); ids = json.load(open(p))
            if pid in ids: json.dump([i for i in ids if i != pid], open(p, 'w'))
        import place_pics; rp = place_pics.record_path(self.root, pid)   # the place's own picture record (#2020)
        if os.path.exists(rp): os.remove(rp)
        for rel in LISTS:
            p = os.path.join(self.root, *rel)
            if os.path.exists(p):
                d = json.load(open(p))
                if isinstance(d, dict) and pid in d: d.pop(pid); _write_json(p, d)   # the lists' own writer and format
        import place_inputs; pi = place_inputs.PlaceInputs(self.root)
        if pid in pi.recs: pi.recs.pop(pid); pi.commit()
        return _res('delete', 'removed', pid, dry)
