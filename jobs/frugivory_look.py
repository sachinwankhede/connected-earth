#!/usr/bin/env python3
"""frugivory_look.py: a read-only look at two bird and fruit datasets on Zenodo, to see whether they would add eating links to the parks that are short of them. Writes nothing to the repository.
Prints for each dataset: licence, files, columns, the bird/plant pairs whose two species are both ours, and for each park the pairs among its own species that it does not link yet.
Usage: frugivory_look.py   (run from the repository root)"""
import csv, io, json, os, re, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
RECORDS = ['12543685', '14632336']
PARKS = 'xafghan whcanaima xuruguay xaparadosdaserran whogasawara xdomrep xtogo whtiticaca wharguin whpanda xjamaica xvanuatu whbale whnoronha xvalleyofflowersn whsocotra'.split()


def norm(v): return re.sub(r'\s+', ' ', str(v or '').replace('_', ' ').replace('.', ' ')).strip().lower()


def pairs_in(rows, ours):
    """(a, b) pairs of our species found in one row of a table: a two-species row, whatever the columns are called."""
    out = set()
    for r in rows:
        found = [n for n in (norm(c) for c in r) if n in ours]
        if len(found) >= 2 and found[0] != found[1]: out.add((found[0], found[1]))
    return out


def tables(name, data):
    """[(label, header, rows)] of a csv, tsv, xlsx or zip file; anything else gives nothing."""
    low = name.lower()
    if low.endswith(('.csv', '.tsv', '.txt')):
        text = data.decode('utf-8', errors='replace')
        first = text.split('\n', 1)[0]
        sep = max(',;\t', key=first.count)
        rows = list(csv.reader(io.StringIO(text), delimiter=sep))
        return [(name, rows[0], rows[1:])] if rows else []
    if low.endswith('.xlsx'):
        z = zipfile.ZipFile(io.BytesIO(data))
        import xml.etree.ElementTree as ET
        local = lambda el, tag: [e for e in el.iter() if e.tag.rsplit('}', 1)[-1] == tag]
        shared = []
        if 'xl/sharedStrings.xml' in z.namelist():
            shared = [''.join(t.text or '' for t in local(si, 't')) for si in local(ET.fromstring(z.read('xl/sharedStrings.xml')), 'si')]
        out = []
        for s in sorted(n for n in z.namelist() if re.match(r'xl/worksheets/sheet\d+\.xml$', n)):
            rows = []
            for row in local(ET.fromstring(z.read(s)), 'row'):
                vals = []
                for c in local(row, 'c'):
                    v = local(c, 'v'); v = v[0].text if v else ''.join(t.text or '' for t in local(c, 't'))
                    vals.append(shared[int(v)] if c.get('t') == 's' and v else v)
                rows.append(vals)
            if rows: out.append(('%s %s' % (name, s.rsplit('/', 1)[1]), rows[0], rows[1:]))
        return out
    if low.endswith('.zip'):
        z = zipfile.ZipFile(io.BytesIO(data))
        return [t for n in z.namelist() if n.lower().endswith(('.csv', '.tsv', '.txt', '.xlsx')) and '__MACOSX' not in n for t in tables(n, z.read(n))]
    return []


def park_new(place, latin_of, pairs):
    """Pairs (both species in this park) whose two nodes are not linked yet, either way round."""
    node = {}
    for n in place.get('nodes') or []:
        la = latin_of.get(n.get('sp'))
        if la: node[la] = n['id']
    linked = {frozenset(l[:2]) for l in place.get('raw') or []}
    return sorted({(a, b) for a, b in pairs if a in node and b in node and frozenset((node[a], node[b])) not in linked})


def main():
    import fetch, species
    tab = species.table(ROOT)
    latin_of = {sid: norm(r.get('latin')) for sid, r in tab.items() if r.get('latin')}
    ours = set(latin_of.values())
    for rec in RECORDS:
        meta = fetch.fetch_json('https://zenodo.org/api/records/' + rec, timeout=120)
        lic = ((meta.get('metadata') or {}).get('license') or {}).get('id', '')
        print('== record %s: licence %r: %s' % (rec, lic, meta['metadata'].get('title')))
        found = set()
        for f in meta.get('files') or []:
            url = f['links'].get('self')
            if f.get('size', 0) > 50_000_000: print('  skipped (too large):', f['key']); continue
            for label, head, rows in tables(f['key'], fetch.fetch_bytes(url, timeout=300)):
                got = pairs_in(rows, ours); found |= got
                print('  %s: %d rows, %d pairs of ours, columns: %s' % (label, len(rows), len(got), ', '.join(map(str, head[:14]))))
                for r in rows[:2]: print('    sample:', r[:10])
        print('  pairs with both species ours:', len(found))
        for pid in PARKS:
            p = json.load(open(os.path.join(ROOT, 'data', 'places', pid + '.json')))
            new = park_new(p, latin_of, found)
            print('  %-20s links now %3d, new pairs %d %s' % (pid, len(p.get('raw') or []), len(new), new[:4]))
    return 0


if __name__ == '__main__': sys.exit(main())
