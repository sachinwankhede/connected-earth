#!/usr/bin/env python3
"""speciessource.py: where a species' Wikipedia sentence and conservation status came from (owner 18 Dec, #1662, item #1791).
`data/species/about_source.json` {Wikipedia title: {"rev": <revision id>, "at": "YYYY-MM-DD"}} is written by every job that writes data/species/about.json (jobs/about.py, addspecies, updatespecies),
so the sentence links to the exact revision it was read from (lib/sourcelinks.py: `wikipedia-revision`). A conservation entry carries its own `at` (the day it was read from Wikidata).
Old values have neither yet: the two limits below are today's counts and only fall, so a new value without its revision or date fails the data pull request. The re-check job (#1792) fills the old ones."""
import json, os, urllib.parse

ABOUT_UNSTAMPED_LIMIT = 5316   # titles in about.json (species and place names) with no revision recorded (18 Dec, #1662): a ratchet, lowered as the re-check job (#1792) records them; a new sentence always has one
CONSERVATION_UNDATED_LIMIT = 2508   # conservation entries with no `at` (18 Dec, #1662): the same ratchet

def path(root): return os.path.join(root, 'data', 'species', 'about_source.json')

def revision_of(get, title):
    """The revision id of the Wikipedia page `title` after redirects, or None when Wikipedia does not answer or the page does not exist. `get` is the polite client's get (lib/wm.py)."""
    d = get('https://en.wikipedia.org/w/api.php?action=query&prop=revisions&rvprop=ids&redirects=1&format=json&titles=' + urllib.parse.quote(title))
    for p in (((d or {}).get('query') or {}).get('pages') or {}).values():
        if 'missing' in p: continue
        for r in p.get('revisions') or []:
            if isinstance(r.get('revid'), int): return r['revid']
    return None

def stamp_many(root, items, today):
    """items: {title: revision id}. Records every title that has a revision (an int) in one write; returns how many."""
    items = {t: r for t, r in items.items() if isinstance(r, int)}
    if not items: return 0
    f = path(root); d = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}
    for t, r in items.items(): d[t] = {'rev': r, 'at': today}
    os.makedirs(os.path.dirname(f), exist_ok=True); tmp = f + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as h: json.dump(d, h, ensure_ascii=False, indent=0, sort_keys=True); h.flush(); os.fsync(h.fileno())
    os.replace(tmp, f); return len(items)

def stamp(root, title, rev, today):
    """Record the revision a sentence was read from. No revision: nothing is written, and the data check counts the sentence as unstamped."""
    return stamp_many(root, {title: rev}, today) == 1

def _load(root, *p):
    f = os.path.join(root, *p)
    return json.load(open(f, encoding='utf-8')) if os.path.exists(f) else None

def counts(root):
    """(sentences with no revision recorded, conservation entries with no date)."""
    about = _load(root, 'data', 'species', 'about.json') or {}; src = _load(root, 'data', 'species', 'about_source.json') or {}
    cons = _load(root, 'data', 'species', 'conservation.json') or {}
    return sum(1 for t in about if not isinstance((src.get(t) or {}).get('rev'), int)), sum(1 for v in cons.values() if not v.get('at'))

def check(root):
    a, c = counts(root); errs = []
    if a > ABOUT_UNSTAMPED_LIMIT: errs.append('%d species sentences have no Wikipedia revision recorded, over the limit of %d (#1662): the job that wrote them must call lib/speciessource.stamp' % (a, ABOUT_UNSTAMPED_LIMIT))
    if c > CONSERVATION_UNDATED_LIMIT: errs.append('%d conservation entries have no date, over the limit of %d (#1662): the job that wrote them must set `at`' % (c, CONSERVATION_UNDATED_LIMIT))
    return errs
