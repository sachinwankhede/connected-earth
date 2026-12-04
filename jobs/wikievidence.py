#!/usr/bin/env python3
"""wikievidence.py: the stage 2 trial of #1342 (read only). For a sample of evidence entries still `a` after the GloBI re-ask (src `globi-asked`), fetch the consumer's English Wikipedia article and look for a sentence that
names the exact prey node (its Latin name or its common name) together with an eating word. A group word ("insects") and a genus that is not the node itself never match. It writes nothing in the repository; the result is
printed, with the matched sentence for every hit, so that a person can read them all (`--out` writes JSON).
Usage: wikievidence.py [--n 50] [--seed 1] [--max-requests 120] [--out result.json]   (run from the repository root)
Requests go through lib/wm.py (host en.wikipedia.org, listed in lib/allowed_sources.json), one at a time with a gap. Wikipedia text is CC BY-SA 4.0: it is shown in the run summary only, never stored."""
import argparse, json, os, random, re, sys, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, 'lib'), os.path.join(ROOT, 'build'), HERE]
import species, diets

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


def todo(root):
    return sorted((eater, prey) for (prey, eater), e in diets.table(root).items() if (e.get('ev') or ['?'])[0] == 'a' and e.get('src') == 'globi-asked')


def run(root, n=50, seed=1, get=None, max_requests=120):
    if get is None:
        import wm; get = wm.get
    tab = species.table(root); rows = todo(root); random.Random(seed).shuffle(rows); out = []; cache = {}; count = [0]; stopped = ''

    def g(u):
        if count[0] >= max_requests: raise StopIteration
        count[0] += 1; return get(u)
    for eater, prey in rows[:n]:
        le, lp = tab.get(eater) or {}, tab.get(prey) or {}
        if not le.get('latin') or not names_of(lp): out.append({'eater': eater, 'prey': prey, 'result': 'unnamed'}); continue
        try: title, txt = article(le['latin'], cache, g)
        except StopIteration: stopped = 'stopped at the request limit (%d)' % max_requests; break
        except Exception as e: out.append({'eater': le.get('latin'), 'prey': lp.get('latin') or lp.get('name'), 'result': 'error'}); continue
        rec = {'eater': le['latin'], 'prey': lp.get('latin') or lp.get('name'), 'article': title}
        if not txt: rec['result'] = 'no article'
        else:
            s = match(txt, names_of(lp)); rec['result'] = 'match' if s else 'no match'
            if s: rec['sentence'] = s
        out.append(rec)
    return {'seed': seed, 'requests': count[0], 'stopped': stopped, 'todo': len(rows), 'rows': out}


def render(r):
    c = {}
    for x in r['rows']: c[x['result']] = c.get(x['result'], 0) + 1
    asked = len(r['rows']); L = ['Wikipedia check, seed %s, %d links looked at (of %d `a` entries already asked of GloBI), %d requests%s' % (r['seed'], asked, r['todo'], r['requests'], '; ' + r['stopped'] if r['stopped'] else ''), '',
                                 '| result | links |', '|---|---:|'] + ['| %s | %d (%d%%) |' % (k, c.get(k, 0), 100 * c.get(k, 0) / max(1, asked)) for k in ('match', 'no match', 'no article', 'unnamed', 'error')]
    L += ['', 'Matched sentences (read every one; a match counts only if the sentence says this consumer eats this prey):'] + ['- **%s eats %s** (%s): %s' % (x['eater'], x['prey'], x.get('article'), x['sentence']) for x in r['rows'] if x['result'] == 'match']
    L += ['', 'No match (examples):'] + ['- %s eats %s (%s)' % (x['eater'], x['prey'], x['result']) for x in [y for y in r['rows'] if y['result'] != 'match'][:10]]
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--n', type=int, default=50); ap.add_argument('--seed', type=int, default=1); ap.add_argument('--max-requests', type=int, default=120); ap.add_argument('--out')
    a = ap.parse_args(argv); r = run(ROOT, a.n, a.seed, max_requests=a.max_requests); print(render(r))
    if a.out: json.dump(r, open(a.out, 'w'), ensure_ascii=False, indent=1)
    return 0


if __name__ == '__main__': sys.exit(main())
