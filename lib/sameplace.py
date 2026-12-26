"""sameplace.py: is this Wikipedia page about this place? The one rule for it (owner, 26 Dec): a name alone never shows that.
A page taken for the place itself must have its map point within NEAR_KM of the place's outline (or of its pin when there is no outline); why_not has the whole rule."""
import json, math, os, re, urllib.parse

NEAR_KM = 100
API = 'https://en.wikipedia.org/w/api.php?'

def title_of(url):
    """The page title in an English Wikipedia address, or ''."""
    u = str(url or '')
    if 'en.wikipedia.org/wiki/' not in u: return ''
    return urllib.parse.unquote(u.split('/wiki/', 1)[1].split('#')[0]).replace('_', ' ')

def pages(titles, get):
    """{title: {'title', 'at': (lat, lon) or None, 'missing', 'disambiguation'}}, redirects followed; 50 titles a request. A title the web did not answer for is left out."""
    out = {}; titles = sorted(set(titles))
    for i in range(0, len(titles), 50):
        part = titles[i:i + 50]
        q = (get(API + urllib.parse.urlencode(dict(action='query', format='json', formatversion=2, redirects=1, prop='coordinates|pageprops', colimit=500, ppprop='disambiguation', titles='|'.join(part)))) or {}).get('query') or {}
        norm = {x['from']: x['to'] for x in q.get('normalized') or []}; red = {x['from']: x['to'] for x in q.get('redirects') or []}; got = {p['title']: p for p in q.get('pages') or []}
        for t in part:
            n = norm.get(t, t); n = red.get(n, n); p = got.get(n)
            if not p: continue
            c = (p.get('coordinates') or [None])[0]
            out[t] = dict(title=n, at=(c['lat'], c['lon']) if c else None, missing=bool(p.get('missing')), disambiguation='disambiguation' in (p.get('pageprops') or {}))
    return out

def km_from(point, place, outline=None):
    """Kilometres from (lat, lon) to the box around the outline (0 inside it), else to the place's pin; None when the place has neither."""
    lat, lon = point; rings = (outline or {}).get('r') or []
    if rings:
        xs = [v for r in rings for v in r[::2]]; ys = [v for r in rings for v in r[1::2]]; box = (min(ys), max(ys), min(xs), max(xs))
    elif place.get('lat') is not None and place.get('lon') is not None: box = (place['lat'], place['lat'], place['lon'], place['lon'])
    else: return None
    y = min(max(lat, box[0]), box[1]); x = min(max(lon, box[2]), box[3])
    dx = abs(lon - x); dx = min(dx, 360 - dx)
    return 111 * math.hypot(lat - y, dx * math.cos(math.radians((lat + y) / 2)))

GENERIC = set('state park national forest the of and area recreation historic site natural preserve refuge wildlife lake river beach trail reserve'.split())

def names_it(title, name):
    """Does the page title share a telling word with the place's name? Only such a page is being taken for the place itself; an article about an animal or a wider region is not."""
    words = lambda x: {w for w in re.findall(r"[a-z0-9']+", str(x).lower()) if w not in GENERIC}
    return bool(words(title) & words(name))

def why_not(place, page, outline=None, asked=''):
    """'' when the page may be about the place, else the reason in plain words. Refused (owner, 27 Dec): no such page; a list of pages with that name; a page asked for by the place's own name whose map point is more than
    NEAR_KM outside the place. A page with no map point cannot be judged and passes."""
    if page['missing']: return 'no such page'
    if page['disambiguation']: return 'a list of pages with that name'
    if not page['at'] or not names_it(asked or page['title'], place.get('name')): return ''
    km = km_from(page['at'], place, outline)
    return '' if km is None or km <= NEAR_KM else 'the article is %d km away' % km
