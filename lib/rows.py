#!/usr/bin/env python3
"""rows.py: the row writer, the lowest layer that touches a row file (#1214, docs/DATA-RULES.md section 8). Three operations on a row (taxon, group or resource), each checked before anything is written:

  add(row)                       a whole row, or a refusal. Called by the species process (lib/species_rows.py) only.
  update(sid, changes)           change fields of an existing row (a rename, a convert, a page or picture field). The row as it would be afterwards is checked.
  delete(sid, ...)               remove a row. A row a place still uses is never left dangling: give `replace_with` (a merge: the places point at that row) or `remove_nodes=True`
                                 (the row goes with its nodes, the places stay valid: lib/strictrows.py), else the delete is refused.

Layers (owner, 30 Nov): a place or a journey never calls this; it asks the species process for the row of a page. The species process calls add. The cleanup operations (rename, convert, merge, remove) call update and delete.
Every result has the one shape {kind: 'row', op, status, id, dry, errors, reason}; status is added | updated | unchanged | removed | merged | kept | refused. A refusal is written to the ledger when one is given
(data/ledger/rows.json, key "<op>:<id>", reason = the code of the first rule broken), so the list of refusals shows which rule jobs run into.

What it enforces (DATA-RULES.md): R1 one row per page per kind; a page is one row across kinds and never a place (I3, I4); R5a no name another row of the kind holds, an accent or gray/grey is the same name;
R8 a summary; R9 the folder follows the kind (resource rows in data/nodes/rows, species and group rows in data/species/rows) and a resource row has `cat` abiotic or decomp; R12 an id never changes;
R4a a group row may become a taxon row and nothing else changes kind; D1 to D4 on delete (via lib/strictrows.py). What needs the web (R2 a separate article, R3 the page is about the row, R4 the rank of the page, R5 the title,
R7 a licensed picture) is looked up by the species process before it calls add, and re-checked weekly by the audit. An update checks only what it changes, so a row that was wrong before stays editable (a fix is never blocked by an old fault)."""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for _d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, _d))
import species, sourcelinks
from place_photos import _write_json

KINDS = ('taxon', 'group', 'resource')
REQUIRED = ('latin', 'name', 'tl', 'wiki', 'desc', 'ic', 'sid', 'sk')
ROW_FIELDS = REQUIRED + ('cat', 'badge', 'about', 'aboutFrom', 'nameFrom', 'descFrom', 'tlFrom', 'tax', 'cons', 'src', 'at', 'stage', 'was', 'alsoCalled')   # alsoCalled: the names the row had before a rename, kept in the row so search still finds it (#2016); was: the id a row had before the uid rewrite (#1706)
EDITABLE = ('latin', 'name', 'tl', 'wiki', 'desc', 'ic', 'sk', 'cat', 'badge', 'about', 'aboutFrom', 'nameFrom', 'descFrom', 'tlFrom', 'tax', 'cons', 'src', 'at', 'stage', 'alsoCalled')   # not `sid`: R12
ID_RE = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
SKIP = ('links.json', 'order.json', 'species.json', 'bounds.json')


def _norm(t): return re.sub(r'[\s_]+', ' ', str(t or '')).strip().lower()


def rows_dir(root, sk): return os.path.join(root, 'data', 'nodes' if sk == 'resource' else 'species', 'rows')



def _carry_area(root, pid, pairs):
    """A merged row's "occurs in this area" record moves to the row that stays (#1706): without it the place would hold the winner with no evidence once the loser's record is removed. An existing record of the winner is kept."""
    f = os.path.join(root, 'data', 'place_inputs', '%s.json' % pid)
    if not pid or not os.path.exists(f): return
    rec = json.load(open(f, encoding='utf-8')); area = rec.get('area') or {}; sp = rec.get('species'); ch = False
    for l, w in pairs.items():
        if l in area and w not in area: area[w] = area[l]; ch = True
        if isinstance(sp, list) and l in sp and w not in sp: sp.append(w); ch = True
    if ch:
        open(f, 'w', encoding='utf-8').write(json.dumps(rec, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n')


def merge_nodes(root, pairs, write=True):
    """One row, one page (#1061): the nodes of each loser row point at the winner. A place that has both keeps the winner's node and the loser's edges move to it; a node with no text of its own keeps the loser's text as its `desc`; then the loser row goes with its records (strictrows). Returns {loser: number of nodes moved or dropped}."""
    import strictrows
    tab = {r['sid']: r for r in species.table(root).values() if r.get('sid')}
    pairs = {l: w for l, w in pairs.items() if l in tab and w in tab}; done = {l: 0 for l in pairs}
    jn = strictrows.journey_nodes(root)
    for f in strictrows.place_files(root):
        try: e = json.load(open(f, encoding='utf-8'))
        except ValueError: continue
        if not isinstance(e, dict) or not any(n.get('sp') in pairs for n in e.get('nodes') or []): continue
        def fix(e):
            nodes = e['nodes']; remap = {}
            for n in list(nodes):
                l = n.get('sp')
                if l not in pairs: continue
                w = pairs[l]; has = next((m for m in nodes if m.get('sp') == w), None); done[l] += 1
                if has is not None and (e.get('id'), n['id']) not in jn: remap[n['id']] = has['id']; nodes.remove(n)
                else:
                    if not n.get('desc') and tab[l].get('desc'): n['desc'] = tab[l]['desc']
                    n['sp'] = w
            if remap:
                seen = []; raw = []
                for r in e.get('raw') or []:
                    r = [remap.get(x, x) if i < 2 else x for i, x in enumerate(r)]
                    if r[0] == r[1] or r in seen: continue
                    seen.append(r); raw.append(r)
                e['raw'] = raw
                if (e.get('tip') or {}).get('id') in remap: e['tip']['id'] = remap[e['tip']['id']]
                if e.get('ev'):
                    ev = {}
                    for k, v in e['ev'].items(): ev.setdefault('>'.join(remap.get(x, x) for x in k.split('>')), v)
                    e['ev'] = ev
            return True
        if write:
            strictrows.edit(f, fix); _carry_area(root, e.get('id'), pairs)
    if write:
        removed, kept = strictrows.apply(root, set(pairs), False, {l: 'merged into %s: one row for one page' % w for l, w in pairs.items()})
        if removed: strictrows.record(root, 'rows.merge', removed, {l: 'merged into %s: one row for one page' % w for l, w in pairs.items()}, kept)
    return done


class Rows:
    def __init__(self, root='.', ledger=None):
        self.root = root; self.ledger = ledger; self.reload()

    def reload(self):
        self.tab = {r['sid']: r for r in species.table(self.root).values() if r.get('sid')}; self._places = None

    # ---- lookups ----
    def place_pages(self):
        """{normalised page: [place ids]}: the name and the picture article of every place. A place is never a row (docs/NODE-IDENTITY.md I4)."""
        if self._places is None:
            self._places = {}; d = os.path.join(self.root, 'data', 'places')
            for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                if not f.endswith('.json') or f in SKIP: continue
                try: e = json.load(open(os.path.join(d, f), encoding='utf-8'))
                except (OSError, ValueError): continue
                if not isinstance(e, dict): continue
                for k in ('name', 'imgwiki'):
                    if e.get(k): self._places.setdefault(_norm(e[k]), set()).add(e.get('id') or f[:-5])
        return self._places

    def users(self, sid):
        """{place id: number of nodes} of the place nodes that name this row."""
        import strictrows
        out = {}
        for f in strictrows.place_files(self.root):
            try: e = json.load(open(f, encoding='utf-8'))
            except (OSError, ValueError): continue
            if not isinstance(e, dict): continue
            n = sum(1 for x in e.get('nodes') or [] if x.get('sp') == sid)
            if n: out[e.get('id') or os.path.basename(f)[:-5]] = n
        return out

    # ---- the rules ----
    def check(self, new, old=None):
        """[(code, text)]: the rules the row `new` breaks. `old` is the row as it is now (an update), None for an add. An update checks only the fields it changes."""
        errs = []; add = lambda code, text: errs.append((code, text))
        changed = set(new) if old is None else {k for k in set(new) | set(old) if new.get(k) != old.get(k)}
        sk = new.get('sk')
        if old is None:
            for f in REQUIRED:
                if f not in new: add('shape', 'no %s' % f)
            extra = set(new) - set(ROW_FIELDS)
            if extra: add('shape', 'fields the row schema refuses: %s' % ', '.join(sorted(extra)))
            if new.get('sid') in self.tab: add('shape', 'sid %r is already a row' % new.get('sid'))
            if not ID_RE.match(new.get('sid') or ''): add('shape', 'sid %r is not an id' % new.get('sid'))
        elif new.get('sid') != old.get('sid'): add('R12', 'an id never changes (%r to %r)' % (old.get('sid'), new.get('sid')))
        if new.get('stage') not in (None, 'pilot'): add('shape', 'stage must be absent or "pilot" (owner 12 Dec, #1443)')
        if sk not in KINDS: add('kind', 'sk %r is not one of %s' % (sk, ', '.join(KINDS)))
        if old is not None and 'sk' in changed and not {old.get('sk'), sk} <= {'taxon', 'group'}: add('kind', 'a row cannot change kind (%s to %s); only a taxon row and a group row may become each other (R4a); the group rules (R9, R5a, R1, I3) then apply to the new kind' % (old.get('sk'), sk))
        if old is None or changed & {'sk', 'cat', 'latin'}:
            if sk == 'resource' and new.get('cat') not in ('abiotic', 'decomp'): add('R9', 'a resource row needs cat abiotic or decomp')
            if sk in ('taxon', 'group') and (new.get('cat') or not new.get('latin')): add('R9', 'a taxon or group row needs a Latin name and no cat')
        if (old is None or 'about' in changed) and not new.get('about'): add('R8', 'no summary (about)')
        if (old is None or 'name' in changed) and not new.get('name'): add('R5', 'a row needs a name')
        elif old is None or changed & {'name', 'sk'}:   # a kind change checks the name against the rows of the new kind
            for s, r in self.tab.items():
                if s != new.get('sid') and r.get('sk') == sk and (r.get('name') == new['name'] or species.same_name(r.get('name'), new['name'])):
                    add('R5a', 'the name %r is already the name of row %s (an accent or gray/grey is the same name)' % (new['name'], s)); break
        if (old is None or 'wiki' in changed) and new.get('wiki'):
            page = _norm(new['wiki'])
            for s, r in self.tab.items():
                if s != new.get('sid') and _norm(r.get('wiki')) == page:
                    if r.get('sk') == sk: add('R1', 'row %s already has the page %r (one page, one row)' % (s, new['wiki']))
                    else: add('I3', 'the page %r is the page of row %s, a row of another kind' % (new['wiki'], s))
                    break
            pl = sorted(self.place_pages().get(page, ()))
            if pl: add('I4', 'the page %r is the article of place %s: a place is never a row' % (new['wiki'], ', '.join(pl)))
        elif old is None: add('R1', 'a row needs a Wikipedia page (wiki)')
        if old is not None:
            bad = sorted(k for k in changed if k not in EDITABLE and k != 'sid')
            if bad: add('shape', 'fields an update may not set: %s' % ', '.join(bad))
        return errs

    def main_problems(self, sid, cached=False):
        """[text]: why the row `sid` cannot be a main row (`cached=True` reads the stores once for a loop over many rows, as the dashboard does; the writers leave it off so they see what was just written) (docs/ADD-SPECIES.md; the one definition): each step of contracts.SPECIES_REQUIRED for its kind is checked against what is stored, so a row is promoted by the same rules it is added by. Empty when it can be."""
        import contracts
        r = self.tab.get(sid)
        if r is None: return ['no row %r' % sid]
        sk = r.get('sk'); out = []
        for step in contracts.SPECIES_REQUIRED.get(sk, ()):
            if step == 'picture':
                if sk == 'resource':
                    import node_photos
                    if not cached or not hasattr(self, '_np'): self._np = node_photos.NodePhotos(self.root)
                    ok = self._np.has(node_photos.node_id(r.get('wiki') or ''))
                else:
                    import species_photos
                    if not cached or not hasattr(self, '_sp'): self._sp = species_photos.SpeciesPhotos(self.root)
                    ok = self._sp.has(sid)
                if not ok: out.append('no picture')
            elif step == 'taxonomy':
                def load(n):
                    try: return json.load(open(os.path.join(self.root, 'data', 'species', n), encoding='utf-8'))
                    except (OSError, ValueError): return {}
                if not cached or not hasattr(self, '_tax'): self._tax = load('taxonomy_review.json')
                e = r.get('tax') or {}   # the row's own match (#1802)
                if not e.get('key') or sid in self._tax: out.append('no taxonomy')
            elif step == 'summary':
                if not ((r.get('about') or '') + (r.get('desc') or '' if sk == 'resource' else '')).strip(): out.append('no summary')   # a soil, sun or water row keeps its one line in `desc` (the older ones have no `about`)
            elif step == 'trophic':
                if r.get('tl') not in (1, 2, 3, 4): out.append('no trophic level')
        return out

    # ---- the operations ----
    def _result(self, op, status, sid, dry, errs=(), reason=None, **more):
        return {'kind': 'row', 'op': op, 'status': status, 'id': sid, 'dry': dry, 'errors': [t for _, t in errs], 'reason': reason or (errs[0][0] if errs else None), **more}

    def _refuse(self, op, sid, errs, dry):
        res = self._result(op, 'refused', sid, dry, errs)
        if self.ledger is not None and not dry:
            self.ledger.record('%s:%s' % (op, sid), {'check': {'result': 'missing', 'detail': '; '.join(t for _, t in errs)}}, errs[0][0]); self.ledger.commit()
        return res

    def add(self, row, dry=False):
        """Write a whole new row, or refuse with the rules it breaks. The files a row needs (picture, taxonomy, summary) are written by the caller before this, the row last."""
        if isinstance(row.get('nameFrom'), dict): row = dict(row, nameFrom=sourcelinks.compact_name_from(row['nameFrom']))   # the link is built from the ids, not stored (#1852)
        errs = self.check(row)
        if errs: return self._refuse('add', row.get('sid'), errs, dry)
        if not dry:
            _write_json(species.row_path(row['sid'], rows_dir(self.root, row['sk'])), row, indent=1)
            self.tab[row['sid']] = row; self._places = None
        return self._result('add', 'added', row['sid'], dry)

    def update(self, sid, changes, dry=False):
        """Change fields of the row `sid`. The file keeps its style (indented or compact) so a rename is a one-line diff."""
        old = self.tab.get(sid)
        if old is None: return self._refuse('update', sid, [('shape', 'no row %r' % sid)], dry)
        new = {**old, **changes}
        if 'tax' not in changes and old.get('sk') == 'taxon' and (new.get('sk') != 'taxon' or old.get('latin') != new.get('latin')): new.pop('tax', None)   # a group has no taxonomy, and a renamed taxon is matched again (#1802): its old match must not stay in the row
        if new.get('tax') is None: new.pop('tax', None)   # no taxonomy: the key goes, it is not written as null
        if 'cons' not in changes and old.get('sk') == 'taxon' and (new.get('sk') != 'taxon' or old.get('latin') != new.get('latin')): new.pop('cons', None)   # the status was read for the old name or kind; the conservation job asks again (#1802 stage 3)
        if new.get('cons') is None: new.pop('cons', None)
        if 'nameFrom' not in changes and old.get('name') != new.get('name'): new.pop('nameFrom', None)   # the source showed the old name (#1799)
        if new.get('nameFrom') is None: new.pop('nameFrom', None)
        elif 'nameFrom' in changes: new['nameFrom'] = sourcelinks.compact_name_from(new['nameFrom'])   # the link is built from the ids, not stored (#1852)
        if new.get('aboutFrom') is None: new.pop('aboutFrom', None)   # no recorded source for a sentence: the key goes, it is not written as null (#1968)
        if new.get('desc') is None: new.pop('desc', None)   # a role-v1 row stores no sentence (#1921): the key goes, it is not written as null
        if new.get('stage') is None: new.pop('stage', None)   # no stage means main: the key goes, it is not written as null
        if 'alsoCalled' not in changes and old.get('sk') == 'taxon' and new.get('sk') == 'taxon' and old.get('name') and old.get('name') != new.get('name'):   # the old name stays findable in search (#1799, #1061, #2016): it goes into the row itself, once, and a change of case adds nothing
            names = list(old.get('alsoCalled') or [])
            if old['name'].lower() != (new.get('name') or '').lower() and old['name'] not in names: new['alsoCalled'] = names + [old['name']]
        if not new.get('alsoCalled'): new.pop('alsoCalled', None)   # no former name: the key goes
        if new == old: return self._result('update', 'unchanged', sid, dry)
        errs = self.check(new, old)
        if errs: return self._refuse('update', sid, errs, dry)
        if not dry:
            p = species.row_path(sid, rows_dir(self.root, old.get('sk')))
            text = open(p, encoding='utf-8').read(); indented = text.startswith('{\n ')
            if old.get('sk') != new.get('sk') and rows_dir(self.root, old.get('sk')) != rows_dir(self.root, new.get('sk')): raise AssertionError('a kind change cannot move a row between folders')
            out = json.dumps(new, ensure_ascii=False, indent=1 if indented else None, separators=None if indented else (',', ':'))
            open(p, 'w', encoding='utf-8').write(out + ('\n' if text.endswith('\n') else ''))
            if old.get('sk') == 'taxon' and new.get('sk') == 'group':   # a group has no taxonomy: the three sidecars hold taxon rows only (build/validate_data.py)
                import strictrows
                for n in ('taxonomy_manual.json', 'taxonomy_review.json'):
                    f = os.path.join(self.root, 'data', 'species', n)
                    if os.path.exists(f): strictrows.edit(f, lambda o: o.pop(sid, None) is not None)
            if old.get('sk') == 'taxon' and new.get('sk') == 'taxon' and old.get('latin') != new.get('latin'):   # a taxon found under another Latin name (a genus row made its species): the old match is not about it, the taxonomy step finds it again (`updatespecies` retaxonomy). A hand entry stays.
                import strictrows
                self._remember_key(sid, (old.get('tax') or {}).get('key'))
                for n in ('taxonomy_review.json',):
                    f = os.path.join(self.root, 'data', 'species', n)
                    if os.path.exists(f): strictrows.edit(f, lambda o: o.pop(sid, None) is not None)
            if 'alsoCalled' in changes:   # #2016 move: a row that now holds its former names no longer has them in the shared vocabulary file (removed with the last entry, see the item)
                import strictrows
                f = os.path.join(self.root, 'data', 'species', 'search_vocabulary.json')
                if os.path.exists(f): strictrows.edit(f, lambda o, sid=sid: o.get('also_called', {}).pop(sid, None) is not None)
            self.tab[sid] = new; self._places = None
        return self._result('update', 'updated', sid, dry, changed=sorted(k for k in changes if changes[k] != old.get(k)))

    def _remember_key(self, sid, key):
        """A rename changes the GBIF key of the row's taxon, but the area evidence of its places names the key it was found under (#1456), a record of the same species under its old name. The old key goes to data/species/taxonomy_renamed.json
        ({sid: [keys]}), so that rule keeps accepting those records (GBIF occurrence ids stay verifiable) while new evidence names the new key (#1760)."""
        if not key: return   # the key the row's own match (`tax`) had before the rename
        rf = os.path.join(self.root, 'data', 'species', 'taxonomy_renamed.json')
        try: cur = json.load(open(rf, encoding='utf-8'))
        except (OSError, ValueError): cur = {}
        if str(key) not in [str(k) for k in cur.get(sid, [])]:
            cur[sid] = cur.get(sid, []) + [key]
            open(rf, 'w', encoding='utf-8').write(json.dumps(cur, ensure_ascii=False, indent=1, sort_keys=True) + '\n')

    def delete(self, sid, reason, replace_with=None, remove_nodes=False, batch='rows', dry=False):
        """Remove the row `sid`. No place is left pointing at a row that is gone (DATA-RULES D1 to D4):
        - in use and `replace_with` given: a merge; the nodes point at that row (merge_nodes below), then the row goes;
        - in use and `remove_nodes`: the row goes with its nodes, the places stay valid, a node a journey ends at is kept (lib/strictrows.py);
        - in use and neither: refused, naming the places;
        - not in use: removed with its diet, taxonomy, conservation, picture and audit records (lib/strictrows.py).
        `reason` is recorded in data/audit/strictrows.json (D4)."""
        import strictrows
        if sid not in self.tab: return self._refuse('delete', sid, [('shape', 'no row %r' % sid)], dry)
        if not reason: return self._refuse('delete', sid, [('D4', 'a removal needs a reason (it is recorded)')], dry)
        used = self.users(sid)
        if replace_with is not None:
            w = self.tab.get(replace_with); errs = []
            if w is None: errs.append(('shape', 'the replacement %r is not a row' % replace_with))
            elif replace_with == sid: errs.append(('shape', 'a row cannot replace itself'))
            elif (w.get('sk') == 'resource') != (self.tab[sid].get('sk') == 'resource'): errs.append(('kind', 'a resource row and a species row cannot replace one another'))
            if errs: return self._refuse('delete', sid, errs, dry)
            if dry: return self._result('delete', 'merged', sid, dry, replaced_by=replace_with, places=sorted(used))
            if used: merge_nodes(self.root, {sid: replace_with}, True)   # moves the nodes, then removes the row and records it ("one row for one page")
            else:
                text = 'merged into %s: %s' % (replace_with, reason)
                removed, kept = strictrows.apply(self.root, {sid}, False, {sid: text})
                if removed: strictrows.record(self.root, batch, removed, {sid: text}, kept)
            self.reload()
            return self._result('delete', 'merged' if sid not in self.tab else 'kept', sid, dry, replaced_by=replace_with, places=sorted(used))
        if used and not remove_nodes:
            return self._refuse('delete', sid, [('D2', 'row %s is still used by %d node(s) in %s: give replace_with, or remove_nodes' % (sid, sum(used.values()), ', '.join(sorted(used)))) ], dry)
        removed, kept = strictrows.apply(self.root, {sid}, dry, {sid: reason})
        if not dry:
            if removed: strictrows.record(self.root, batch, removed, {sid: reason}, kept)
            self.reload()
        if sid in kept: return self._result('delete', 'kept', sid, dry, reason=kept[sid])
        return self._result('delete', 'removed', sid, dry, places=sorted(used))
