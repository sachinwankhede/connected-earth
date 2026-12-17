#!/usr/bin/env python3
"""Read-only scan for the row-id rewrite (docs/ROW-IDS.md, phase 2; #1706). Finds every place a current row id (sid) appears as a whole string, as a JSON key, a value or one side of an `a>b` key, and groups the hits by file kind and slot,
so the rewrite job is written for slots that exist and a string that only looks like an id (a node id equal to a row id) is seen before anything changes. It writes nothing.
Run: python3 jobs/rowids_scan.py [root]"""
import json, os, re, sys, collections
ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'build', 'jobs')]


def sids():
    out = set()
    for base in ('species', 'nodes'):
        for dp, _, fs in os.walk(os.path.join(ROOT, 'data', base, 'rows')):
            for f in fs:
                if f.endswith('.json'):
                    try: out.add(json.load(open(os.path.join(dp, f), encoding='utf-8'))['sid'])
                    except (ValueError, KeyError): pass
    return out


def kind(rel):
    r = re.sub(r'/[^/]+\.json$', '/*.json', rel); r = re.sub(r'rows/[a-z0-9]{2}/', 'rows/XX/', r)
    return r.replace('/diets/', '/diets/') if 'diets' not in r else re.sub(r'diets/[^/]+/', 'diets/XX/', r)


def walk(o, path, S, hit):
    if isinstance(o, dict):
        for k, v in o.items():
            for part in (k.split('>') if '>' in k else [k]):
                if part in S: hit(path + '{key}', part)
            walk(v, path + '.' + (k if k in ('sp', 'sid', 'id', 'prey', 'area', 'species', 'nodes', 'raw', 'ev', 'tip', 'stops', 'names', 'rows', 'removed', 'kept') else '*'), S, hit)
    elif isinstance(o, list):
        for v in o: walk(v, path + '[]', S, hit)
    elif isinstance(o, str) and o in S: hit(path, o)


def main():
    S = sids(); print('row ids:', len(S)); counts = collections.Counter(); files = collections.defaultdict(set); ex = {}
    for top in ('data', 'photos', 'jobs'):
        for dp, dn, fs in os.walk(os.path.join(ROOT, top)):
            dn[:] = [d for d in dn if d not in ('__pycache__', 'out', 'nps')]
            for f in fs:
                if not f.endswith('.json'): continue
                p = os.path.join(dp, f); rel = os.path.relpath(p, ROOT)
                if rel.startswith(('data/species/rows', 'data/nodes/rows')) and False: continue
                try: o = json.load(open(p, encoding='utf-8'))
                except ValueError: continue
                def hit(slot, s, rel=rel):
                    k = (kind(rel), slot); counts[k] += 1; files[k].add(rel); ex.setdefault(k, s)
                walk(o, '', S, hit)
    for (kd, slot), n in sorted(counts.items()): print('%6d  %5d files  %-40s %-40s e.g. %s' % (n, len(files[(kd, slot)]), kd, slot, ex[(kd, slot)]))
    txt = collections.Counter()
    for top in ('src', 'tests', 'lib', 'build', 'jobs'):
        for dp, dn, fs in os.walk(os.path.join(ROOT, top)):
            dn[:] = [d for d in dn if d not in ('__pycache__', 'out', 'nps', 'reports')]
            for f in fs:
                if f.endswith(('.py', '.js', '.mjs', '.html', '.css')):
                    t = open(os.path.join(dp, f), encoding='utf-8', errors='ignore').read()
                    n = sum(1 for m in re.finditer(r"['\"]([a-z0-9][a-z0-9-]+)['\"]", t) if m.group(1) in S)
                    if n: txt[top + '/' + f] = n
    print('code and tests naming a row id in quotes (files):', len(txt)); [print('  ', n, k) for k, n in txt.most_common(25)]


if __name__ == '__main__': main()
