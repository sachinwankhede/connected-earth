#!/usr/bin/env python3
"""speciessource.py: where a species' Wikipedia sentence and conservation status came from (owner 18 Dec, #1662, item #1791).
`data/species/about_source.json` {Wikipedia title: {"rev": <revision id>, "at": "YYYY-MM-DD"}} is written by every job that writes data/species/about.json (jobs/about.py, addspecies, updatespecies),
so the sentence links to the exact revision it was read from (lib/sourcelinks.py: `wikipedia-revision`). A conservation entry carries its own `at` (the day it was read from Wikidata).
Old values have neither yet: the two limits below are today's counts and only fall, so a new value without its revision or date fails the data pull request. The re-check job (#1792) fills the old ones."""
import re, json, os, urllib.parse

ABOUT_UNSTAMPED_LIMIT = 5   # titles in about.json (species and place names) with no revision recorded (18 Dec, #1662): a ratchet, lowered as the re-check job (#1792) records them; a new sentence always has one
NAME_UNSOURCED_LIMIT = 0   # species rows (taxa) with a name and no `nameFrom` (19 Dec, #1802 stage 4): the same ratchet; the name-source job (jobs/recheck.py namefrom) sets it for each row and the limit goes to 0 when it has run
CONSERVATION_UNDATED_LIMIT = 0   # conservation entries with no `at` (18 Dec, #1662): the same ratchet

def path(root): return os.path.join(root, 'data', 'species', 'about_source.json')

def revision_of(get, title):
    """The revision id of the Wikipedia page `title` after redirects, or None when Wikipedia does not answer or the page does not exist. `get` is the polite client's get (lib/wm.py)."""
    d = get('https://en.wikipedia.org/w/api.php?action=query&prop=revisions&rvprop=ids&redirects=1&format=json&titles=' + urllib.parse.quote(title))
    for p in (((d or {}).get('query') or {}).get('pages') or {}).values():
        if 'missing' in p: continue
        for r in p.get('revisions') or []:
            if isinstance(r.get('revid'), int): return r['revid']
    return None

def page_missing(get, title):
    """True only when Wikipedia answered and says the page `title` does not exist (#1935). No answer at all is not 'missing': the entry stays blank and the next run tries again."""
    d = get('https://en.wikipedia.org/w/api.php?action=query&prop=info&redirects=1&format=json&titles=' + urllib.parse.quote(title))
    pages = ((d or {}).get('query') or {}).get('pages') or {}
    return bool(pages) and all('missing' in p for p in pages.values())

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
    """(sentences with no revision recorded, conservation entries with no date). An empty entry (Wikipedia has no page for the title) holds no sentence, so it needs no revision."""
    about = _load(root, 'data', 'species', 'about.json') or {}; src = _load(root, 'data', 'species', 'about_source.json') or {}
    import species as _s
    cons = [r['cons'] for r in _s.table(root).values() if r.get('cons')]   # the status each species row carries (#1802 stage 3)
    return sum(1 for t, v in about.items() if v and not isinstance((src.get(t) or {}).get('rev'), int)), sum(1 for v in cons if not v.get('at'))

def row_errors(root):
    """A species row that records where its sentence came from (`aboutFrom`, #1802) must say it fully and truthfully: the row has a sentence, the title is the row's own Wikipedia page, the revision is a whole number and the day is a date."""
    import glob, re
    errs = []; stamps = _load(root, 'data', 'species', 'about_source.json') or {}
    for f in sorted(glob.glob(os.path.join(root, 'data', 'species', 'rows', '*', '*.json'))):
        with open(f, encoding='utf-8') as h: r = json.load(h)
        nf = r.get('nameFrom')
        if nf is not None:   # where the name is shown (#1799): a day and what makes its link (src, id; the link is built by lib/sourcelinks.name_link, #1852)
            nid = r.get('sid') or os.path.basename(f)[:-5]; norm = lambda t: ' '.join((t or '').replace('_', ' ').split()).lower()
            import sourcelinks
            if isinstance(nf, dict) and 'link' in nf: errs.append('%s: nameFrom stores a link; the link is built from the ids (src, id), not stored (#1852)' % nid)
            if not isinstance(nf, dict) or not str(sourcelinks.name_link(r) or '').startswith('https://') or not re.match(r'^\d{4}-\d\d-\d\d$', str(nf.get('at'))): errs.append('%s: nameFrom needs a day and ids that make a link (src, and the Wikidata or GBIF id; #1852)' % nid)
        a = r.get('aboutFrom')
        if a is None:   # a sentence read from a stamped page must say where it came from; the species job step `recheck.py fill` sets it (#1813)
            st = stamps.get(r.get('wiki')) or {}
            if r.get('about') and isinstance(st.get('rev'), int) and st.get('at') and r.get('sk') in ('taxon', 'group'): errs.append('%s: has a sentence from a stamped page but no aboutFrom (run jobs/recheck.py fill, #1813)' % (r.get('sid') or os.path.basename(f)[:-5]))
            continue
        sid = r.get('sid') or os.path.basename(f)[:-5]
        if not r.get('about'): errs.append('%s: aboutFrom without a sentence' % sid)
        elif not isinstance(a, dict) or a.get('title') != r.get('wiki'): errs.append('%s: aboutFrom names page %r but the row\'s page is %r' % (sid, (a or {}).get('title') if isinstance(a, dict) else a, r.get('wiki')))
        elif not isinstance(a.get('rev'), int) or not re.match(r'^\d{4}-\d\d-\d\d$', str(a.get('at'))): errs.append('%s: aboutFrom needs a whole-number revision and a day' % sid)
    return errs

SPECIES_FILES = {'rows', 'about.json', 'about_source.json', 'order_names.json', 'search_vocabulary.json', 'tab_groups.json',
                 'taxonomy_manual.json', 'taxonomy_renamed.json', 'taxonomy_review.json'}
RETIRING = set()   # nothing is waiting to be retired: the conservation files went in #1802 stage 3b, taxonomy.json in stage 2d

def file_errors(root):
    """data/species/ holds the per-species rows plus these named lists; a species fact has one home, its row (#1802). A new shared file there, such as a per-species table beside the rows, fails here: put the fact in the row, or name the list in SPECIES_FILES with a reason in the pull request."""
    d = os.path.join(root, 'data', 'species')
    if not os.path.isdir(os.path.join(d, 'rows')): return []   # a tree without rows is a test fixture in the older one-file shape
    return ['data/species/%s is not a known file: a fact about one species goes in its row (data/species/rows), not in a shared file (#1802)' % n for n in sorted(os.listdir(d)) if n not in SPECIES_FILES | RETIRING]

def name_unsourced(root):
    import species as _s
    return sum(1 for r in _s.table(root).values() if r.get('sk') == 'taxon' and r.get('name') and not r.get('nameFrom'))

TL_UNSOURCED_LIMIT = 0   # species rows (taxa) with a trophic level and no `tlFrom` (20 Dec, #1662): a derived value records the rule that made it, not a link (owner, 17 Dec); `jobs/recheck.py tlfrom` records it for the rows we hold, then the limit falls to 0
ABOUT_UNSOURCED_LIMIT = 0   # species rows (taxa and groups) with a sentence and no `aboutFrom` (19 Dec, #1802 stage 4): the same ratchet; `jobs/recheck.py aboutrefresh` reads each page again and sets both, then the limit falls to what is held

DESC_RULES = ('role-v1', 'legacy', 'addspecies')   # how a species description was made (`descFrom` {rule, at}; #1921, #1662): role-v1 = the template `Name (Latin): <role from the trophic level>. Recorded N times near the park in GBIF.` (jobs/autogen.py), legacy = written before records were kept (day unknown), addspecies = given by the candidate that added the row
DESC_UNSOURCED_LIMIT = 0   # species rows with a description and no `descFrom` (20 Dec, #1921): a ratchet; `jobs/recheck.py descfrom` records it for the rows we hold, then the limit falls to 0
DESC_STORED_ROLE_LIMIT = 0   # rows of rule role-v1 that still store the sentence (21 Dec, #1921 step 3): a role-v1 sentence is built, not stored; the job `jobs/recheck.py descmove` dropped the 2,622 stored ones
DESC_LEGACY_LIMIT = 1925   # rows whose description is `legacy` (written, origin unknown): only falls as the sourced summary replaces it
_ROLES = ('a plant that turns sunlight into food', 'eats plants or other primary food sources', 'hunts or scavenges other animals', 'a top predator in this web')
_TEMPLATE = re.compile(r'^.+ \(.+\): (%s)\. Recorded [\d,]+ times? near the park in GBIF\.$' % '|'.join(re.escape(x) for x in _ROLES))

def desc_rule(desc):
    """'role-v1' when a description is exactly the autogen template, else 'legacy' (written, origin unknown)."""
    return 'role-v1' if _TEMPLATE.match(desc or '') else 'legacy'

def desc_counts(root):
    """(rows with a description and no `descFrom`, rows whose description is legacy, rows whose descFrom does not tell the truth)."""
    import species as _s
    un = lg = bad = 0
    for r in _s.table(root).values():
        f = r.get('descFrom')
        if not r.get('desc'):
            if isinstance(f, dict) and f.get('rule') == 'role-v1':   # #1921: a role-v1 row stores no sentence, the build makes it, so the row must hold what the sentence needs
                import roledesc
                if not roledesc.sentence(r.get('name'), r.get('latin'), r.get('tl')) or not re.match(r'^\d{4}-\d\d-\d\d$', str(f.get('at'))): bad += 1
            continue
        if not f: un += 1; continue
        if not isinstance(f, dict) or f.get('rule') not in DESC_RULES or (f['rule'] != 'legacy' and not re.match(r'^\d{4}-\d\d-\d\d$', str(f.get('at')))): bad += 1
        elif f['rule'] == 'legacy': lg += 1
        elif f['rule'] == 'role-v1' and desc_rule(r['desc']) != 'role-v1': bad += 1
    return un, lg, bad

def desc_stored_role(root):
    """Rows of rule role-v1 that still store the sentence (#1921 step 3): it is built from the row and the node count, so a stored copy can only go stale."""
    import species as _s
    return sum(1 for r in _s.table(root).values() if r.get('desc') and (r.get('descFrom') or {}).get('rule') == 'role-v1')

def tl_unsourced(root):
    import species as _s
    return sum(1 for r in _s.table(root).values() if r.get('sk') == 'taxon' and r.get('tl') in (1, 2, 3, 4) and not r.get('tlFrom'))

def about_unsourced(root):
    import species as _s
    return sum(1 for r in _s.table(root).values() if r.get('sk') in ('taxon', 'group') and r.get('about') and not r.get('aboutFrom'))

def check(root):
    a, c = counts(root); errs = row_errors(root) + file_errors(root); u = name_unsourced(root)
    if u > NAME_UNSOURCED_LIMIT: errs.append('%d species names have no record of where they are shown, over the limit of %d (#1802): the job that wrote the name must set `nameFrom` (jobs/recheck.py namefrom)' % (u, NAME_UNSOURCED_LIMIT))
    t = tl_unsourced(root)
    if t > TL_UNSOURCED_LIMIT: errs.append('%d species trophic levels have no record of the rule that set them, over the limit of %d (#1662): the writer must set `tlFrom` (jobs/recheck.py tlfrom)' % (t, TL_UNSOURCED_LIMIT))
    n = about_unsourced(root)
    if n > ABOUT_UNSOURCED_LIMIT: errs.append('%d species sentences have no record of the page and revision they were read from, over the limit of %d (#1802): the job that wrote the sentence must set `aboutFrom` (jobs/recheck.py aboutrefresh)' % (n, ABOUT_UNSOURCED_LIMIT))
    du, dl, db = desc_counts(root)
    if du > DESC_UNSOURCED_LIMIT: errs.append('%d species descriptions have no record of how they were made, over the limit of %d (#1921): the writer must set `descFrom` (jobs/recheck.py descfrom)' % (du, DESC_UNSOURCED_LIMIT))
    if dl > DESC_LEGACY_LIMIT: errs.append('%d species descriptions are legacy (origin unknown), over the limit of %d (#1921): a new description must name its rule' % (dl, DESC_LEGACY_LIMIT))
    ds = desc_stored_role(root)
    if ds > DESC_STORED_ROLE_LIMIT: errs.append('%d species rows of rule role-v1 store their description, over the limit of %d (#1921): a role-v1 sentence is built by the build from the row and the node count `rc`, never stored' % (ds, DESC_STORED_ROLE_LIMIT))
    if db: errs.append('%d species descriptions have a `descFrom` that is not a known rule with a day, or says role-v1 for text that is not that template, or for a row that stores no text and lacks a name, a Latin name or a trophic level (#1921)' % db)
    if a > ABOUT_UNSTAMPED_LIMIT: errs.append('%d species sentences have no Wikipedia revision recorded, over the limit of %d (#1662): the job that wrote them must call lib/speciessource.stamp' % (a, ABOUT_UNSTAMPED_LIMIT))
    if c > CONSERVATION_UNDATED_LIMIT: errs.append('%d conservation entries have no date, over the limit of %d (#1662): the job that wrote them must set `at`' % (c, CONSERVATION_UNDATED_LIMIT))
    return errs
