#!/usr/bin/env python3
"""species_rows.py: the one place a species row is looked up and created (docs/ADD-SPECIES.md, sections 2, 6.1 and 6.2). Nothing calls it yet.

identify() decides who a candidate is before anything is written, in a fixed order, and a doubt is a `conflict`, never a merge:
  1 the same Wikipedia article as a row of the same kind  -> that row
  2 the same GBIF key (taxon rows; from taxonomy.json)     -> that row
  3 the same Latin name (taxon and group rows only; the id is a uid and says nothing, #1706) -> that row
  If two of these name different rows the answer is `conflict` with both named. A page is one row across kinds and never a place (docs/NODE-IDENTITY.md, I3 and I4): a candidate whose page is already the page of a row of ANOTHER kind, or the name or picture article of a place, is a `conflict` too, never a new row. Otherwise the candidate is new.
ensure() adds a species whole or not at all: it runs identify(), asks `gather` for the other steps (every one is run and recorded), refuses and records in the ledger when a required step (contracts.SPECIES_REQUIRED) is not found, and otherwise
writes the files and then the row, so a killed run leaves at worst files no row mentions. The result has the one shape every add call has: {kind, status: added|exists|refused, id, dry, steps, reason}.
A candidate carries nothing about places. `gather` is how the real sources are plugged in (jobs/addspecies.py); the tests pass fakes."""
import secrets, datetime, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'build'))
import contracts, species, rows as rowwriter
from creation_ledger import Ledger
from place_photos import _write_json

KIND = 'species'
KINDS = ('taxon', 'group', 'resource')
ROW_FIELDS = ('latin', 'name', 'tl', 'wiki', 'desc', 'ic', 'sid', 'sk', 'cat', 'badge', 'about', 'aboutFrom', 'nameFrom', 'descFrom', 'tax', 'cons', 'src', 'at', 'alsoCalled')
ID_RE = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
UID_CHARS = 'bcdfghjkmnpqrstvwxz23456789'; UID_LEN = 8


def _norm(t): return re.sub(r'[\s_]+', ' ', str(t or '')).strip().lower()


class SpeciesRows:
    def __init__(self, root='.'):
        self.root = root; self.writer = rowwriter.Rows(root); self.tab = self.writer.tab   # one table: the writer and this class see the same rows
        self.taxonomy = {sid: r['tax'] for sid, r in self.tab.items() if r.get('tax')}   # each row's own match (#1802)
        self._index()

    def _index(self):
        self.by_wiki = {}; self.by_gbif = {}; self.by_page = {}; self.by_latin = {}; self._place_pages = None
        for sid, r in self.tab.items():
            if r.get('latin') and r.get('sk', 'taxon') in ('taxon', 'group'): self.by_latin.setdefault(_norm(r['latin']), []).append(sid)
            if r.get('wiki'):
                self.by_wiki.setdefault((r.get('sk'), _norm(r['wiki'])), []).append(sid)
                self.by_page.setdefault(_norm(r['wiki']), []).append(sid)
        for sid, t in self.taxonomy.items():
            if sid in self.tab and t.get('key') is not None: self.by_gbif.setdefault(t['key'], []).append(sid)

    def place_pages(self):
        """{normalised page: [place ids]}: the name and the picture article of every place (a place is never a row; the writer reads it once)."""
        return self.writer.place_pages()

    def retired(self):
        """Ids of rows that were removed: never handed out again (#1706)."""
        p = os.path.join(self.root, 'data', 'audit', 'strictrows.json')
        try: return set((json.load(open(p, encoding='utf-8')) or {}).get('removed') or {})
        except (OSError, ValueError): return set()

    def new_sid(self, kind=None, latin=None, name=None):
        """The id a new row gets: a permanent uid, 8 characters (no vowels, so it never spells a word), unique among the rows and the removed ids, never derived from the name (#1706, docs/ROW-IDS.md). The arguments are kept so callers do not change."""
        retired = self.retired()
        while True:
            sid = ''.join(secrets.choice(UID_CHARS) for _ in range(UID_LEN))
            if sid not in self.tab and sid not in retired: return sid

    def identify(self, wiki, kind, latin=None, name=None, gbif=None):
        """{'status': 'new'|'exists'|'conflict', 'sid': sid or None, 'sids': [...], 'by': which test hit}."""
        if kind not in KINDS: raise ValueError('kind %r is not one of %s' % (kind, KINDS))
        hits = {}
        for sid in self.by_wiki.get((kind, _norm(wiki)), []): hits.setdefault(sid, 'wiki')
        if kind == 'taxon' and gbif is not None:
            for sid in self.by_gbif.get(gbif, []): hits.setdefault(sid, 'gbif')
        if kind != 'resource' and latin:   # the same Latin name is the same species (the id no longer says so, #1706)
            for sid in self.by_latin.get(_norm(latin), []): hits.setdefault(sid, 'latin')
        if not hits:
            other = sorted(x for x in self.by_page.get(_norm(wiki), []) if self.tab[x].get('sk') != kind)
            if other: return {'status': 'conflict', 'sid': None, 'sids': other, 'by': 'page of another kind (%s)' % ', '.join(sorted({self.tab[x].get('sk') for x in other}))}
            pl = sorted(self.place_pages().get(_norm(wiki), ()))
            if pl: return {'status': 'conflict', 'sid': None, 'sids': [], 'by': 'place: the page is the article of %s' % ', '.join(pl)}
            return {'status': 'new', 'sid': None, 'sids': [], 'by': None}
        if len(hits) > 1: return {'status': 'conflict', 'sid': None, 'sids': sorted(hits), 'by': ','.join(sorted(set(hits.values())))}
        sid, by = next(iter(hits.items())); return {'status': 'exists', 'sid': sid, 'sids': [sid], 'by': by}

    def check_row(self, row):
        """Problems with a row that is about to be written (empty = ok): the rules of lib/rows.py (the row writer), as texts."""
        return [t for _, t in self.writer.check(row)]

    def create(self, row):
        """Write one row file atomically (the last step of an add: the files it needs are already written). The row writer refuses a row that breaks a rule."""
        res = self.writer.add(row)
        if res['status'] != 'added': raise ValueError('row %r refused: %s' % (row.get('sid'), '; '.join(res['errors'])))
        self.tab = self.writer.tab; self._index()
        return row['sid']

    def ensure(self, cand, gather, ledger=None, now=None, dry=False):
        """Add a species whole or not at all. `cand` = {wiki, kind, latin?, name?, gbif?}. `gather(cand, sid)` runs every step but identity without writing anything and returns
        (steps, row, commit): steps {step: {result, detail}}, the row to add (None when it could not be made), and commit(), which writes the files that belong to it (picture, taxonomy, summary).
        Returns {kind, status, id, dry, steps, reason}."""
        kind = cand['kind']; key = cand['wiki']; day = now or datetime.date.today()
        ident = self.identify(cand['wiki'], kind, cand.get('latin'), cand.get('name'), cand.get('gbif'))
        out = lambda status, sid=None, steps=None, reason=None: {'kind': KIND, 'status': status, 'id': sid, 'dry': dry, 'steps': steps or {}, 'reason': reason}
        if ident['status'] == 'exists':
            return out('exists', ident['sid'], {'identity': {'result': 'found', 'detail': 'row %s (same %s)' % (ident['sid'], ident['by'])}})
        if ident['status'] == 'conflict':
            steps = {'identity': {'result': 'missing', 'detail': 'conflict: %s (matched by %s)' % (', '.join(ident['sids']) or 'no row', ident['by'])}}
            reason = 'place' if ident['by'].startswith('place') else 'conflict'
            self._refuse(ledger, key, steps, reason, day, dry)
            return out('refused', None, steps, reason)
        sid = self.new_sid(kind, cand.get('latin'), cand.get('name') or cand['wiki'])
        steps, row, commit = gather(cand, sid)
        steps = {'identity': {'result': 'found', 'detail': 'new'}, **steps}
        pilot = bool(cand.get('pilot'))   # owner 12 Dec (#1443): a pilot row needs no picture; it is marked stage pilot and may be used by no place
        needed = [x for x in contracts.SPECIES_REQUIRED[kind] if not (pilot and x == 'picture')]
        if pilot and row is not None: row = dict(row, stage='pilot')
        failed = [s for s in needed if steps.get(s, {}).get('result') != 'found']
        if failed:
            # a step a source could not finish (`retry`) is no refusal: with nothing else missing, no hold is recorded and the next run asks again (#2421)
            retry = [s for s in failed if steps.get(s, {}).get('retry')]; real = [s for s in failed if s not in retry]
            for s in retry: steps[s].pop('retry')
            if not real: return out('refused', None, steps, retry[0] + ' not searched')
            self._refuse(ledger, key, steps, real[0], day, dry)
            return out('refused', None, steps, real[0])
        errs = self.check_row(row or {})
        if errs:
            steps['row'] = {'result': 'missing', 'detail': '; '.join(errs)}
            self._refuse(ledger, key, steps, 'row', day, dry)
            return out('refused', None, steps, 'row')
        if not dry:
            commit(); self.create(row)
            if ledger is not None: ledger.clear(key); ledger.commit()
        return out('added', row['sid'], steps)

    @staticmethod
    def _refuse(ledger, key, steps, reason, day, dry):
        if ledger is not None and not dry: ledger.record(key, steps, reason, day); ledger.commit()
