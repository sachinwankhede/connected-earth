#!/usr/bin/env python3
"""creation_ledger.py: the one writer of the refusal ledger (docs/ADD-SPECIES.md; the same record shape serves species, places and journeys, one file per kind).

A candidate that was refused (no licensed picture, no summary, a conflict) is written down here with the result of every step, so the list of refusals is the list of what to fix or which source to add next.
It is tried again after the hold (contracts.LEDGER_HOLD_DAYS). The file is data/ledger/<kind>.json, {key: {steps: {step: {result: found|missing|skipped, detail}}, reason, tried, hold_until, attempts}}, written through a temporary name and os.replace.
The key is the candidate's own (a Wikipedia title for a species). Nothing here knows what a species, a place or a journey is."""
import datetime, glob, hashlib, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import contracts
from place_photos import _read, _write_json

RESULTS = ('found', 'missing', 'skipped')


def entry_path(root, kind, key):
    """#2030: one file per refused candidate, data/ledger/<kind>/<first two letters of the name>/<name>.json; the name is a readable slug of the key plus a short hash, the real key is stored inside."""
    slug = re.sub(r'[^a-z0-9]+', '-', key.lower()).strip('-')[:60] or 'x'; h = hashlib.sha1(key.encode('utf-8')).hexdigest()[:8]
    return os.path.join(root, 'data', 'ledger', kind, slug[:2], '%s-%s.json' % (slug, h))


def has_entries(root, kind): return os.path.isdir(os.path.join(root, 'data', 'ledger', kind))


def read_all(root, kind):
    """{key: entry}: from the per-candidate files, or from the old combined data/ledger/<kind>.json until the first commit moves it."""
    if has_entries(root, kind):
        out = {}
        for f in glob.glob(os.path.join(root, 'data', 'ledger', kind, '*', '*.json')):
            with open(f, encoding='utf-8') as h: j = json.load(h)
            out[j['key']] = j['entry']
        return out
    return _read(os.path.join(root, 'data', 'ledger', kind + '.json'))


def _day(now):
    if now is None: return datetime.date.today()
    return now.date() if isinstance(now, datetime.datetime) else now


class Ledger:
    def __init__(self, kind, root='.'):
        self.kind = kind; self.root = root; self.path = os.path.join(root, 'data', 'ledger', kind + '.json'); self.rows = read_all(root, kind)
        self._saved = json.loads(json.dumps(self.rows)) if has_entries(root, kind) else {}

    def get(self, key): return self.rows.get(key)

    def record(self, key, steps, reason, now=None):
        """Write down a refusal. `steps` is {step: {result, detail}}; every step that ran is in it. A second refusal of the same key counts an attempt."""
        if not reason: raise ValueError('a refusal needs a reason')
        if not steps: raise ValueError('a refusal needs the steps that ran')
        for name, s in steps.items():
            if s.get('result') not in RESULTS: raise ValueError('step %r: result %r is not one of %s' % (name, s.get('result'), RESULTS))
        day = _day(now)
        self.rows[key] = {'steps': {n: {k: v for k, v in s.items() if k in ('result', 'detail') and v is not None} for n, s in steps.items()},
                          'reason': reason, 'tried': day.isoformat(), 'hold_until': (day + datetime.timedelta(days=contracts.LEDGER_HOLD_DAYS)).isoformat(),
                          'attempts': int(self.rows.get(key, {}).get('attempts', 0)) + 1}

    def clear(self, key):
        """The candidate was added: it leaves the ledger."""
        self.rows.pop(key, None)

    def due(self, now=None):
        """Keys whose hold has ended, oldest first: the weekly retry takes these."""
        d = _day(now).isoformat()
        return sorted((k for k, r in self.rows.items() if r['hold_until'] <= d), key=lambda k: (self.rows[k]['hold_until'], k))

    def by_reason(self):
        """{reason: count}: how many refusals each reason caused (the priority list for the next source)."""
        out = {}
        for r in self.rows.values(): out[r['reason']] = out.get(r['reason'], 0) + 1
        return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))

    def commit(self):
        for key, e in self.rows.items():   # only the candidates whose entry changed are written (#2030)
            if self._saved.get(key) != e: _write_json(entry_path(self.root, self.kind, key), {'key': key, 'entry': e}, indent=1)
        for key in set(self._saved) - set(self.rows):
            try: os.remove(entry_path(self.root, self.kind, key))
            except OSError: pass
        if self.rows or os.path.exists(self.path) or self._saved: os.makedirs(os.path.join(self.root, 'data', 'ledger', self.kind), exist_ok=True)
        try: os.remove(self.path)   # the old combined file goes once every entry is written
        except OSError: pass
        self._saved = json.loads(json.dumps(self.rows))
