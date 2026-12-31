#!/usr/bin/env python3
"""addspecies.py: add species whole or not at all (docs/ADD-SPECIES.md). It composes the existing sources and writers; lib/species_rows.py decides who a candidate is, whether it may be added, and records refusals.
Usage: addspecies.py (--candidates file.json | --titles "Title one|Title two" --kind taxon|group|resource) [--latin "Name"]  (a taxon without --latin gets the taxon name of its Wikipedia page from Wikidata) [--tl N] [--dry] [--limit N] [--minutes N] [--out result.json] [--report report.md]   (run from the repository root)

A candidate is {wiki, kind, latin?, name?, tl?, ic?, cat?, desc?, gbif?}: the Wikipedia article, the kind of row, and what a row needs that no source can give (the trophic level of a taxon, the icon, the category of a resource). It carries nothing about places.
For every new candidate the steps run in this order and every one is recorded, whatever the others found:
  picture       lib/species_sources.SOURCES in order, the first accepted picture (licences of #421, a named author); a taxon or group gets the 96, 192 and 400 px copies, a resource the 192 px picture of photos/nodes (lib/node_photos.py)
  taxonomy      GBIF, as jobs/taxonomy.py (a taxon only; a doubtful match counts as missing and is not written to the review file: the refusal ledger holds it)
  summary       the first sentences of the Wikipedia page, as species.clean (required for every kind)
  conservation  Wikidata, as jobs/conservation.py (a taxon only; optional: never a reason to refuse)
A candidate with a required step missing (contracts.SPECIES_REQUIRED) is refused and written to data/ledger/species.json with every step's result; nothing else is written. When all are found the files are written first and the row last.
--dry does every lookup and writes nothing. The result of each candidate is {kind, status: added|exists|refused, id, dry, steps, reason}. Exit 2 when a source stopped the run (throttled or refused)."""
import datetime, json, os, re, sys, time, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'lib')); sys.path.insert(0, os.path.join(ROOT, 'build'))
import contracts, species, species_rows, creation_ledger
from place_photos import _write_json
from node_photos import NodePhotos, node_id
from species_photos import SpeciesPhotos

ICON_BY_TL = {1: 'grass', 2: 'quad', 3: 'quad', 4: 'hawk'}   # a default only: a candidate names its own icon; the dry run shows it and the pull request spot check covers it


class Stopped(Exception):
    """A source refused or throttled the run: nothing more is tried from it."""


def _dayiso(now): return (now or datetime.date.today()).isoformat()


NOT_SEARCHED = 'not searched, '   # a source that could not be asked (rate limit, failed request): the search is unfinished, which is not a "no picture" (#2421)


class Sources:
    """The real sources. Each method returns what it found and why not; none writes anything."""
    def __init__(self, picture_sources=None, get=None):
        import speciespictures as spp, species_sources as ss, wm
        self.spp = spp; self.ss = ss; self.wm = wm; self.get = get or wm.get; self.sources = picture_sources if picture_sources is not None else ss.SOURCES

    def picture(self, unit, kind):
        """({entry, small, copies, source}, trail) or (None, trail). trail = one line per source that was asked, for the ledger."""
        class W:   # a source asks `is_missing` to decide whether it applies to a species with no picture yet
            def is_missing(self, sid): return True
        trail = []
        for name, find, applies, _days in self.sources:
            if not applies(W(), unit): trail.append('%s: not for this kind' % name); continue
            try:
                for _u, r in find([unit]):
                    if r.kind == 'found':
                        entry, why = self.spp.vet(r.entry)
                        if entry is None: trail.append('%s: refused (%s)' % (name, why)); continue
                        small = self.spp.small(r.jpg)
                        if not small: trail.append('%s: the picture is not an image' % name); continue
                        entry = dict(entry, wiki=unit['title'])
                        need = ('medium',) if kind == 'resource' else ('medium', 'large')
                        copies, cwhy = self.spp.make_copies(entry, need, self.get)
                        return {'entry': entry, 'small': small, 'copies': copies, 'source': name, 'copy_note': cwhy}, trail + ['%s: found' % name]
                    trail.append('%s: %s%s' % (name, NOT_SEARCHED if r.kind == 'retry' else '', r.why))
            except RuntimeError as ex: raise Stopped('%s: %s' % (name, ex))
        return None, trail

    def taxonomy(self, cand):
        """(record, why). Pure GBIF: the same decision as jobs/taxonomy.py."""
        import taxonomy as tx
        row = {'latin': cand['latin'], 'tl': cand.get('tl', 0)}
        try:
            ok, rec = tx.classify(row, tx.lookup(row))
            if not ok and not rec['why'].startswith(('a producer matched an animal', 'a consumer matched', 'confidence')):
                ok2, rec2 = tx.pick(row, tx.by_name(row))
                if ok2: ok, rec = ok2, rec2
        except RuntimeError as ex: raise Stopped('GBIF: %s' % ex)
        return (rec, '') if ok else (None, rec['why'])

    def summary(self, title):
        """(clean text, raw extract, why): the first two sentences of the page after redirects, cleaned as species.about() does. When the sentence count gives an empty extract for a page that exists (Eleocharis macrostachya, 17 Dec, #1600),
        the same intro is asked for by length instead, so an extract that the sentence counter cannot split is still found."""
        raw = ''
        for count in ('exsentences=2', 'exchars=600'):
            d = self.wm.get('https://en.wikipedia.org/w/api.php?action=query&prop=extracts&exintro=1&explaintext=1&%s&redirects=1&format=json&titles=%s' % (count, urllib.parse.quote(title)))
            pages = ((d or {}).get('query') or {}).get('pages') or {}
            raw = next((p.get('extract', '') for p in pages.values() if 'missing' not in p), '')
            if (raw or '').strip(): break
        if not (raw or '').strip():   # still empty for a page that exists (Eleocharis macrostachya: its lead is built by a template the extracts service skips): the page summary service reads the rendered lead
            d = self.wm.get('https://en.wikipedia.org/api/rest_v1/page/summary/' + urllib.parse.quote(title.replace(' ', '_'), safe=''))
            if isinstance(d, dict) and d.get('type') == 'standard': raw = d.get('extract') or ''
        return summary_of(raw)

    def revision(self, title):
        """The revision id of the page the summary was read from (lib/speciessource.py, #1662); None when Wikipedia does not answer."""
        import speciessource as ss
        return ss.revision_of(self.wm.get, title)

    def latin(self, title):
        """The taxon name (Wikidata P225) of the item behind a Wikipedia page after redirects, or '' when the page has no item or the item no taxon name."""
        import rowtitles as rt
        d = self.wm.get('https://en.wikipedia.org/w/api.php?action=query&prop=pageprops&ppprop=wikibase_item&redirects=1&format=json&titles=' + urllib.parse.quote(title))
        pages = ((d or {}).get('query') or {}).get('pages') or {}
        qid = next((((p.get('pageprops') or {}).get('wikibase_item')) for p in pages.values() if 'missing' not in p), None)
        return rt.taxa_of([qid], self.wm.get).get(qid, '') if qid else ''

    def name_of(self, row):
        """(status, proposed name, why): what jobs/rowtitles.py says the row should be called, the same decision as the weekly check."""
        import rowtitles as rt
        try: _r, status, name, why = rt.decide([row], self.wm.get)[0]
        except RuntimeError as ex: raise Stopped('Wikidata: %s' % ex)
        return status, name or '', why

    def conservation(self, latin):
        """(entry, why) from Wikidata, as jobs/conservation.py."""
        import conservation as cv
        rows = cv.sparql(cv.query([latin]))
        if rows is None: return None, 'Wikidata did not answer'
        got = cv.parse(rows).get(latin.lower())
        return (got, '') if got else (None, 'no status on Wikidata')


def summary_of(raw):
    """(clean text, raw, why) from a Wikipedia extract; the same tests species.about() applies, so a summary this job accepts survives the next `species.py about`."""
    text = species.clean(raw)
    if not text: return None, raw, 'the page has no text'
    if len(text) <= 30: return None, raw, 'the text is too short'
    m = species.NOT_ABOUT.search(text)
    if m: return None, raw, 'the text is not about the species (a disambiguation page, a person or a place): it matched %r in "%s"' % (m.group(0), text[max(0, m.start() - 40):m.end() + 40])
    return text, raw, ''


def names_species(text, latin):
    """A binomial's summary must contain its species epithet as a whole word; a genus page or a neighbouring species' page never does (13 Dec, #1599). A name that is not a binomial passes."""
    parts = (latin or '').split()
    if len(parts) < 2: return True
    return re.search(r'\b%s\b' % re.escape(parts[-1]), text, re.I) is not None


def build_row(cand, sid, about, now=None):
    kind = cand['kind']
    row = {'latin': (cand.get('latin') or '') if kind != 'resource' else '', 'name': cand.get('name') or cand['wiki'], 'tl': cand.get('tl', 0 if kind == 'resource' else None),
           'wiki': cand['wiki'], 'desc': cand.get('desc', ''), 'ic': cand.get('ic'), 'sid': sid, 'sk': kind, 'about': about, 'src': 'addspecies', 'at': _dayiso(now)}
    if row['desc']: row['descFrom'] = {'rule': 'addspecies', 'at': _dayiso(now)}
    elif kind == 'taxon' and row['tl'] in (1, 2, 3, 4): row['descFrom'] = {'rule': 'role-v1', 'at': _dayiso(now)}   # no stored sentence: the page builds it from the role (lib/roledesc.py); the rule is recorded when the row is written, so main never needs a backfill (#2120, #2122)
    if kind == 'resource':
        row['cat'] = cand.get('cat'); row['ic'] = row['ic'] or ({'decomp': 'decomp'}.get(cand.get('cat')))
    else: row['ic'] = row['ic'] or ICON_BY_TL.get(row['tl'])
    if cand.get('badge'): row['badge'] = cand['badge']
    if kind == 'taxon' and cand.get('tlrule'): row['tlFrom'] = {'rule': cand['tlrule'], 'at': _dayiso(now)}   # the rule that set the level (#1662)
    if not cand.get('name'): row['nameFrom'] = {'src': 'wikipedia-title', 'link': 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(cand['wiki'].replace(' ', '_')), 'at': _dayiso(now)}   # the name is the page's own title: that is its source (#1799); a name passed in by hand has to be shown by a record, the recheck finds where
    return {k: v for k, v in row.items() if v is not None}


def make_gather(src, root, now=None):
    """The `gather(cand, sid)` lib/species_rows.SpeciesRows.ensure wants: runs every step but identity, writes nothing, returns (steps, row, commit)."""
    def gather(cand, sid):
        if cand.get('kind') == 'taxon' and cand.get('name') not in (None, cand['wiki']): cand = {k: v for k, v in cand.items() if k != 'name'}   # a passed-in name has no record of where it is shown, which fails the whole run (#2483): the page's title is used and checked like any other
        kind = cand['kind']; steps = {}; trail = []
        unit = dict(sid=sid, title=cand['wiki'], name=cand.get('name') or cand['wiki'], latin=cand.get('latin') or '', abiotic=cand.get('cat') == 'abiotic')
        pic, trail = src.picture(unit, kind)
        steps['picture'] = {'result': 'found', 'detail': '%s (%s, %s)' % (pic['source'], pic['entry'].get('l', ''), pic['entry'].get('a', ''))} if pic else {'result': 'missing', 'detail': 'no licensed picture; ' + '; '.join(trail)}
        if pic and pic['copy_note']: steps['picture']['detail'] += '; ' + pic['copy_note']
        if not pic and any(': ' + NOT_SEARCHED in t for t in trail): steps['picture']['retry'] = True
        tax = None
        if kind == 'taxon':
            tax, why = src.taxonomy(cand); steps['taxonomy'] = {'result': 'found', 'detail': '%s %s' % (tax.get('match'), tax.get('gname', ''))} if tax else {'result': 'missing', 'detail': why}
        else: steps['taxonomy'] = {'result': 'skipped', 'detail': 'taxon rows only'}
        text, raw, why = src.summary(cand['wiki'])
        # checked on the raw extract: cleaning drops "(Latin name)"
        if text and kind == 'taxon' and not names_species(raw or text, cand.get('latin')): text, why = None, 'the summary never names the species (%s): the page is probably about its genus or a neighbouring species; a person decides' % (cand.get('latin') or '').split(' ')[-1]
        steps['summary'] = {'result': 'found', 'detail': text[:80]} if text else {'result': 'missing', 'detail': why}
        cons = None
        if kind == 'taxon':
            cons, why = src.conservation(cand['latin']); steps['conservation'] = {'result': 'found', 'detail': cons['c']} if cons else {'result': 'missing', 'detail': why}
        else: steps['conservation'] = {'result': 'skipped', 'detail': 'taxon rows only'}
        if kind == 'taxon' and cand.get('tl') is None:   # no level given: the species writer works it out (lib/trophic.py)
            import trophic
            tl, why = trophic.level(text, tax); steps['trophic'] = {'result': 'found' if tl else 'missing', 'detail': '%s (%s)' % (tl, why) if tl else why}
            if tl: cand = dict(cand, tl=tl, tlrule=trophic.rule(why))
        elif kind == 'taxon': steps['trophic'] = {'result': 'found', 'detail': '%s (given)' % cand['tl']}; cand = dict(cand, tlrule='set-by-person')   # a level someone gave is theirs (#1662)
        row = build_row(cand, sid, text, now) if text and (kind != 'taxon' or cand.get('tl')) else None
        if row and tax: row = dict(row, tax=tax)   # the GBIF match is part of the species' own record (#1802)
        if row and kind == 'taxon': row = dict(row, cons=(cons if cons.get('at') else dict(cons, at=_dayiso(now))) if cons else {'none': True, 'at': _dayiso(now)})   # and so is what Wikidata says about its conservation status, or that it has none (#1802 stage 3)

        if row: row = dict(row, stage='pilot')   # no place uses a new row yet (R10, owner 12 Dec, #1443); the main place that takes it promotes it (lib/places.py)
        checked = None
        if row and kind in ('taxon', 'group') and hasattr(src, 'name_of'):   # the name is checked when the row is made, not at the next weekly run (#1061)
            status, name, why = src.name_of(row)
            if status == 'change' and name and not cand.get('name') and name.lower() not in {(r.get('name') or '').lower() for r in species.table(root).values()}:
                row = dict(row, name=name); status = 'same'
            checked = [status, name, '' if status == 'same' else why]
            steps['name'] = {'result': 'found', 'detail': row['name']}

        def commit():
            """Files first (the row is written by the caller, last)."""
            if not pic: pass   # a pilot row without a picture (owner 12 Dec, #1443)
            elif kind == 'resource':
                n = NodePhotos(root); n.put(node_id(cand['wiki']), pic['entry'], pic['copies'].get('medium') or pic['small']); n.commit()
            else:
                w = SpeciesPhotos(root); w.put(sid, pic['entry'], pic['small'])
                for which, data in sorted(pic['copies'].items()): (w.put_medium if which == 'medium' else w.put_large)(sid, data)
                w.commit()
            rev = src.revision(cand['wiki']) if hasattr(src, 'revision') else None   # the revision the sentence was read from (#1662); none answered: no aboutFrom, and the data check counts the row
            if isinstance(rev, int): row['aboutFrom'] = {'title': cand['wiki'], 'rev': rev, 'at': _dayiso(now)}
            if checked: _record_name(root, sid, checked)
        return steps, row, commit
    return gather


def _merge(path, key, value, indent, sort=True):
    d = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
    d[key] = value
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, indent=indent, sort_keys=sort); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def _record_name(root, sid, checked):
    """The row's entry in the web name check file, so the status page does not list a new row as unchecked. No file yet: the weekly run makes it."""
    path = os.path.join(root, 'data', 'audit', 'rowtitles.json')
    if not os.path.exists(path): return
    d = json.load(open(path, encoding='utf-8')); d['rows'][sid] = checked; tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    os.replace(tmp, path)


def normalise(c):
    """A candidate from a file or the command line, with the defaults a title alone allows."""
    c = dict(c); c['wiki'] = (c.get('wiki') or '').strip(); k = c.get('kind')
    if not c['wiki']: raise ValueError('a candidate needs a wiki title')
    if k not in species_rows.KINDS: raise ValueError('%r: kind must be one of %s' % (c['wiki'], species_rows.KINDS))
    if k == 'group' and not c.get('latin'): c['latin'] = c['wiki']
    if c.get('tl') is not None and c['tl'] not in (1, 2, 3, 4) and k == 'taxon': raise ValueError('%r: the trophic level is 1 to 4' % c['wiki'])
    return c


def run(cands, src, root='.', dry=True, limit=0, deadline=None, now=None, log=print):
    """Runs every candidate through ensure(); returns (results, stopped). One candidate failing never blocks the others; a stopped source ends the run."""
    rows = species_rows.SpeciesRows(root); ledger = creation_ledger.Ledger('species', root); gather = make_gather(src, root, now); out = []; stopped = None
    for i, c in enumerate(cands):
        if limit and i >= limit: log('STOP: the limit of %d candidates' % limit); break
        if deadline and time.time() > deadline: log('STOP: the time budget; the rest waits for the next run'); break
        try: c = normalise(c)
        except ValueError as ex: out.append({'kind': 'species', 'status': 'refused', 'id': None, 'dry': dry, 'steps': {}, 'reason': 'bad candidate: %s' % ex}); log('refused %s' % ex); continue
        if c['kind'] == 'taxon' and not c.get('latin'):
            try: c['latin'] = src.latin(c['wiki']) if hasattr(src, 'latin') else c['wiki']   # the page's own taxon name, never the common-name title
            except RuntimeError as ex: stopped = 'Wikidata: %s' % ex; log('STOP: %s' % stopped); break
            if c['latin'] and len(c['latin'].split()) == 1: c['wiki'] = c['latin']   # the page is a genus (a species title that redirects to it): the row is the genus row, on the genus page (#1142: "a row is whatever its Wikipedia page is")
            if not c['latin']: out.append({'kind': 'species', 'status': 'refused', 'id': None, 'dry': dry, 'wiki': c['wiki'], 'steps': {}, 'reason': 'no taxon name on the Wikidata item of this page: pass `latin`'}); log('refused %s: no taxon name' % c['wiki']); continue
        if c['kind'] == 'taxon' and c.get('latin') and c['wiki'].lower() == c['latin'].lower() and hasattr(src, 'latin'):   # the title is the Latin name, so the page must be about that taxon: a synonym redirects to another species and a species title can redirect to a genus page, and the summary, picture and identity would then be another taxon's (13 Dec, #1599)
            try: page = src.latin(c['wiki'])
            except RuntimeError as ex: stopped = 'Wikidata: %s' % ex; log('STOP: %s' % stopped); break
            if page and page.lower() != c['latin'].lower():
                out.append({'kind': 'species', 'status': 'refused', 'id': None, 'dry': dry, 'wiki': c['wiki'], 'steps': {}, 'reason': 'page: the Wikipedia page %r is about %s, not %s (a synonym or a genus page); a person decides' % (c['wiki'], page, c['latin'])}); log('refused %s: the page is about %s' % (c['wiki'], page)); continue
        try: r = rows.ensure(c, gather, ledger, now, dry)
        except Stopped as ex: stopped = str(ex); log('STOP: %s (nothing more is tried; ask the owner)' % ex); break
        r['wiki'] = c['wiki']; out.append(r)
        log('%s %s%s%s' % (r['status'], c['wiki'], ' -> ' + r['id'] if r['id'] else '', ' (%s)' % r['reason'] if r['reason'] else ''))
    return out, stopped


def report(res, dry=False, stopped=None):
    """The result as Markdown (the step summary of a dry run and the body of the data pull request): what was added with its source, licence and author (the spot check), what was refused and why (the priority list for the next source), what was already there."""
    n = lambda st: [r for r in res if r['status'] == st]
    out = ['### addspecies%s' % (' (dry run: nothing written)' if dry else ''), '', '- %s %d, already there %d, refused %d' % ('would add' if dry else 'added', len(n('added')), len(n('exists')), len(n('refused')))]
    if stopped: out.append('- **a source stopped the run:** %s' % stopped)
    if n('added'):
        out += ['', '**%s** (picture: source, licence, author; then taxonomy, summary, conservation):' % ('Would add' if dry else 'Added'), '']
        for r in n('added'):
            st = r['steps']; out.append('- `%s` %s: %s | taxonomy %s | summary %s | conservation %s' % (r['id'], r['wiki'], st['picture']['detail'], st['taxonomy']['result'], st['summary']['result'], st['conservation']['result']))
    if n('refused'):
        out += ['', '**Refused** (no row written; each is in `data/ledger/species/` and tried again after the hold, except one marked `not searched`, which has no record and can be run again at any time):', '']
        for r in n('refused'):
            miss = '; '.join('%s: %s' % (k, v.get('detail', '')) for k, v in r['steps'].items() if v['result'] == 'missing')
            out.append('- %s: **%s** (%s)' % (r['wiki'], r['reason'], miss or '-'))
        by = {}
        for r in n('refused'): by[r['reason']] = by.get(r['reason'], 0) + 1
        out += ['', 'Refusals by reason: ' + ', '.join('%s %d' % kv for kv in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])))]
    if n('exists'): out += ['', '**Already there:** ' + ', '.join('%s (`%s`)' % (r['wiki'], r['id']) for r in n('exists'))]
    return '\n'.join(out) + '\n'


def main(argv=None, root=ROOT, src=None):
    a = list(sys.argv[1:] if argv is None else argv); opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    dry = '--dry' in a; cands = []
    if opt('--candidates'): cands += json.load(open(opt('--candidates'), encoding='utf-8'))
    if opt('--titles'):
        base = {k: v for k, v in (('kind', opt('--kind')), ('latin', opt('--latin')), ('tl', int(opt('--tl')) if opt('--tl') else None)) if v is not None}
        cands += [dict(base, wiki=t) for t in opt('--titles').split('|') if t.strip()]
    if not cands: print(__doc__); return 1
    deadline = time.time() + 60 * float(opt('--minutes')) if opt('--minutes') else None
    res, stopped = run(cands, src or Sources(), root, dry, int(opt('--limit', 0)), deadline)
    n = lambda s: sum(1 for r in res if r['status'] == s)
    print('summary: added %d, already there %d, refused %d%s' % (n('added'), n('exists'), n('refused'), ' (dry run: nothing written)' if dry else ''))
    refused = {}
    for r in res:
        if r['status'] == 'refused': refused[r['reason']] = refused.get(r['reason'], 0) + 1
    if refused: print('refused by reason:', json.dumps(refused, sort_keys=True))
    if opt('--out'): json.dump(res, open(opt('--out'), 'w'), indent=1, ensure_ascii=False)
    if opt('--report'): open(opt('--report'), 'w', encoding='utf-8').write(report(res, dry, stopped))
    if not dry and n('added'):
        bad = SpeciesPhotos(root).check()
        if bad: print('CHECK FAILED:'); print('\n'.join(bad[:30])); return 1
    return 2 if stopped else 0


if __name__ == '__main__': sys.exit(main())
