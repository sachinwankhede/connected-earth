#!/usr/bin/env python3
"""The one place that knows what a journey is (#1080, docs/ADD-JOURNEY.md sections 2, 4 and 5).

A journey is a small network: `stops` (a place id and a node id in that place's web) and `legs` (`a` and `b` are positions in `stops`;
`dir` is `both` or `ab`; `when` is an optional season sentence). Today's files are the smallest case: `ends` (two stops, one `both` leg) or
`from`/`to` (two stops, one `ab` leg). `network()` hands every caller one shape; `check()` returns the reasons a journey is refused.

`Journeys` is the one writer of a journey file: add, update and delete (each with `dry`), the refusal ledger (data/ledger/journey.json) through
lib/creation_ledger.py, `pos` given by the writer and never typed. Nothing else writes a journey file. Called by nothing yet; the workflows come later.
Every result has the shape of the other writers: {kind, op, status: added|exists|refused|updated|unchanged|removed|kept, id, dry, steps, reason, errors}.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from creation_ledger import Ledger

TYPES = ('species', 'flow')
DIRS = ('both', 'ab')


def network(j):
    """(stops, legs) of a journey in either shape: stops/legs, or today's ends (species pair) or from/to (flow). Never changes `j`."""
    if 'stops' in j or 'legs' in j:
        return [dict(s) for s in j.get('stops') or []], [dict(l) for l in j.get('legs') or []]
    if 'ends' in j:
        return [dict(s) for s in j['ends']], [{'a': 0, 'b': 1, 'dir': 'both'}]
    if 'from' in j and 'to' in j:
        return [dict(j['from']), dict(j['to'])], [{'a': 0, 'b': 1, 'dir': 'ab'}]
    return [], []


def _connected(n, legs):
    """True when every position 0..n-1 can reach every other over the legs (direction ignored)."""
    if n == 0: return False
    seen, todo = {0}, [0]
    while todo:
        x = todo.pop()
        for l in legs:
            for p, q in ((l['a'], l['b']), (l['b'], l['a'])):
                if p == x and q not in seen: seen.add(q); todo.append(q)
    return len(seen) == n


def check(j, node_of, file_id=None):
    """The reasons a journey is refused, as a list of strings (empty: it can be written).
    `node_of(eco, node)` returns the node (a dict that may hold `sp`, and `cat` for a resource node) or None when the place or node is not there.
    `file_id` is the name of the file the journey is in, when it is in one."""
    errs = []
    if not isinstance(j, dict): return ['a journey is an object']
    jid = j.get('id')
    if not isinstance(jid, str) or not re.fullmatch(r'[a-z0-9]+', jid or ''): errs.append('id must be lowercase letters and digits: %r' % (jid,))
    elif file_id is not None and jid != file_id: errs.append('id %r is not the file name %r' % (jid, file_id))
    typ = j.get('type')
    if typ not in TYPES: errs.append('type must be one of %s: %r' % (', '.join(TYPES), typ))
    stops, legs = network(j)
    if 'stops' in j and 'legs' not in j: errs.append('a journey with stops has legs')
    if len(stops) < 2: errs.append('a journey has at least two stops (%d)' % len(stops))
    ecos = []
    for i, s in enumerate(stops):
        eco, node = (s.get('eco'), s.get('node')) if isinstance(s, dict) else (None, None)
        if not isinstance(eco, str) or not isinstance(node, str) or not eco or not node: errs.append('stop %d needs an eco and a node' % i); continue
        if eco in ecos: errs.append('place %s is a stop twice' % eco)
        ecos.append(eco)
        n = node_of(eco, node)
        if n is None: errs.append('stop %d: node %s is not in place %s' % (i, node, eco)); continue
        if typ == 'species' and j.get('species') and n.get('sp') != j['species']: errs.append('stop %d: node %s is species %r, the journey is %r' % (i, node, n.get('sp'), j['species']))
        if typ == 'flow' and not n.get('cat'): errs.append('stop %d: a flow stop must be a resource node, %s is not' % (i, node))
    if typ == 'species' and not j.get('species'): errs.append('a species journey has a species id')
    if typ == 'flow' and j.get('species'): errs.append('a flow journey has no species id')
    ok = []
    for i, l in enumerate(legs):
        a, b = l.get('a'), l.get('b')
        if not (isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool) and not isinstance(b, bool) and 0 <= a < len(stops) and 0 <= b < len(stops)):
            errs.append('leg %d: a and b must be positions in stops (0 to %d)' % (i, len(stops) - 1)); continue
        if a == b: errs.append('leg %d goes from a stop to itself' % i); continue
        if l.get('dir') not in DIRS: errs.append('leg %d: dir must be one of %s: %r' % (i, ', '.join(DIRS), l.get('dir')))
        if 'when' in l and (not isinstance(l['when'], str) or not l['when'].strip()): errs.append('leg %d: when is a sentence when it is there' % i)
        key = (a, b, l.get('dir')) if l.get('dir') == 'ab' else (min(a, b), max(a, b), 'both')
        if key in ok: errs.append('leg %d repeats an earlier leg' % i)
        ok.append(key)
    if len(stops) >= 2 and not legs: errs.append('a journey has at least one leg')
    elif stops and not errs and not _connected(len(stops), legs): errs.append('every stop is in a leg and the legs form one network')
    if typ == 'flow' and any(l.get('dir') == 'both' for l in legs if isinstance(l, dict)): errs.append('a flow goes one way: its legs are ab')
    return errs


KIND = 'journey'
NOT_JOURNEYS = ('config.json', 'links.json', 'pilot-order.json')
EDITABLE = ('title', 'type', 'species', 'stops', 'legs', 'text', 'imgwiki', 'when', 'matters', 'sources', 'go', 'mark', 'stage')   # `stage` is "pilot" or None (clears it); not `id`, not `pos`


def _res(op, status, jid=None, dry=False, steps=None, reason=None, errors=None):
    return {'kind': KIND, 'op': op, 'status': status, 'id': jid, 'dry': dry, 'steps': steps or {}, 'reason': reason, 'errors': errors or []}


def _shape(j):
    """The journey as the writer stores it: stops and legs, never ends or from/to."""
    stops, legs = network(j)
    out = {k: v for k, v in j.items() if k not in ('ends', 'from', 'to')}
    out['stops'], out['legs'] = stops, legs
    return out


class Journeys:
    def __init__(self, root='.'):
        self.root = root; self.dir = os.path.join(root, 'data', 'journeys'); self.items = {}
        for f in sorted(os.listdir(self.dir)) if os.path.isdir(self.dir) else []:
            if not f.endswith('.json') or f in NOT_JOURNEYS: continue
            try: j = json.load(open(os.path.join(self.dir, f), encoding='utf-8'))
            except (OSError, ValueError): continue
            if isinstance(j, dict): self.items[f[:-5]] = j

    def path(self, jid): return os.path.join(self.dir, jid + '.json')

    def node_of(self, eco, node):
        """The node `node` of place `eco`, or None when the place or the node is not there."""
        try: p = json.load(open(os.path.join(self.root, 'data', 'places', eco + '.json'), encoding='utf-8'))
        except (OSError, ValueError, TypeError): return None
        n = next((n for n in p.get('nodes') or [] if isinstance(n, dict) and n.get('id') == node), None)
        if n is None or n.get('cat') or not n.get('sp'): return n
        cat = (self._row(n['sp']) or {}).get('cat')   # a place file holds only the row id: what makes a resource node is on the row
        return dict(n, cat=cat) if cat else n

    def _row(self, sid):
        for kind in ('species', 'nodes'):
            try: return json.load(open(os.path.join(self.root, 'data', kind, 'rows', sid[:2], sid + '.json'), encoding='utf-8'))
            except (OSError, ValueError): pass
        return None

    def _stage_errors(self, j, jid):
        """A journey is main or `stage: pilot` (#1443). Pilot: only bad data is refused (no stored picture needed). Main: no stop in a pilot place, and a stored cover picture once it has left pilot."""
        st = j.get('stage')
        if st not in (None, 'pilot'): return ['stage is "pilot" or absent: %r' % (st,)]
        if st == 'pilot': return []
        errs = []
        for s in network(j)[0]:
            try: p = json.load(open(os.path.join(self.root, 'data', 'places', str(s.get('eco')) + '.json'), encoding='utf-8'))
            except (OSError, ValueError, TypeError): continue
            if isinstance(p, dict) and p.get('stage') == 'pilot': errs.append('place %s is pilot: a main journey does not stop there (make the journey pilot)' % s['eco'])
        return errs

    def _has_picture(self, jid):
        import journey_pics
        try: return jid in journey_pics.load(self.root)['pics']   # the journey's record, or its row in the old list (#2020)
        except (OSError, ValueError): return False

    def _level_errors(self, stops):
        errs = []
        for s in stops:
            if not isinstance(s, dict) or not isinstance(s.get('eco'), str): continue
            try: p = json.load(open(os.path.join(self.root, 'data', 'places', s['eco'] + '.json'), encoding='utf-8'))
            except (OSError, ValueError): continue
            if p.get('level') == 'local': errs.append('place %s is local: a journey does not stop there' % s['eco'])
        return errs

    @staticmethod
    def _key(j):
        stops, _ = network(j)
        return (j.get('type'), j.get('species'), frozenset((s.get('eco'), s.get('node')) for s in stops if isinstance(s, dict)))

    def _problems(self, j, file_id, skip=None):
        """(errors, overlaps): why the journey is refused, and the journeys of the same species that share a stop (a person decides)."""
        errs = check(j, self.node_of, file_id=file_id)
        stops, _ = network(j)
        errs += self._level_errors(stops)
        errs += self._stage_errors(j, file_id)
        if not [s for s in j.get('sources') or [] if isinstance(s, dict) and s.get('u')]: errs.append('a journey has at least one source')
        k = self._key(j)
        errs += ['duplicate of %s' % o for o, x in sorted(self.items.items()) if o != skip and self._key(x) == k]
        mine = {(s.get('eco'), s.get('node')) for s in stops if isinstance(s, dict)}
        over = sorted(o for o, x in self.items.items() if o != skip and x.get('type') == j.get('type') and x.get('species') == j.get('species') and j.get('species')
                      and mine & {(s.get('eco'), s.get('node')) for s in network(x)[0]})
        return errs, over

    def _next_pos(self): return max([x['pos'] for x in self.items.values() if isinstance(x.get('pos'), int)] or [0]) + 1

    def _write(self, jid, j):
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.path(jid) + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(j, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path(jid)); self.items[jid] = j

    def add(self, draft, ledger=None, now=None, dry=False):
        if not isinstance(draft, dict): return _res('add', 'refused', None, dry, reason='draft', errors=['a draft is an object'])
        jid = draft.get('id')
        if jid in self.items: return _res('add', 'exists', jid, dry)
        j = _shape(draft); j.pop('pos', None)
        errs, over = self._problems(j, jid)
        steps = {'network': {'result': 'missing' if errs else 'found', 'detail': '; '.join(errs) or None}}
        if over: steps['overlap'] = {'result': 'found', 'detail': 'overlaps ' + ', '.join(over)}
        if errs:
            if ledger is not None and not dry and isinstance(jid, str) and jid: ledger.record(jid, steps, errs[0], now); ledger.commit()
            return _res('add', 'refused', jid, dry, steps, errs[0], errs)
        if not dry:
            self._write(jid, {'pos': self._next_pos(), **j})
            if ledger is not None: ledger.clear(jid); ledger.commit()
        return _res('add', 'added', jid, dry, steps)

    def update(self, jid, changes, dry=False):
        if jid not in self.items: return _res('update', 'refused', jid, dry, reason='no such journey', errors=['no journey %r' % jid])
        bad = [k for k in changes if k not in EDITABLE]
        if bad: return _res('update', 'refused', jid, dry, reason='field', errors=['%s cannot be changed (the id and pos never change)' % ', '.join(bad)])
        new = _shape(self.items[jid]); new.update(changes)
        leaving = new.get('stage') is None and self.items[jid].get('stage') == 'pilot'
        if 'stage' in changes and changes['stage'] is None: new.pop('stage', None)
        if 'stops' in changes and 'legs' not in changes: return _res('update', 'refused', jid, dry, reason='journey', errors=['change stops and legs together'])
        if new == self.items[jid]: return _res('update', 'unchanged', jid, dry)
        errs, over = self._problems(new, jid, skip=jid)
        errs = [e for e in errs if not e.startswith('id must be lowercase')]   # an id that exists keeps its name (greenturtleA, greenturtleB); only a new id follows the rule
        if leaving and not self._has_picture(jid): errs.append('a main journey has a stored cover picture (photos/journey_pictures.json); %s has none' % jid)
        if errs: return _res('update', 'refused', jid, dry, reason='journey', errors=errs)
        if not dry: self._write(jid, new)
        return _res('update', 'updated', jid, dry)

    def delete(self, jid, reason='', ledger=None, dry=False):
        if jid not in self.items: return _res('delete', 'refused', jid, dry, reason='no such journey', errors=['no journey %r' % jid])
        if not reason: return _res('delete', 'refused', jid, dry, reason='reason', errors=['a delete needs a reason'])
        try: links = json.load(open(os.path.join(self.dir, 'links.json'), encoding='utf-8'))
        except (OSError, ValueError): links = {}
        if isinstance(links, dict) and jid in (links.get('order') or []):
            return _res('delete', 'kept', jid, dry, reason='list', errors=['links.json still lists %s (change the list first)' % jid])
        if not dry:
            os.remove(self.path(jid)); self.items.pop(jid)
            if ledger is not None: ledger.clear(jid); ledger.commit()
        return _res('delete', 'removed', jid, dry)
