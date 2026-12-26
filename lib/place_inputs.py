#!/usr/bin/env python3
"""place_inputs.py: what a place's derived data was built from (#887 step 5b; docs/DATA-PLAN.md principle 4 "derived data records its inputs").

One record per place, `data/place_inputs/<place id>.json`, written only here (one file each since #1562, so two data branches that change different places never clash; before that one file `data/place_inputs.json`): {"web": {...}, "story": {...}, ...}.
  web    the food web as the place file holds it: `nodes` (hash of the sorted node id and species id pairs), `links` (hash of the sorted eating links), `n` and `l` (their counts), `at` (when it was stamped).
         stamp() is called by `build/species.py pack` at the end, so a place whose nodes or links changed without pack having run (a hand edit, a job that skipped it) no longer matches its record: check() fails.
  species the species rows the place had when it was first stamped (the baseline, #1453) and `area`, {species row: evidence} for each species added since (`gbif`, an en.wikipedia.org address or `search`, written by lib/places.py `update`): a species that is in a place, not in its baseline and without evidence fails the gate (Rule 1). A place with no `species` yet is not checked; the first pack after this change stamps every place.
  story  how the story and "why it matters" were made (#1301, owner 2 Dec: no research text is kept, and a hash of it proved little): `at` (the date), `writer` and `judge` (the models; the judge passed the draft against its research text).
         It is written by jobs/addplace.py and jobs/story_batch.py, the only two ways a story enters, so a story with no record did not go through the pipeline. One older record holds `research` (a hash) instead and stays valid.
A place with a story and no `story` record is an error once the count is above STORY_RECORD_LIMIT (a ratchet: the 342 stories from before the pipeline stay allowed, a new one without a record fails the gate, P6); under the limit it is a warning that the count can come down."""
import datetime, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
FILE = ('data', 'place_inputs.json')   # the old single file; only `split` reads it
DIR = ('data', 'place_inputs'); SKIP = ('links.json', 'order.json', 'species.json', 'bounds.json')
PLACE_TEXT_UNSOURCED_LIMIT = 0
PLACE_LIST_SOURCE_LIMIT = 0    # place source entries whose Wikipedia page is a list ("List of Missouri state parks"), not the place (#1982): a ratchet that only falls; jobs/deadlinks.py replaces any that appear
LIST_TITLE = re.compile(r'^Wikipedia:\s*(List|Lists|Index|Outline) of\b', re.I)
PLACE_SOURCE_UNDATED_LIMIT = 619   # source entries in the places' `sources` lists with no `at` (the day the page was read; 20 Dec, #1662): a ratchet, lowered as the re-check job dates the old ones (`unknown` counts as undated); a new entry needs its date
PARK_SUMMARY_LIMIT = 43   # main parks with no story and no `summary` (#1969; 61 on 22 Dec, 43 on 23 Dec): falls as parks get a story, a summary or a Wikipedia page; a warning (not an error)
STORY_SOURCE_LIMIT = 0   # places with a story and no `story.from` (the Wikipedia article it can be checked against and the day it was recorded; owner 20 Dec, #1898, #1662): a ratchet, lowered to 0 when the old stories have it; a new story gets it when it is written
NO_ARTICLE_LIMIT = 54   # stories written from a place's records with no Wikipedia article (`noArticle`; owner 23 Dec: keep them, fix them right away): only falls, no writer sets it, a new story needs its page
STORY_RECORD_LIMIT = 142   # P6: places with a story and no record of how it was made. 342 on 1 Dec, 142 on 23 Dec after the older-story judge (#1438); only falls
PIN_UNKNOWN_LIMIT = 43   # places whose map point source was recorded as `unknown` (jobs/pinsources.py checked three ways and none confirmed it; owner 17 Dec, #1662): a ratchet, lowered as they get sources
PIN_INSIDE_FALSE_LIMIT = 0   # places whose map point source says `the point lies inside the ... boundary` while the point is not inside that outline by lib/outline_check.inside (21 Dec, #1928): none today; a source that claims inside must be true
PIN_REGION_LIMIT = 13   # places whose map point is only where a large region is labelled (`region`; owner 14:49 19 Dec, #1845: a region has no point to source): a ratchet, a new one needs this number raised in a pull request
PIN_SOURCE_LIMIT = 1538   # places with no record of where their map point came from (owner 15 Dec, #1662): a ratchet, lowered as pins get sources; a new place always has one
NO_EVIDENCE_LIMIT = 481   # lowered 24 Dec after holding 205 listings with no record (owner, #1443). Was: owner 13 Dec ("tighten the validator"): species a place had when its baseline was stamped and that have no area evidence (no GBIF record near the place). 1,817 today across main and pilot (1,393 on main); a ratchet like STORY_RECORD_LIMIT: removals and evidence runs lower it (lower this number in the same pull request), a count above it fails, so no new unrecorded species can enter as "baseline".
BARE_EVIDENCE_LIMIT = 0   # area entries that are the bare word `search` (no record behind them): none today (#1519), so a data pull request that leaves one fails; a bare `gbif` is refused outright (it names no record), only `gbif:<key>:<shape>:<occurrence id>` or an en.wikipedia.org address counts


def false_inside(root, pins):
    """Place ids whose pin source says the point lies inside a boundary while it is not inside the place's outline (#1928). pins: [(pid, {lat, lon, src})]."""
    import outline_check
    out = []
    for pid, pin in pins:
        if 'the point lies inside the' not in str(pin.get('src') or ''): continue
        try: rings = json.load(open(os.path.join(root, 'data', 'outlines', pid + '.json'), encoding='utf-8')).get('r') or []
        except (OSError, ValueError): continue
        if rings and not outline_check.inside(pin.get('lon'), pin.get('lat'), rings): out.append(pid)
    return sorted(out)

def digest(obj):
    """A short stable hash of any JSON value."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()[:12]


def web_inputs(place):
    """The food web of a place file, as {nodes, links, n, l}: node id with species id, and the eating links."""
    nodes = sorted([n.get('id'), n.get('sp') or ''] for n in (place.get('nodes') or []) if isinstance(n, dict))
    links = sorted([str(x[0]), str(x[1])] for x in (place.get('raw') or []) if isinstance(x, (list, tuple)) and len(x) >= 2)
    return {'nodes': digest(nodes), 'links': digest(links), 'n': len(nodes), 'l': len(links)}


def species_of(place, tab=None):
    """The species rows a place's nodes name, sorted; with `tab` (the row table by id, lib/rows.py) only taxa count: a resource node (sunlight, rainfall, a decomposer community) is not a species and needs no evidence of occurring in the area."""
    return sorted({n.get('sp') for n in (place.get('nodes') or []) if isinstance(n, dict) and n.get('sp') and (tab is None or (tab.get(n['sp']) or {}).get('sk', 'taxon') == 'taxon')})


def _gbif_ok(v):
    """`gbif:<taxon key>:<shape>:<occurrence ID>`: the occurrence ID makes it verifiable at gbif.org/occurrence/<ID> (#1456)."""
    import re
    return bool(re.fullmatch(r'gbif:\d+:(outline|circle[0-9.]+):\d+', v))


def _evidence_ok(v):
    """Evidence a species occurs in a place's area: a full GBIF record id or an en.wikipedia.org address; the bare words `gbif` and `search` name no record and are refused (owner 13 Dec)."""
    return isinstance(v, str) and (v.startswith('https://en.wikipedia.org/') or _gbif_ok(v))


def area_of(root, pid):
    """{species row: evidence} stored for one place (its own file only, so a caller checking many places does not read them all)."""
    try:
        with open(os.path.join(root, *DIR, pid + '.json'), encoding='utf-8') as h: return (json.load(h) or {}).get('area') or {}
    except (OSError, ValueError): return {}


def _tab(root):
    try:
        import rows
        return rows.Rows(root).tab
    except Exception: return None


def places(root):
    d = os.path.join(root, 'data', 'places')
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith('.json') and f not in SKIP:
            try:
                with open(os.path.join(d, f), encoding='utf-8') as h: e = json.load(h)
            except (OSError, ValueError): continue
            if isinstance(e, dict) and e.get('nodes') is not None: yield f[:-5], e


def pin_ok(src):
    """A map-point source is a link we can follow, or `unknown`, or `region` (#1793). One rule for the writer and the data check (#2395)."""
    src = str(src or '').strip()
    return src in ('unknown', 'region') or src.startswith(('https://', 'http://'))


class PlaceInputs:
    def __init__(self, root=ROOT):
        self.root = root; d = os.path.join(root, *DIR); self.recs = {}
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if not f.endswith('.json'): continue
            try:
                with open(os.path.join(d, f), encoding='utf-8') as h: self.recs[f[:-5]] = json.load(h)
            except (OSError, ValueError): continue
        self._saved = {k: self._text(v) for k, v in self.recs.items()}   # what each file holds now, so commit writes only the places that changed

    @staticmethod
    def _text(rec): return json.dumps(rec, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n'

    def stamp_webs(self, now=None):
        """Record the web of every place whose nodes or links differ from the record (or have none); returns the ids changed. The date is when it changed, not when pack last ran."""
        today = (now or datetime.date.today()).isoformat(); changed = []; seen = set(); tab = _tab(self.root)
        for pid, e in places(self.root):
            seen.add(pid); w = web_inputs(e); old = (self.recs.get(pid) or {}).get('web') or {}
            if {k: old.get(k) for k in w} != w: self.recs.setdefault(pid, {})['web'] = dict(w, at=today); changed.append(pid)
            if 'species' not in (self.recs.get(pid) or {}): self.recs.setdefault(pid, {})['species'] = species_of(e, tab); changed.append(pid) if pid not in changed else None   # the baseline (#1453): the species a place already has need no evidence
        for pid in [i for i in self.recs if i not in seen]: self.recs.pop(pid)   # a place that no longer exists leaves no record
        return changed

    def set_pin(self, pid, source, lat, lon, now=None):
        """Where this place's map point came from (owner 14 Dec, #1662): a link or a named record, with the point it was given for."""
        self.recs.setdefault(pid, {})['pin'] = {'src': source, 'lat': lat, 'lon': lon, 'at': (now or datetime.date.today()).isoformat()}

    def add_area(self, pid, evidence):
        """Record the evidence that species added to a place occur in its area: {species row: 'gbif' | an en.wikipedia.org address | 'search'} (#1453)."""
        self.recs.setdefault(pid, {}).setdefault('area', {}).update(evidence)

    def set_story(self, pid, writer, judge, now=None, title=None, rev=None):
        """Record that a story was written by `writer` and passed by `judge` (model names). The research text is not kept. `title` is the place's Wikipedia article, the page the story was written from (#1898): it becomes the story's source."""
        day = (now or datetime.date.today()).isoformat()
        self.recs.setdefault(pid, {})['story'] = {'at': day, 'writer': writer, 'judge': judge}
        if title: self.set_story_from(pid, title, now, rev)

    def drop_story(self, pid):
        """The story record of a place whose story was taken off (#1438); the rest of the place's record stays."""
        r = self.recs.get(pid)
        if r is not None:
            r.pop('story', None)
            if not r: self.recs.pop(pid)

    def drop_story_from(self, pid):
        """A source page that was never read comes off the story record and the story is marked `noArticle`; who wrote and judged it stays."""
        s = (self.recs.get(pid) or {}).get('story')
        if s is not None: s.pop('from', None); s['noArticle'] = True

    def set_story_from(self, pid, title, now=None, rev=None):
        """The page a story can be checked against (#1898, #1662): the place's Wikipedia article and the day this was recorded. An older story has only this (no writer or judge was kept)."""
        import sourcelinks
        link = sourcelinks.link('wikipedia-title', title)
        if not link: return False
        self.recs.setdefault(pid, {}).setdefault('story', {})['from'] = {'src': link, 'at': (now or datetime.date.today()).isoformat()}
        self.recs[pid]['story'].pop('noArticle', None)
        if isinstance(rev, int) and rev > 0: self.recs[pid]['story']['from']['rev'] = rev   # the exact page version read (#1795: a pointer, no Wikipedia text is kept)
        return True

    def commit(self):
        d = os.path.join(self.root, *DIR); os.makedirs(d, exist_ok=True)
        for k in sorted(self.recs):
            t = self._text(self.recs[k])
            if self._saved.get(k) != t:
                with open(os.path.join(d, k + '.json'), 'w', encoding='utf-8') as h: h.write(t)
                self._saved[k] = t
        for k in [k for k in self._saved if k not in self.recs]:   # a place that no longer has a record
            try: os.remove(os.path.join(d, k + '.json'))
            except OSError: pass
            self._saved.pop(k)

    def stale_webs(self):
        """(place id, why) for each place whose food web no longer matches its record; 'no record' when it has none. Sorted."""
        out = []
        for pid, e in places(self.root):
            old = (self.recs.get(pid) or {}).get('web')
            if not old: out.append((pid, 'no record')); continue
            w = web_inputs(e)
            if {k: old.get(k) for k in w} != w: out.append((pid, 'nodes changed' if old.get('nodes') != w['nodes'] else 'links changed'))
        return out

    def check(self):
        """(errors, warnings). Errors: a food web that no longer matches its record, a record that is not a web or story record, a record for no place. Warnings: a story with no story record yet."""
        errs, warns = [], []
        if not os.path.isdir(os.path.join(self.root, *DIR)): return errs, warns   # nothing to check before the records exist
        ids = {pid for pid, _ in places(self.root)}
        import species
        tax = species.taxonomy(self.root)   # each species row's own match (#1802)
        try: renamed = json.load(open(os.path.join(self.root, 'data', 'species', 'taxonomy_renamed.json'), encoding='utf-8'))   # keys a row's taxon had before a rename (#1760)
        except (OSError, ValueError): renamed = {}
        for pid, why in self.stale_webs(): errs.append('%s: food web %s since its record in data/place_inputs/ (run: python3 build/species.py pack)' % (pid, why))
        for pid, r in sorted(self.recs.items()):
            if pid not in ids: errs.append('data/place_inputs/%s.json: not a place' % pid); continue
            w = r.get('web')
            if w is not None and not {'nodes', 'links', 'n', 'l', 'at'} <= set(w): errs.append('%s: web record is incomplete' % pid)
            sp = r.get('species')
            if sp is not None and not isinstance(sp, list): errs.append('%s: species baseline is not a list' % pid)
            a = r.get('area')
            if a is not None and not (isinstance(a, dict) and all(isinstance(v, str) and (v == 'search' or v.startswith('https://en.wikipedia.org/') or _gbif_ok(v)) for v in a.values())): errs.append('%s: area evidence is not a GBIF record (gbif:<key>:<shape>:<occurrence id>), `search` or an en.wikipedia.org address' % pid)
            for x, v in sorted((a or {}).items()) if isinstance(a, dict) else []:   # a stored GBIF record names the species' own taxon key (#1456)
                if isinstance(v, str) and v.startswith('gbif:') and _gbif_ok(v) and v.split(':')[1] not in {str((tax.get(x) or {}).get('key'))} | {str(k) for k in renamed.get(x, [])}: errs.append('%s: GBIF evidence for %s names taxon %s, not the species\' own key' % (pid, x, v.split(':')[1]))
            s = r.get('story')
            if s is not None and not (('at' in s and ({'writer', 'judge'} <= set(s) or 'research' in s)) or (s and set(s) <= {'from', 'noArticle'})): errs.append('%s: story record is incomplete (needs at, writer and judge)' % pid)
            f = (s or {}).get('from')
            if f is not None and not (isinstance(f, dict) and str(f.get('src') or '').startswith('https://en.wikipedia.org/wiki/') and re.match(r'^\d{4}-\d{2}-\d{2}$', str(f.get('at') or '')) and (f.get('rev') is None or (isinstance(f['rev'], int) and f['rev'] > 0))): errs.append('%s: the story source is not a Wikipedia link with a date (#1898)' % pid)
        tab = _tab(self.root)
        for pid, e in places(self.root):   # Rule 1 (#1453): a species added since the baseline needs area evidence
            r = self.recs.get(pid) or {}
            if not isinstance(r.get('species'), list): continue
            new = [x for x in species_of(e, tab) if x not in r['species'] and x not in (r.get('area') or {})]
            if new: errs.append('%s: species %s added with no evidence that they occur in the area (Rule 1, #1453): add them through lib/places.py with area evidence' % (pid, ', '.join(new[:5])))
        bare = sum(1 for r in self.recs.values() for v in ((r.get('area') or {}).values() if isinstance(r.get('area'), dict) else []) if v == 'search')
        if bare > BARE_EVIDENCE_LIMIT: errs.append('%d area entries are the bare word `search`, over the limit of %d: a species needs a GBIF record or an en.wikipedia.org address that names it (run data-regenerateplaces for the place)' % (bare, BARE_EVIDENCE_LIMIT))
        noev = sum(len([x for x in species_of(e, tab) if x in r['species'] and x not in (r.get('area') or {})]) for pid, e in places(self.root) for r in [self.recs.get(pid) or {}] if isinstance(r.get('species'), list))
        if noev > NO_EVIDENCE_LIMIT: errs.append('%d species have no evidence that they occur in their place, over the limit of %d: a baseline species with no record may only be removed, never added (#1453)' % (noev, NO_EVIDENCE_LIMIT))
        nopin = []
        for pid, e in places(self.root):
            pin = (self.recs.get(pid) or {}).get('pin')
            if not pin: nopin.append(pid)
            elif not (pin.get('src') and (pin.get('lat'), pin.get('lon')) == (e.get('lat'), e.get('lon'))): errs.append('%s: the map point is not the one its source was recorded for: a moved point needs its source (pinsrc, #1662)' % pid)
        unk = sum(1 for pid, e in places(self.root) if ((self.recs.get(pid) or {}).get('pin') or {}).get('src') == 'unknown')
        reg = sum(1 for pid, e in places(self.root) if ((self.recs.get(pid) or {}).get('pin') or {}).get('src') == 'region')
        notlink = sum(1 for pid, e in places(self.root) if (lambda p: p.get('src') and not pin_ok(p['src']))((self.recs.get(pid) or {}).get('pin') or {}))
        fi = false_inside(self.root, [(pid, self.recs[pid]['pin']) for pid, e in places(self.root) if (self.recs.get(pid) or {}).get('pin')])
        if len(fi) > PIN_INSIDE_FALSE_LIMIT: errs.append('%d places have a map point whose source says it lies inside the boundary while it does not (#1928), over the limit of %d: the writer and this check use one test (lib/outline_check.inside); first %s' % (len(fi), PIN_INSIDE_FALSE_LIMIT, ', '.join(fi[:5])))
        if reg > PIN_REGION_LIMIT: errs.append('%d places have a map point recorded as `region`, over the limit of %d (#1845): only a large region, not a place, has no point to source' % (reg, PIN_REGION_LIMIT))
        if notlink: errs.append('%d places have a map point whose source is not a link we can follow (#1793, owner rule 18 Dec: a check is not a source): record the link with pinsrc, or `unknown` (or `region` for a large region)' % notlink)
        if unk > PIN_UNKNOWN_LIMIT: errs.append('%d places have a map point recorded as `unknown`, over the limit of %d (#1662): give them a source (python3 jobs/pinsources.py --retry-unknown, or a moved point with pinsrc)' % (unk, PIN_UNKNOWN_LIMIT))
        if len(nopin) > PIN_SOURCE_LIMIT: errs.append('%d places have no record of where their map point came from, over the limit of %d (#1662): add places through jobs/addplace.py with pinsrc, move a point with pinsrc' % (len(nopin), PIN_SOURCE_LIMIT))
        nostory = []; nosrc = []; noart = []
        for pid, e in places(self.root):
            st = (self.recs.get(pid) or {}).get('story')
            if e.get('story') and (not st or set(st) <= {'from', 'noArticle'}): nostory.append(pid)   # a record with only the source page still has no record of how it was made (P6)
            if e.get('story') and not (st or {}).get('from'): (noart if (st or {}).get('noArticle') else nosrc).append(pid)
        if len(noart) > NO_ARTICLE_LIMIT: errs.append('%d place(s) have a story written with no article, over the limit of %d: find the article and write the story from it, first %s' % (len(noart), NO_ARTICLE_LIMIT, ', '.join(noart[:5])))
        elif noart: warns.append('%d place(s) have a story written with no article (limit %d), first %s' % (len(noart), NO_ARTICLE_LIMIT, ', '.join(noart[:5])))
        if len(nostory) > STORY_RECORD_LIMIT: errs.append('%d place(s) have a story and no record of how it was made, over the limit of %d (P6): stories enter only through jobs/addplace.py or jobs/story_batch.py, which record it. First: %s' % (len(nostory), STORY_RECORD_LIMIT, ', '.join(nostory[:5])))
        elif nostory: warns.append('%d place(s) have a story and no record of how it was made (limit %d, P6), first %s' % (len(nostory), STORY_RECORD_LIMIT, ', '.join(nostory[:5])))
        if len(nosrc) > STORY_SOURCE_LIMIT: errs.append('%d place(s) have a story and no source page, over the limit of %d (#1898): new stories get it from jobs/addplace.py and jobs/story_batch.py; older ones from data-updateplaces (storysrc), first %s' % (len(nosrc), STORY_SOURCE_LIMIT, ', '.join(nosrc[:5])))
        undated = sum(1 for pid, e in places(self.root) for x in (e.get('sources') or []) if not re.match(r'^\d{4}-\d{2}-\d{2}$', str(x.get('at') or '')))
        if undated > PLACE_SOURCE_UNDATED_LIMIT: errs.append('%d place source entries have no date, over the limit of %d (#1662): the job that writes an entry must set `at` (the day the page was read)' % (undated, PLACE_SOURCE_UNDATED_LIMIT))
        nosum = sum(1 for pid, e in places(self.root) if e.get('park') and not e.get('story') and not e.get('summary') and e.get('stage') != 'pilot')
        if nosum > PARK_SUMMARY_LIMIT: warns.append('%d main parks have no story and no summary, over %d (#1969): run data-updateplaces with what=summaries' % (nosum, PARK_SUMMARY_LIMIT))
        lists = sum(1 for pid, e in places(self.root) for x in (e.get('sources') or []) if LIST_TITLE.match(str(x.get('title') or '')))
        if lists > PLACE_LIST_SOURCE_LIMIT: errs.append('%d place source entries are a Wikipedia list page, not the place, over the limit of %d (#1982): a place cites its own article (jobs/deadlinks.py replaces them)' % (lists, PLACE_LIST_SOURCE_LIMIT))
        import placetext; tun, tbad = placetext.counts(self.root)
        if tbad: errs.append('%d auto-built place(s) have a wrong textFrom (#1941): see lib/placetext.py' % tbad)
        if tun > PLACE_TEXT_UNSOURCED_LIMIT: errs.append('%d auto-built places have text and no textFrom, over the limit of %d (#1941): the job that writes the text sets it (jobs/autogen.py does)' % (tun, PLACE_TEXT_UNSOURCED_LIMIT))
        return errs, warns


def evidence_counts(root=ROOT, only=None):
    """How the species placed in places stand on evidence (#1453, #1456), for the dashboard: every (place, species) pair of the places in `only` (all places when None), counted once by the best evidence it has. The `none` count is the one the validator limits (NO_EVIDENCE_LIMIT) when `only` is all places. Keys: pairs, species (the different species among them), gbif (a full GBIF record id), wikipedia (an en.wikipedia.org address), search (the bare word, no record), none (no area entry; the baseline species with nothing behind them), no_outline (the part of `none` in places with no outline: not yet checked, #1617)."""
    out = {'pairs': 0, 'species': 0, 'gbif': 0, 'wikipedia': 0, 'search': 0, 'none': 0, 'no_outline': 0}; pi = PlaceInputs(root); tab = _tab(root); seen = set()
    for pid, e in places(root):
        if only is not None and pid not in only: continue
        area = (pi.recs.get(pid) or {}).get('area') or {}; drawn = os.path.exists(os.path.join(root, 'data', 'outlines', pid + '.json'))
        for x in species_of(e, tab):
            out['pairs'] += 1; seen.add(x); v = area.get(x)
            if v is None: out['none'] += 1; out['no_outline'] += not drawn
            elif v == 'search': out['search'] += 1
            elif isinstance(v, str) and v.startswith('https://en.wikipedia.org/'): out['wikipedia'] += 1
            elif isinstance(v, str) and _gbif_ok(v): out['gbif'] += 1
            else: out['none'] += 1
    out['species'] = len(seen); return out


def prune_area(r):
    """Area evidence names species the place has (#1519): an entry for a species that no node of the place names any more (a row renamed to a uid, a species dropped or held) is a record about nothing, and a bare `search` among them counted against the limit. Removed whenever the records are written."""
    for pid, e in places(r.root):
        a = (r.recs.get(pid) or {}).get('area')
        if isinstance(a, dict):
            have = set(species_of(e))
            for k in [k for k in a if k not in have]: del a[k]


def stamp(root=ROOT):
    r = PlaceInputs(root); before = json.dumps(r.recs, sort_keys=True); changed = r.stamp_webs(); prune_area(r)
    if json.dumps(r.recs, sort_keys=True) != before or not os.path.isdir(os.path.join(root, *DIR)): r.commit()
    return changed


def split(root=ROOT):
    """One-off (#1562): write data/place_inputs/<id>.json from the old data/place_inputs.json, then remove it. Does nothing when the old file is not there."""
    p = os.path.join(root, *FILE)
    if not os.path.exists(p): return 0
    with open(p, encoding='utf-8') as h: old = json.load(h)
    r = PlaceInputs(root); r.recs = dict(old); r.commit(); os.remove(p)
    return len(old)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'check'
    if cmd == 'split': print('%d record(s) written, data/place_inputs.json removed' % split())
    elif cmd == 'stamp': print('%d food web record(s) written' % len(stamp()))
    else:
        e, w = PlaceInputs().check(); print('\n'.join(['error ' + x for x in e] + ['warn  ' + x for x in w]) or 'ok'); sys.exit(1 if e else 0)
