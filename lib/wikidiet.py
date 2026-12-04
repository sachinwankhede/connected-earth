"""wikidiet.py: the one definition of a Wikipedia-backed eating link (code `w`; #1342, #1326).
A link "consumer eats prey" is backed when the consumer's English Wikipedia article has a sentence that names the prey node exactly (its Latin name or its common name, whole words, a plural s allowed)
together with an eating word, and the sentence is not about being eaten and not negated. A group word that is not the node's own name never matches. Used by jobs/wikievidence.py (the trial), jobs/evidenceupgrade.py
(the repair of old links) and jobs/autogen.py (new places), so they cannot drift apart. Wikipedia text is CC BY-SA 4.0: a sentence is shown for review, never stored; a link stores the article title and the matched name.
Requests go through lib/wm.py (host en.wikipedia.org, listed in lib/allowed_sources.json)."""
import re, urllib.parse

EAT = re.compile(r'\b(eats?|eating|eaten|ate|feeds?|feeding|fed|preys?|prey(?:ing|ed)|diet|consumes?|consuming|forages?|foraging|grazes?|grazing|browses?|browsing|hunts?|hunting)\b', re.I)
REVERSE = re.compile(r'\b(eaten by|preyed (?:up)?on by|hunted by|prey (?:of|for|to)|predators? (?:of|include|are)|food for|consumed by|fed (?:on|upon) by)\b', re.I)
NEGATE = re.compile(r"\b(not|never|rarely|does not|doesn't|no evidence)\b", re.I)


def names_of(row):
    """The names a sentence can use for a node: the Latin name and the common name (at least 4 letters), lower case."""
    out = set()
    for k in ('latin', 'name'):
        v = (row or {}).get(k)
        if v and len(v) >= 4: out.add(v.strip().lower())
    return out


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+|\n+', text or '') if s.strip()]


def match(text, prey_names):
    """The first sentence that names the prey exactly (whole words, a plural s allowed) and has an eating word, but is not about being eaten, nor negated. None when there is none."""
    pats = [re.compile(r'\b' + re.escape(n) + r's?\b', re.I) for n in prey_names]
    for s in sentences(text):
        if not any(p.search(s) for p in pats): continue
        if EAT.search(s) and not REVERSE.search(s) and not NEGATE.search(s): return s[:400]
    return None


def article(title, cache, get):
    if title in cache: return cache[title]
    d = get('https://en.wikipedia.org/w/api.php?action=query&prop=extracts&explaintext=1&redirects=1&format=json&titles=' + urllib.parse.quote(title))
    pages = list(((d or {}).get('query') or {}).get('pages', {}).values())
    txt = pages[0].get('extract') if pages and 'missing' not in pages[0] else None
    if txt: txt = re.split(r'\n== (?:See also|References|External links|Further reading|Notes|Bibliography) ==', txt)[0]
    cache[title] = (pages[0].get('title') if txt else None, txt)
    return cache[title]
