#!/usr/bin/env python3
"""jobs/summaries.py: the one-sentence Wikipedia summary of each state park or refuge without a story, stored on the place with its source (#1969, #1662).
For every such place with no `summary`: read the first sentence of the Wikipedia article its source names (and the revision it was read at), clean it, and write `summary` {text, from {title, rev, at}}. No sentence (a page that gives none, a broken extract) means no `summary`: no text beats a broken one.
Writes `updateplaces` lines ([{"id", "set": {"summary": {...}}}]) through data-updateplaces (what=summaries); writes no data itself. Text is CC BY-SA. Usage: summaries.py --out lines.json [--max 300]"""
import argparse, datetime, glob, json, os, re, sys, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import placesummary, species, wm

ABBREV = re.compile(r'(?:^|\s)(?:St|Mt|Ft|Dr|Co|Jr|Sr|No|Mrs|Mr|Ms|Inc|Ltd|Ave|Blvd|Rd|vs|etc|Twp|Hwy|Rte|Gen|Col|Lt|Gov|Rev|Sen|Rep|Pt|Mts|Cty)\.$')   # Wikipedia's one-sentence extract stops at these ("... near St.")
DISAMBIG = re.compile(r'\b(may|can) (also )?refer to\b|\bis the name of (several|many|two|three)\b|\bmay stand for\b', re.I)   # a disambiguation page, not an article (#1969)
INITIAL = re.compile(r'(?:^|[\s(])(?:[A-Z]\.)+$')   # "J.", "U.S." or "G.W." is not a sentence end: a sentence that really ends so joins the next one and is then over the word limit, so it gets no summary rather than a cut one
def first_sentence(t):
    """The first whole sentence of the intro text `t`: a full stop followed by a capital ends it unless it follows an abbreviation ("St.", "Mt.") or an initial. Wikipedia's own one-sentence extract stops at "St." ("... near St."), so the intro is read whole and split here (#1969)."""
    t = (t or '').strip().split('\n')[0].strip()
    for m in re.finditer(r'[.!?]["\')]?\s+(?=["\'(]?[A-Z0-9])', t):
        c = t[:m.end()].strip()
        if ABBREV.search(c) or INITIAL.search(c): continue
        return c
    return t

NEARBY = re.compile(r'\b(?:near|of|from|outside|in|to)\s+(?:the\s+)?(?:unincorporated community|census-designated place)\b', re.I)   # a park near such a place is still a park; "X is an unincorporated community" is not (#1969)
LIST = re.compile(r'^(this is )?(a )?(list|lists|index|outline) of\b|\blist of\b', re.I)

def clean_why(t):
    """(sentence, '') for a usable summary sentence, else ('', why it was dropped)."""
    t = (t or '').strip().split('\n')[0]   # the first paragraph only
    while re.search(r'\([^()]*\)', t): t = re.sub(r'\s*\([^()]*\)', '', t)     # pronunciations, conversions, dates
    t = re.sub(r'\s+', ' ', t).strip(); t = re.sub(r'\s*,(\s*,)+', ',', t); t = re.sub(r'\s+([,.;])', r'\1', t); t = re.sub(r',\s+(is|was|are|lies|has)\b', r' \1', t)   # what is left where a bracket was
    if not t: return '', 'the article has no first sentence'
    if DISAMBIG.search(t[:200]): return '', 'the page is a disambiguation page, not an article'
    t = first_sentence(t)
    if LIST.search(t): return '', 'the sentence is about a list'
    if ABBREV.search(t): return '', 'the sentence is cut at an abbreviation'
    if '(' in t or ')' in t or not re.search(r'[.!?]["\']?$', t): return '', 'the extract is cut inside a bracket or is not a whole sentence'
    if species.NOT_ABOUT.search(NEARBY.sub('', t)): return '', 'the sentence is not about the place'
    if len(t.split()) > placesummary.MAXW: return '', 'the sentence is over %d words' % placesummary.MAXW
    if len(t) < 30: return '', 'the sentence is too short'
    return t, ''

def clean(t):
    return clean_why(t)[0]

def todo(root):
    """(place id, article title) for each park without a story and without a summary, in id order."""
    out = []
    for f in sorted(glob.glob(os.path.join(root, 'data', 'places', '*.json'))):
        if os.path.basename(f) in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        p = json.load(open(f, encoding='utf-8'))
        if not isinstance(p, dict) or not placesummary.wants(p) or p.get('summary'): continue
        t = placesummary.title_of(p)
        if t and not LIST.search(t): out.append((p['id'], t))   # a source page that is itself a list names no one place
    return out

def read(get, titles):
    """{requested title: (sentence, revision)} for the titles Wikipedia answers (redirects followed); a title it does not answer is left out."""
    d = get('https://en.wikipedia.org/w/api.php?action=query&prop=extracts|revisions&rvprop=ids&exintro=1&explaintext=1&exlimit=20&redirects=1&format=json&titles=' + urllib.parse.quote('|'.join(titles)))
    q = (d or {}).get('query') or {}; redir = {}
    for k in ('normalized', 'redirects'):
        for r in q.get(k, []): redir[r['from']] = r['to']
    pages = {}
    for p in (q.get('pages') or {}).values():
        revs = p.get('revisions') or []
        if 'missing' not in p and revs and isinstance(revs[0].get('revid'), int): pages[p['title']] = (p.get('extract', ''), revs[0]['revid'])
    out = {}
    for x in titles:
        y = x
        while y in redir and redir[y] != y: y = redir[y]
        if y in pages: out[x] = pages[y]
    return out

def lines(root, get, today, limit=300, why=None):
    """The summaries to write. With `why` (a list), (place id, title, cause) is appended for each place that gets none."""
    out = []; pending = todo(root)[:limit]
    for i in range(0, len(pending), 20):
        b = pending[i:i + 20]; got = read(get, [t for _, t in b])
        for pid, t in b:
            if t not in got:
                if why is not None: why.append((pid, t, 'Wikipedia has no page under this title', ''))
                continue
            text, rev = got[t]; text, cause = clean_why(text)
            if not text and why is not None: why.append((pid, t, cause, got[t][0]))
            if text: out.append({'id': pid, 'set': {'summary': {'text': text, 'from': {'title': t, 'rev': rev, 'at': today}}}})
    return out

def retire_old_file(root):
    """Deletes data/text/summaries.json, the combined file the sentences came from before they moved onto the places (#1969). A dry run only touches the runner's copy: nothing is committed then. Returns True when a file was removed."""
    f = os.path.join(root, 'data', 'text', 'summaries.json')
    if os.path.exists(f): os.remove(f); return True
    return False

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--out', required=True); a.add_argument('--max', type=int, default=300); a = a.parse_args()
    why = []; ls = lines(ROOT, wm.get, datetime.date.today().isoformat(), a.max, why); json.dump(ls, open(a.out, 'w'), ensure_ascii=False)
    if retire_old_file(ROOT): print('removed data/text/summaries.json (the sentences are read again from Wikipedia and stored on the places)')
    print('%d places get a summary (of %d park places without one)' % (len(ls), len(todo(ROOT))))
    nopage = [(q['id'], q.get('stage') or 'main') for q in (json.load(open(f, encoding='utf-8')) for f in sorted(glob.glob(os.path.join(ROOT, 'data', 'places', '*.json'))) if os.path.basename(f) not in ('links.json', 'order.json', 'species.json', 'bounds.json')) if isinstance(q, dict) and placesummary.wants(q) and not q.get('summary') and not placesummary.title_of(q)]
    print('%d park places have no Wikipedia source page (%d main, %d pilot): they need their own article first' % (len(nopage), sum(1 for x in nopage if x[1] == 'main'), sum(1 for x in nopage if x[1] == 'pilot')))
    for c in sorted({w[2] for w in why}):   # why the others get none (#1969): one line per place, so the cause can be fixed where it arises
        print('%d: %s' % (sum(1 for w in why if w[2] == c), c))
        for pid, t, _, raw in [w for w in why if w[2] == c]: print('   %s  "%s"%s' % (pid, t, ('  <- ' + repr(raw[:260])) if ('cut' in c) and raw else ''))
