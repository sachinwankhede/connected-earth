#!/usr/bin/env python3
"""The one place that knows what a journey is (#1080, docs/ADD-JOURNEY.md sections 2, 4 and 5).

A journey is a small network: `stops` (a place id and a node id in that place's web) and `legs` (`a` and `b` are positions in `stops`;
`dir` is `both` or `ab`; `when` is an optional season sentence). Today's files are the smallest case: `ends` (two stops, one `both` leg) or
`from`/`to` (two stops, one `ab` leg). `network()` hands every caller one shape; `check()` returns the reasons a journey is refused.

This is step 4 of the order of work: the model and its rules, with tests, called by nothing yet. The add, update and delete operations and the
ledger come next in this module; nothing else writes a journey file.
"""
import re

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
