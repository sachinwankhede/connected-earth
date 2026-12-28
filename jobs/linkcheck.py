#!/usr/bin/env python3
"""jobs/linkcheck.py: date the official-site source entries of places (pilot ones too: they need the day before they can move to main, #2146) by checking the page still exists (#1958, #1662).
Entries of the allowed group "Official park and heritage sites (link check only)" that are `at: unknown` get `at` = today when the page answers (status 200 to 399). The day means "the page was there and checked on this day", not "this is when the fact was read": no page content is read, copied or stored, and an entry gets no `rev`. A page that answers 404 or 410 is reported, left `unknown` and never guessed; any other answer (a block, a timeout) leaves it for the next run. robots.txt of the host is honoured and requests are paced. Writes `updateplaces` lines; writes no data itself. Usage: linkcheck.py --out lines.json --report report.md [--max 60]"""
import datetime, json, os, sys, time, urllib.parse, urllib.request, urllib.robotparser
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
GROUP = 'Official park and heritage sites (link check only)'
UA = 'ConnectedEarth/1.0 (https://connected-earth-5ps.pages.dev/; data job)'
PAUSE = 3.0   # seconds between two requests, to any host

def hosts(root=ROOT):
    return set(json.load(open(os.path.join(root, 'lib', 'allowed_sources.json')))['sources'].get(GROUP, {}).get('hosts', []))

def pending(root, only):
    """-> [(place id, index, url)] for each `unknown` entry of a place whose host is in `only` and that has no `rev`."""
    import place_inputs
    out = []
    for pid, e in place_inputs.places(root):
        for i, s in enumerate(e.get('sources') or []):
            if s.get('at') == 'unknown' and not s.get('rev') and urllib.parse.urlparse(s.get('url') or '').netloc in only: out.append((pid, i, s['url']))
    return out

def decide(root, status, today, only, cap=60):
    """status(url) -> HTTP status or None (no answer) or 'robots' (the host's robots.txt forbids it). -> (updateplaces lines, report rows)."""
    import place_inputs
    todo = pending(root, only)[:cap]; res = {}
    for pid, i, url in todo: res[(pid, i)] = status(url)
    lines, rep = [], []
    for pid, e in place_inputs.places(root):
        mine = [(i, url) for (p, i, url) in todo if p == pid]
        if not mine: continue
        src = [dict(s) for s in e['sources']]; n = 0
        for i, url in mine:
            r = res[(pid, i)]
            if isinstance(r, int) and 200 <= r < 400: src[i]['at'] = today; n += 1; rep.append((pid, url, 'checked, page answers %d' % r))
            elif r in (404, 410): rep.append((pid, url, 'DEAD: the page answers %d (left unknown)' % r))
            else: rep.append((pid, url, 'no answer (%s): left for the next run' % r))
        if n: lines.append({'id': pid, 'set': {'sources': src}})
    return lines, rep

def make_status():
    robots = {}; last = [0.0]
    def status(url):
        u = urllib.parse.urlparse(url); base = '%s://%s' % (u.scheme, u.netloc)
        if base not in robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                import fetch
                rp.parse(fetch.fetch_text(base + '/robots.txt', headers={'User-Agent': UA}, timeout=30).splitlines())
            except Exception: rp = None   # no robots.txt readable: the usual rule is that everything is allowed
            robots[base] = rp
        if robots[base] is not None and not robots[base].can_fetch(UA, url): return 'robots'
        wait = PAUSE - (time.time() - last[0])
        if wait > 0: time.sleep(wait)
        last[0] = time.time()
        import fetch
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA}, method='HEAD')
            with fetch.urlopen(req, timeout=30) as r: return r.status
        except urllib.error.HTTPError as e:
            if e.code in (403, 405, 501):   # some servers refuse HEAD: ask for the page once
                try:
                    with fetch.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=30) as r: return r.status
                except urllib.error.HTTPError as e2: return e2.code
                except Exception: return None
            return e.code
        except Exception: return None
    return status

if __name__ == '__main__':
    a = sys.argv; out = a[a.index('--out') + 1]; rp = a[a.index('--report') + 1]; cap = int(a[a.index('--max') + 1]) if '--max' in a else 60
    lines, rep = decide(ROOT, make_status(), datetime.date.today().isoformat(), hosts(), cap)
    json.dump(lines, open(out, 'w'))
    open(rp, 'w').write('# Official-site entries: %d places dated\n\n| Place | Page | Result |\n|---|---|---|\n' % len(lines) + '\n'.join('| %s | %s | %s |' % r for r in rep) + '\n')
    print('%d places dated, %d entries looked at, %d dead' % (len(lines), len(rep), sum(1 for r in rep if r[2].startswith('DEAD'))))
