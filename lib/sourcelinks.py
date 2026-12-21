#!/usr/bin/env python3
"""sourcelinks.py: the ONE table that turns a stored id into the link that opens its data (owner 18 Dec, #1662).
A SOURCE is a link someone can open and find the data on. Where we store an id instead of the link (a GBIF occurrence id, a Wikidata id, a Wikipedia title), the id IS the source
only because a rule here makes the link, so the link is never stored a second time (it could drift from the id). A new kind of id needs a line in RULES (and a test) before data may carry it.
A check (inside its outline, within 5 km of a Wikipedia coordinate) is a rule, not a source: it is stored apart and never counts here.
check(root) lists every stored id that has no rule or the wrong shape; build/validate_data.py runs it."""
import json, os, re, urllib.parse

# kind -> (shape the stored id must have, function making the link)
RULES = {
    'gbif-occurrence': (re.compile(r'^\d+$'), lambda i: 'https://www.gbif.org/occurrence/%s' % i),
    'gbif-species': (re.compile(r'^\d+$'), lambda i: 'https://www.gbif.org/species/%s' % i),
    'wikidata': (re.compile(r'^Q\d+$'), lambda i: 'https://www.wikidata.org/wiki/%s' % i),
    'wikipedia-title': (re.compile(r'^\S.*$'), lambda i: 'https://en.wikipedia.org/wiki/%s' % urllib.parse.quote(i.replace(' ', '_'), safe='_(),:\'!*-.')),
    'osm-feature': (re.compile(r'^[NWR]\d+$'), lambda i: 'https://nominatim.openstreetmap.org/ui/details.html?osmtype=%s&osmid=%s' % (i[0], i[1:])),
    'padus-unit': (re.compile(r'^\S.*$'), lambda i: __import__('outline_records').padus_page(i)),
    'wikipedia-revision': (re.compile(r'^\d+$'), lambda i: 'https://en.wikipedia.org/w/index.php?oldid=%s' % i),
}

def link(kind, ident):
    """The link for a stored id, or None when the kind has no rule or the id has the wrong shape."""
    rule = RULES.get(kind)
    if not rule or not isinstance(ident, (str, int)) or not rule[0].match(str(ident)): return None
    return rule[1](str(ident))

def name_link(r):
    """The link that shows a species row's name (#1852), built from the row and its `nameFrom` {src, at[, id]}: nothing stores the link. wikipedia-title: the page named by the row's name; wikipedia-page: the row's page (`wiki`); wikipedia-redirect: the redirect page of the name itself (not followed); wikidata and gbif: their `id`. A row that still stores a `link` (before the species run that drops it) returns that. None when the record cannot make one."""
    nf = (r or {}).get('nameFrom') or {}; s = nf.get('src')
    if nf.get('link'): return nf['link']
    if s == 'wikipedia-title': return link('wikipedia-title', r.get('name'))
    if s == 'wikipedia-page': return link('wikipedia-title', r.get('wiki'))
    if s == 'wikipedia-redirect' and r.get('name'): return 'https://en.wikipedia.org/w/index.php?title=%s&redirect=no' % urllib.parse.quote(str(r['name']).replace(' ', '_'))
    if s == 'wikidata': return link('wikidata', nf.get('id'))
    if s == 'gbif': return link('gbif-species', nf.get('id'))
    return None

def compact_name_from(nf):
    """A `nameFrom` as the writers give it ({src, link, at}) becomes what a row stores: {src, at} plus the `id` of the Wikidata item or GBIF species (the link comes from `name_link`). Already compact: unchanged."""
    if not isinstance(nf, dict) or 'link' not in nf: return nf
    out = {'src': nf.get('src'), 'at': nf.get('at')}
    if nf.get('src') in ('wikidata', 'gbif'): out['id'] = str(nf['link']).rstrip('/').rsplit('/', 1)[-1]
    return out

def evidence_link(e):
    """The link of a place's area evidence `gbif:<taxon key>:<shape>:<occurrence id>` (#1456); a URL is itself the link; the bare word `search` has none (#1519)."""
    if isinstance(e, str) and e.startswith('http'): return e
    p = e.split(':') if isinstance(e, str) else []
    return link('gbif-occurrence', p[3]) if len(p) == 4 and p[0] == 'gbif' and link('gbif-species', p[1]) else None

OUTLINE_UNLINKED_LIMIT = 0   # every outline record has a link to its source (#1794): PAD-US by unit name, OpenStreetMap and Wikidata by exact id or page; a new outline must store its page or id

def outline_link(rec, outline):
    """The link of one outline's source: PAD-US by the unit name the outline file holds (`n`), OpenStreetMap and Wikidata by the record's `oid` (or the page a newer record stores), the ecoregion set by its page. None when it has none."""
    src = (rec or {}).get('source')
    if src == 'padus': return link('padus-unit', (outline or {}).get('n'))
    if rec.get('page'): return rec['page']
    if src == 'osm': return link('osm-feature', rec.get('oid'))
    if src == 'wikidata': return link('wikidata', rec.get('oid'))
    return None

def outlines_unlinked(root):
    """Ids of outline records whose source has no link."""
    import outline_records; recs = outline_records.read_all(root) or {}; out = []
    for pid, rec in sorted(recs.items()):
        if not isinstance(rec, dict) or not rec.get('source'): continue
        o = _load(root, 'data', 'outlines', pid + '.json')
        if not outline_link(rec, o): out.append(pid)
    return out

def _load(root, *p):
    f = os.path.join(root, *p)
    return json.load(open(f, encoding='utf-8')) if os.path.exists(f) else None

def check(root):
    """Problems: an id that cannot become a link. Bare `search` evidence is left to place_inputs (its own ratchet, #1519)."""
    errs = []
    d = os.path.join(root, 'data', 'place_inputs')
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not n.endswith('.json'): continue
        for sid, e in sorted((json.load(open(os.path.join(d, n), encoding='utf-8')).get('area') or {}).items()):
            if e != 'search' and not evidence_link(e): errs.append('place %s: area evidence for %s is %r, which no rule in lib/sourcelinks.py turns into a link' % (n[:-5], sid, str(e)[:60]))
    import species as _sp0
    for sid, r in sorted(_sp0.table(root).items()):
        v = r.get('cons') or {}
        if v.get('c') and not link('wikidata', v.get('q')): errs.append('conservation %s: Wikidata id %r has no link rule' % (sid, v.get('q')))
    # a hand-written entry (src manual, a rank-level decision) has no GBIF key by design; its note is not a link, a gap the audit counts (#1662)
    import species as _spc
    for sid, v in sorted(_spc.taxonomy(root).items()):
        if v.get('src') != 'manual' and not link('gbif-species', v.get('key')): errs.append('taxonomy %s: GBIF key %r has no link rule' % (sid, v.get('key')))
    un = outlines_unlinked(root)
    if len(un) > OUTLINE_UNLINKED_LIMIT: errs.append('%d outline records have no link to their source, over the limit of %d (#1794), first %s: the job that wrote them must store the page or the exact id (oid)' % (len(un), OUTLINE_UNLINKED_LIMIT, un[0]))
    return errs[:50]

if __name__ == '__main__':
    import sys
    out = check(sys.argv[1] if len(sys.argv) > 1 else '.'); print('\n'.join(out) or 'every stored id has a link rule'); sys.exit(1 if out else 0)
