"""placesummary.py: the one-sentence Wikipedia summary a state park or refuge without a story shows on its place page (#1969, #1662).

It is stored on the place as `summary` {text, from {title, rev, at}}: the sentence, the Wikipedia page it was read from, the revision, and the day. The build shows `summary.text`; jobs/summaries.py writes it through data-updateplaces."""
import re, urllib.parse
MAXW = 40

def title_of(place):
    """The Wikipedia article a park's first Wikipedia source names, or None (the rule the build used for the old combined file)."""
    for s in place.get('sources') or []:
        if str(s.get('title', '')).startswith('Wikipedia:'):
            m = re.search(r'wikipedia\.org/wiki/([^#?]+)', s.get('url') or '')
            if m: return urllib.parse.unquote(m.group(1)).replace('_', ' ')
            return None
    return None

def wants(place):
    """True for a park without a story: the places that show a summary."""
    return bool(place.get('park')) and not place.get('story')

def problems(p):
    """Why the `summary` of place `p` is not well formed (empty = fine or absent)."""
    s = p.get('summary')
    if s is None: return []
    if not isinstance(s, dict) or not isinstance(s.get('text'), str) or not s['text'].strip(): return ['summary must be {text, from} with a sentence (#1969)']
    errs = []
    if len(s['text'].split()) > MAXW: errs.append('summary is over %d words (#1969)' % MAXW)
    f = s.get('from')
    if not isinstance(f, dict) or not f.get('title') or not isinstance(f.get('rev'), int) or not re.match(r'^\d{4}-\d\d-\d\d$', str(f.get('at'))): errs.append('summary needs from {title, rev, at}: the page, the revision and the day it was read (#1969)')
    return errs
