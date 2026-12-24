#!/usr/bin/env python3
"""research.py <place id>: gather the source material for one place into research/<id>.md (for writing and checking its story and links).
Version 1 contents: Wikipedia text of the place's article(s), the place's own data (species, current story), and what GloBI records
say about each feeding link. Every item names its source and the date it was retrieved. Capped at about 40 KB.
Run by the data-gemini-stories workflow (research job) (open internet); set RESEARCH_OFFLINE=1 to skip the web calls when testing the layout."""
import datetime, json, os, re, sys, urllib.parse
here = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(here)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))
sys.path.insert(0, here); import wm
sys.path.insert(0, os.path.join(ROOT, 'build')); import species   # joins each node with its species-table row, so a node has its common name
CAP = 40_000; WIKI_CHARS = 9_000; MAX_LINKS = 60
OFFLINE = bool(os.environ.get('RESEARCH_OFFLINE'))
TODAY = datetime.date.today().isoformat()
REVS = {}   # page title -> the revision number the text was read from (#1795)

def load(pid):
    p = os.path.join(ROOT, 'data', 'places', pid + '.json')
    if os.path.exists(p): return species.load(p)   # not the raw file: its auto nodes carry only a short id ("americanbeaver", "northerncardin"), which a story writer then copies as the name (#779)
    sys.exit('no such place: ' + pid)

def wiki_titles(e):
    t = []
    if e.get('imgwiki'): t.append(e['imgwiki'])      # the place's own article first: sources can be species pages (Congo Basin: elephant, bonobo)
    for s in (e.get('sources') or []):
        m = re.search(r'wikipedia\.org/wiki/([^#?]+)', s.get('url', ''))
        if m: t.append(urllib.parse.unquote(m.group(1)).replace('_', ' '))
    seen = []; [seen.append(x) for x in t if x not in seen]; return seen

def is_list_page(txt):
    """True for a Wikipedia disambiguation page: it says "may refer to:" at its start."""
    return bool(re.search(r'\bmay (?:also )?refer to\b', (txt or '')[:300]))

def wiki_text(title):
    if OFFLINE: return None, None
    d = wm.get('https://en.wikipedia.org/w/api.php?action=query&prop=extracts|revisions&rvprop=ids&explaintext=1&redirects=1&format=json&titles=' + urllib.parse.quote(title))
    pages = list(((d or {}).get('query') or {}).get('pages', {}).values())
    if not pages or not pages[0].get('extract'): return None, None
    txt = pages[0]['extract']
    if is_list_page(txt): return None, None   # a "may refer to" page is not the place's article: stories were written from one (mawells, 24 Dec)
    REVS[pages[0]['title']] = ((pages[0].get('revisions') or [{}])[0]).get('revid')
    txt = re.split(r'\n== (?:See also|References|External links|Further reading|Notes|Bibliography) ==', txt)[0]
    txt = re.sub(r'\n{3,}', '\n\n', txt).strip()
    return pages[0]['title'], txt[:WIKI_CHARS] + ('\n[...trimmed]' if len(txt) > WIKI_CHARS else '')

GLOBI_FAILS = [0]   # failures in a row; after 3 the service is taken to be down and is not asked again this run

def globi(eater, food):
    if OFFLINE or GLOBI_FAILS[0] >= 3: return None
    u = 'https://api.globalbioticinteractions.org/interaction?sourceTaxon=%s&targetTaxon=%s&interactionType=eats&type=json.v2&limit=5' % (urllib.parse.quote(eater), urllib.parse.quote(food))
    try: d = wm.get(u)
    except RuntimeError as e:   # one failing lookup must not stop a whole batch: the link is shown as "not queried"
        GLOBI_FAILS[0] += 1; print('globi: %s' % e); return None
    GLOBI_FAILS[0] = 0
    return d if isinstance(d, list) else None

def species_line(sp):
    """The species of a place as 'Common name (Latin name)', comma separated; a node without a name falls back to its id."""
    return ', '.join('%s (%s)' % (n.get('name') or n['id'], n.get('latin') or n.get('sp') or '') for n in sp)

def build(e, pid):
    """The research text of one joined place (as load() returns it). main() writes it to research/<id>.md; the add-place job builds it before the place file exists."""
    nodes = {n['id']: n for n in e['nodes']}; ev = e.get('ev') or {}
    name = lambda i: (nodes.get(i) or {}).get('name') or i
    out = ['# Research file: %s (%s)\n' % (e['name'], pid), 'Retrieved %s. Each section names its source. Nothing here is verified beyond what the source says.\n' % TODAY]
    out += ['## 1. Where the place is', '%s. Coordinates %s, %s. Kind: %s.\n' % (e.get('place'), e.get('lat'), e.get('lon'), e.get('kind'))]
    out += ['## 2. What the app says today', '**Story:** %s\n' % (e.get('story') or '(none)'), '**Why it matters:** %s\n' % (e.get('matters') or '(none)'), '**Current notes on sources:** %s\n' % (e.get('notes') or '(none)'),
            '**Current sources:** ' + '; '.join('%s <%s>' % (s.get('title'), s.get('url')) for s in (e.get('sources') or [])) + '\n']
    sp = [n for n in e['nodes'] if not n.get('cat')]
    out += ['## 3. Species in the app (%d)' % len(sp), species_line(sp) + '\n']
    out += ['## 4. Wikipedia text']
    for t in wiki_titles(e)[:3]:
        title, txt = wiki_text(t)
        out += ['### %s' % (title or t), 'Source: <https://en.wikipedia.org/wiki/%s> (CC BY-SA), retrieved %s.%s%s\n' % (urllib.parse.quote((title or t).replace(' ', '_')), TODAY, (' Revision %s.' % REVS[title]) if REVS.get(title) else '', (' Asked as "%s".' % t) if title and title != t else ''), txt or '(not retrieved)', '']
    out += ['## 5. Feeding links and what GloBI records say']
    rows = []; gaps = []; n = 0
    eats = [(r[0], r[1]) for r in e['raw'] if len(r) == 2 or r[2] == 's']
    for s, t in eats:
        x = ev.get(s + '>' + t)
        label = '%s -> %s' % (name(s), name(t))
        if not x: gaps.append(label + ' (no evidence entry)'); continue
        code, eater, food = x[0], x[1] if len(x) > 1 else None, x[2] if len(x) > 2 else None
        if code == 'w': rows.append('| %s | w | Wikipedia article %s | not a GloBI link |' % (label, eater)); continue
        if code == 'a' or not eater: gaps.append(label + ' (no GloBI record found; from general ecology)'); continue
        if n >= MAX_LINKS: gaps.append(label + ' (not queried this run)'); continue
        n += 1; res = globi(eater, food)
        if res is None: rows.append('| %s | %s | %s -> %s | not queried |' % (label, code, eater, food)); continue
        seen = []
        for r in res:
            line = '%s %s %s' % (r.get('source_taxon_name') or eater, r.get('interaction_type') or 'eats', r.get('target_taxon_name') or food)
            if line not in seen: seen.append(line)
        rows.append('| %s | %s | %s -> %s | %d%s record(s): %s |' % (label, code, eater, food, len(res), '+' if len(res) >= 5 else '', '; '.join(seen[:3]).replace('|', '/')))
    out += ['Source: GloBI <https://www.globalbioticinteractions.org>, retrieved %s. Codes: g = recorded for these species, gg = genus, gf = family, ga = added from a record.\n' % TODAY, '| Link | Code | Query | Records found |', '|---|---|---|---|'] + rows + ['']
    out += ['### Links with no GloBI record (be careful with these)', '\n'.join('- ' + g for g in gaps) or '(none)', '']
    txt = '\n'.join(out)
    if len(txt) > CAP: txt = txt[:CAP] + '\n[...file capped]'
    return txt

def main(pid):
    txt = build(load(pid), pid)
    os.makedirs(os.path.join(ROOT, 'research'), exist_ok=True)
    p = os.path.join(ROOT, 'research', pid + '.md'); open(p, 'w').write(txt + '\n'); print('wrote', p, len(txt), 'bytes')

if __name__ == '__main__': main(sys.argv[1])
