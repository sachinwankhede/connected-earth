#!/usr/bin/env python3
"""gemini_stories.py: the story rules shared by the story steps (#196, #747, #1316): the prompt (SYSTEM, SCHEMA, PROMPT_VERSION), the checks on a draft (check), the places still to draft (todo), the review pages (review) and the limits.
It is not a runner: `jobs/ai_task.py stories` (called by the `data-gemini-stories` workflow) asks the model and writes the drafts. A draft is written to <out dir>/<id>.json (accepted) or <out dir>/rejected/<id>.json (a check failed, with the reason) and to no place file.
Checks: story at most 60 words, why at most 40, every number in the draft appears in the research text, no capitalised word the research text lacks (names are not invented), and the place's Kind label is not stated as a fact (#1311)."""
import sys, os, re, json, time, glob, datetime
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'lib')); sys.path.insert(0, HERE)
import fetch, urllib.request, urllib.error
import gemini_api as api, contracts
from gemini_api import QuotaStop, Overloaded, BUSY_WAITS, MAX_BUSY_IN_A_ROW, retry_delay   # the calling code is shared (lib/gemini_api.py, #772)
MODELS = ('gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.8-flash')   # free-tier daily limits seen 13 Nov: 500, 500 and 20 requests; each model has its own quota
MODEL = os.environ.get('GEMINI_MODEL') or MODELS[0]   # one model, or several separated by commas: tried in that order, the next one takes over when a model is out of quota or stays busy
URL = api.URL
MAX_ROWS = 150; PAGE = 15; MAX_OUT = 600; GAP = api.GAP; MAX_WAIT = api.MAX_WAIT; RESEARCH_CHARS = 30000
PROMPT_VERSION = 'stories-4'
STORY_WORDS = contracts.STORY_WORDS; WHY_WORDS = contracts.WHY_WORDS
STORY_CHARS = contracts.STORY_CHARS; WHY_CHARS = contracts.WHY_CHARS   # the place check in build/validate.py refuses anything outside these, so a draft outside them can never go in a batch (#779, 14 Nov)
SYSTEM = ('You write two short texts about a protected natural place for a children-friendly nature atlas. Use ONLY facts stated in the SOURCE TEXT: no outside knowledge, no guesses. '
          'Every number, name, date and place name you write must appear in the source text. If the source does not support a fact, leave it out. Do not describe the place with a category word such as forest, preserve, wetland, lake or reserve unless the SOURCE TEXT itself calls this place that; say what the text says it is (for example a state park). Plain sentences, no marketing words, no lists, no bold. Never write latitude or longitude coordinates; say the region or country instead, and open with what makes the place special.\n'
          '"story": 2 to 3 sentences, at most %d words: where the place is, how big or how old, and what lives or is special there.\n'
          '"matters": 1 to 2 sentences, at most %d words: why the place matters for nature (a species it shelters, a larger ecosystem it belongs to, a connection to other places).\n'
          'Examples of the style (do not copy their facts):\n'
          'story: Gunung Leuser National Park covers 7,927 km² of northern Sumatra, straddling Aceh and North Sumatra. About 40%% of it is steep and over 1,500 m high. With two other parks, it forms the Tropical Rainforest Heritage of Sumatra.\n'
          'matters: It is one of the two remaining habitats of the Sumatran orangutan, which is critically endangered and lives only in northern Sumatra. An orangutan sanctuary operates at Bukit Lawang.\n'
          'Reply as JSON: {"story": "...", "matters": "..."}.') % (STORY_WORDS - 10, WHY_WORDS - 6)   # the prompt asks for fewer words than the checks allow, so a draft that runs long still passes
SCHEMA = {'type': 'OBJECT', 'properties': {'story': {'type': 'STRING'}, 'matters': {'type': 'STRING'}}, 'required': ['story', 'matters']}

def words(s): return len(re.findall(r"\S+", s or ''))
def numbers(s): return set(re.findall(r'\d[\d,.]*\d|\d', s or ''))
def capwords(s):
    """Capitalised words that do not start a sentence."""
    out = set()
    for sent in re.split(r'(?<=[.!?])\s+', s or ''):
        toks = re.findall(r"[A-Za-z][A-Za-z'’\-]*", sent)
        out |= {t for t in toks[1:] if t[0].isupper()}
    return out

def strip_kind(source):
    """The research text without its `Kind: X.` label: the label is for the app, not a fact about the place, and the writer copied it into sentences (#1311)."""
    return re.sub(r' Kind: [^.\n]*\.', '', source)

def names_the_place(story, name):
    """True when the story starts with the place itself (a fuzzy match on its first words, accents and punctuation ignored): a draft about a part of the place ("Pin Oak Slough Natural Area is a four-acre section of Knob Noster State Park") is not the place's story (#2108). 5 of 424 stories on main would fail this (Himalaya, Okavango Delta, Shark Bay, a long official name, a nickname); they are not rechecked."""
    import unicodedata, difflib
    norm = lambda x: re.sub(r'[^a-z0-9 ]', '', ''.join(c for c in unicodedata.normalize('NFKD', x.lower()) if not unicodedata.combining(c))).strip()
    first = re.sub(r'^the\s+', '', norm(story[:len(name) + 25]))
    core = re.sub(r'\b(state|national|park|recreation|area|forest|historic|site|wildlife|refuge|monument|preserve|reserve)\b', '', norm(name)).split()
    return any(n and difflib.SequenceMatcher(None, n, first[:len(n)]).ratio() >= 0.75 for n in (norm(name), ' '.join(core)))

def _real_word(i, low):
    """True when the research text uses `i` as ordinary text. An old research file lists species by node id ("redoak (quercus rubra)", "canadianbunchb -> americanbeaver"); that is an id, not a name, so it does not count (Mount Kineo, twice, 22 Dec)."""
    return any(not (re.match(r' \([a-z]+ [a-z]+\)| \(no evidence| ->', low[m.end():m.end() + 20]) or low[max(0, m.start() - 3):m.start()] == '-> ') for m in re.finditer(r'(?<![a-z0-9])' + re.escape(i) + r'(?![a-z0-9])', low))

def check(draft, source, kind='', ids=()):
    """None when the draft is usable, else the reason. `kind` is the place's Kind label: a draft that uses it when the Wikipedia text does not is refused. `ids` are the place's node ids: a draft that uses one as a name ("americanbeaver") is refused, unless the research text has that word."""
    source = strip_kind(source)
    st, wy = draft.get('story', '').strip(), draft.get('matters', '').strip()
    if not st or not wy: return 'story or matters is empty'
    if words(st) > STORY_WORDS: return 'story has %d words (limit %d)' % (words(st), STORY_WORDS)
    if words(wy) > WHY_WORDS: return 'matters has %d words (limit %d)' % (words(wy), WHY_WORDS)
    if not STORY_CHARS[0] <= len(st) <= STORY_CHARS[1]: return 'story has %d characters (the place check needs %d to %d)' % ((len(st),) + STORY_CHARS)
    if not WHY_CHARS[0] <= len(wy) <= WHY_CHARS[1]: return 'matters has %d characters (the place check needs %d to %d)' % ((len(wy),) + WHY_CHARS)
    src_nums = numbers(source); bad = sorted(n for n in numbers(st + ' ' + wy) if n not in src_nums)
    if bad: return 'numbers not in the research text: ' + ', '.join(bad)
    low = source.lower(); miss = sorted(w for w in capwords(st + ' ' + wy) if w.lower() not in low)
    if miss: return 'names not in the research text: ' + ', '.join(miss[:8])
    words_in = set(re.findall(r'[a-z0-9]+', (st + ' ' + wy).lower())); leaked = sorted(i for i in ids if len(i) >= 8 and i in words_in and not _real_word(i, low))
    if leaked: return 'uses a node id as a name (not in the research text): ' + ', '.join(leaked[:5])
    if kind and kind.lower() in (st + ' ' + wy).lower() and kind.lower() not in low: return 'states the Kind label (%s), which the Wikipedia text does not say' % kind
    return None

def article_read(text):
    """(title, revision or None) of the first Wikipedia article whose text is in the research file, else None. A page that was asked for and not there ("(not retrieved)") was never read: no story is written from such a file and no record names that page (owner 23 Dec)."""
    import research
    m = re.search(r'^## 4\. Wikipedia text\n(.*?)(?=^## |\Z)', text or '', re.M | re.S)
    for block in re.split(r'^### ', m.group(1) if m else '', flags=re.M)[1:]:
        lines = block.split('\n'); body = [x for x in lines[1:] if x.strip() and not x.startswith('Source:') and x.strip() != '(not retrieved)']
        if not body or research.is_list_page('\n'.join(body)): continue   # an old file may hold a list page: not read
        rev = re.search(r'Revision (\d+)\.', block)
        asked = re.search(r'Asked as "(.+)"\.', block)   # a renamed page: the place's source still carries the old title (Davidsonville, 24 Dec)
        return (asked.group(1) if asked else lines[0].strip()), int(rev.group(1)) if rev else None
    return None


def names_read(text):
    """Every page title the research file was read under: headings and the titles asked for."""
    return set(x.strip() for x in re.findall(r'^### (.+)$', text or '', re.M)) | set(re.findall(r'Asked as "(.+)"\.', text or ''))


def old_draft(draft_file, place):
    """True when the draft cannot have been written from the place's Wikipedia article, so it is drafted again. A draft that records the article it was written from (`article`) is old when the place now names another page.
    One that records none is old when the article was read on or after the day it was written (23 Dec: drafts written that morning from species lists shipped again after the page was found)."""
    try:
        with open(draft_file, encoding='utf-8') as h: d = json.load(h)
    except (OSError, ValueError): return False
    src = [s for s in place.get('sources') or [] if 'wikipedia.org/wiki/' in str(s.get('url')) and s.get('rev')]
    # a source title may drop the page's "(State)", so the page in the address counts when the title is the start of its name (#2370)
    def same(s):
        page = urllib.parse.unquote(str(s.get('url')).split('/wiki/')[-1].split('#')[0]).replace('_', ' '); title = str(s.get('title'))
        return title.endswith(': ' + d['article']) or (page == d['article'] and page.startswith(title.split(': ', 1)[-1]))
    if d.get('article'): return bool(src) and not any(same(s) for s in src)
    at = str(d.get('at') or '')[:10]
    return bool(at) and any(str(s.get('at') or '')[:10] >= at for s in src)

def refused(draft, text, place):
    """Why a saved draft cannot ship under the current rules (the research `text` it is checked against, the `place` it is for), or ''. The one list both the batch and the drafting queue use (#2370)."""
    st, why = draft.get('story') or '', draft.get('matters') or ''
    if not (STORY_CHARS[0] <= len(st) <= STORY_CHARS[1] and WHY_CHARS[0] <= len(why) <= WHY_CHARS[1]): return 'too short or too long'
    bad = check(draft, text, place.get('kind', ''), [n.get('id', '') for n in place.get('nodes') or []])
    if not bad and place.get('name') and not names_the_place(st, place['name']): bad = 'the story does not start with the place itself (%s)' % place['name']   # #2108
    return bad or ''

def todo(research_dir, out_dir, again, data_dir=None):
    """Place ids to draft, in id order."""
    data_dir = data_dir or os.path.join(ROOT, 'data', 'places'); ids = []
    for f in sorted(glob.glob(os.path.join(data_dir, '*.json'))):
        if f.endswith(('order.json', 'links.json')): continue
        e = json.load(open(f)); pid = e['id']
        if e.get('story') or e.get('matters'): continue
        rf = os.path.join(research_dir, 'research', pid + '.md')
        if not os.path.exists(rf): continue
        text = open(rf, encoding='utf-8').read()
        if not article_read(text): continue   # no article, no story (owner 23 Dec)
        f_draft = os.path.join(out_dir, pid + '.json')
        done = os.path.exists(f_draft) and not old_draft(f_draft, e)
        if done and not os.path.exists(os.path.join(out_dir, 'redrafted', pid + '.json')):   # a draft the batch would leave out is written once more (#2370)
            with open(f_draft, encoding='utf-8') as h: d = json.load(h)
            done = 'story' not in d or not refused(d, text, e)   # the batch reads only drafts with a story
        rej = os.path.exists(os.path.join(out_dir, 'rejected', pid + '.json'))
        flagged = os.path.exists(os.path.join(out_dir, 'judge', 'rejected', pid + '.json')) and not os.path.exists(os.path.join(out_dir, 'judge', 'retried', pid + '.json'))
        if not flagged and (done or (rej and not again)): continue   # a draft the judge flagged is drafted once more (ai_task.Stories.replace)
        ids.append((pid, e.get('name', pid), e.get('country') or e.get('place') or '', e.get('kind', '')))
    again_first = {i for i, *_ in ids if os.path.exists(os.path.join(out_dir, i + '.json'))}   # a place whose draft is written again comes first: its story was taken off
    return sorted(ids, key=lambda x: x[0] not in again_first)

def review(out_dir):
    """REVIEW.md (the index) and REVIEW-01.md, REVIEW-02.md ... with PAGE drafts each, so the owner reads one sitting at a time; REVIEW-rejected.md lists the drafts the checks refused with the reason."""
    for f in glob.glob(os.path.join(out_dir, 'REVIEW*.md')): os.remove(f)
    acc = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(out_dir, '*.json')))]
    rej = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(out_dir, 'rejected', '*.json')))]
    pages = [acc[i:i + PAGE] for i in range(0, len(acc), PAGE)]; names = ['REVIEW-%02d.md' % (k + 1) for k in range(len(pages))]
    def put(name, lines): open(os.path.join(out_dir, name), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    put('REVIEW.md', ['# Story drafts (Gemini, to read and approve)', '', '%d accepted by the checks, %d rejected. Nothing here is in a place file yet. Read one page at a time:' % (len(acc), len(rej)), ''] +
        ['- [%s](%s): %s to %s' % (n, n, pg[0]['name'], pg[-1]['name']) for n, pg in zip(names, pages)] + (['- [REVIEW-rejected.md](REVIEW-rejected.md): %d drafts the checks refused' % len(rej)] if rej else []))
    for n, pg in zip(names, pages):
        out = ['# %s' % n, '']
        for r in pg: out += ['## %s (`%s`)' % (r['name'], r['id']), '', '**Story** (%d words): %s' % (words(r['story']), r['story']), '', '**Why it matters** (%d words): %s' % (words(r['matters']), r['matters']), '']
        put(n, out)
    if rej:
        out = ['# Rejected by the checks', '']
        for r in rej: out += ['## %s (`%s`) - %s' % (r['name'], r['id'], r['rejected']), '', 'Story: %s' % r['story'], '', 'Why: %s' % r['matters'], '']
        put('REVIEW-rejected.md', out)
