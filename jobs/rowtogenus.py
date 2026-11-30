#!/usr/bin/env python3
"""rowtogenus.py (#1142, owner 26 Nov: "a row is whatever its Wikipedia page is"): a species row whose Wikipedia page is really a genus (the species title redirects to the genus article) becomes the genus row:
latin = the genus (Wikidata P225 of the page, from data/audit/identity.json), wiki = the genus page, sid = slug(genus), name by docs/NODE-NAMES.md (kept when the web name check says `same`, else its proposed name),
the photo, the nodes of every place and the diets follow. No network. Read-only unless --apply.
  python3 jobs/rowtogenus.py [--dry]      # default: print what would change and what is skipped
  python3 jobs/rowtogenus.py --apply      # write it; exits 1 and writes nothing on any collision
  python3 jobs/rowtogenus.py --rename [--apply]   # then: genus rows whose page has no common name (rowtitles.json status `latin`) take the Latin genus name
Converted: a taxon row of two or more words whose page the identity check says is a genus (jobs/identitycheck.py "species row on a genus page"), whose page is a genus. Name (owner, 26 Nov): a page titled with a common name keeps it ("Giant kelp", the page stays); a page the web check (data/audit/rowtitles.json) settles (`same`, `change`) keeps
that name; a genus with no English name (`unresolved`, `wrongpage`) gets the Latin genus name. Skipped and listed: a page of any rank above genus. Genus rows on a species page ("genus row on a species page") are never touched.
Each converted row: its row file is replaced by the genus row; place nodes `sp`, diet file and diet entries, search_vocabulary `also_called` (the old latin name is added), the picture (lib/species_photos.py rekey) and the two
audit files follow the new id. Its species-level taxonomy and conservation entries are dropped (they describe the species, not the genus). Journeys name (place, node id), which do not change.
Writes data/audit/rowtogenus.json = {asOf, converted:{old sid:[new sid, name]}, skipped:{sid:why}}."""
import datetime, json, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ('build', 'lib', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import species, identitycheck, strictrows

def plan(root=ROOT):
    """(convert, skipped, problems): convert = {old sid: {sid, latin, name, wiki}}; skipped = {sid: why}; problems = collisions (empty means the apply is safe)."""
    ident = json.load(open(os.path.join(root, 'data', 'audit', 'identity.json'), encoding='utf-8'))
    web = json.load(open(os.path.join(root, 'data', 'audit', 'rowtitles.json'), encoding='utf-8'))['rows']
    tab = {r['sid']: r for r in species.table(root).values() if r.get('sid')}
    mm = identitycheck.mismatches(tab, ident); convert, skipped, problems = {}, {}, []
    for sid, (reason, latin, genus, rank) in sorted(mm.items()):
        if not reason.startswith('species row'): continue
        r = tab[sid]
        if r.get('sk') != 'taxon': continue
        if rank != 'genus': skipped[sid] = 'its page is a %s, not a genus' % rank; continue
        page = (r.get('wiki') or '').replace('_', ' ')
        st = (web.get(sid) or ['?'])[0]
        common = page.lower() not in ((latin or '').lower(), (genus or '').lower())
        if common:   # owner, 26 Nov: the genus row keeps the page's common name ("Giant kelp"), the page stays
            name = re.sub(r'\s*\([^)]*\)\s*$', '', page).strip() or genus
            convert[sid] = {'sid': species.slug(genus), 'latin': genus, 'name': name, 'wiki': page}; continue
        if st in ('same', 'change'): name = r.get('name') if st == 'same' else (web[sid][1] or r.get('name'))
        else: name = genus   # owner, 26 Nov: no English name (or a wrong page that is the genus): the Latin genus name
        convert[sid] = {'sid': species.slug(genus), 'latin': genus, 'name': name, 'wiki': genus}
    seen = {}
    others = {species_norm(t.get('name')): s for s, t in tab.items() if t.get('sk') == 'taxon' and s not in convert}
    for old, c in sorted(convert.items()):
        n = c['sid']
        if n in tab: problems.append('%s -> %s: a row %s already exists' % (old, n, n))
        if n in seen: problems.append('%s and %s both become %s' % (seen[n], old, n))
        seen[n] = old
        if species_norm(c['name']) in others: problems.append('%s -> %s: the name %r is already row %s' % (old, n, c['name'], others[species_norm(c['name'])]))
    return convert, skipped, problems

def groups(root=ROOT):
    """(convert, problems) for R4a (owner, 26 Nov): a group row named "<Genus> spp." whose page is that genus becomes the genus row: sk `taxon`, latin = the genus, sid = slug(genus), the page's common name kept, else the Latin genus name (R5). Nodes, diets and pictures follow as for a species row (apply)."""
    ident = json.load(open(os.path.join(root, 'data', 'audit', 'identity.json'), encoding='utf-8'))
    ranks = ident.get('ranks') or {}; tab = {r['sid']: r for r in species.table(root).values() if r.get('sid')}
    convert, problems = {}, []
    for sid, r in sorted(tab.items()):
        m = re.match(r'^([A-Z][a-z]+) spp\.?$', (r.get('latin') or '').strip())
        v = (ident.get('rows') or {}).get(sid)
        if r.get('sk') != 'group' or not m or not v or ranks.get(v[1], v[1]) != 'genus' or (v[2] or '') != m.group(1): continue
        page = (r.get('wiki') or '').replace('_', ' '); g = m.group(1)
        name = g if page.lower() == g.lower() else re.sub(r'\s*\([^)]*\)\s*$', '', page).strip() or g
        convert[sid] = {'sid': species.slug(g), 'latin': g, 'name': name, 'wiki': page or g, 'group': True}
        if species.slug(g) in tab: problems.append('%s -> %s: a row %s already exists' % (sid, species.slug(g), species.slug(g)))
    others = {species_norm(t.get('name')): s for s, t in tab.items() if s not in convert}
    for old, c in convert.items():
        if species_norm(c['name']) in others: problems.append('%s: the name %r is already row %s' % (old, c['name'], others[species_norm(c['name'])]))
    return convert, problems

def repoint(root=ROOT, write=False):
    """{sid: page} for the genus rows whose page is a species page (owner, 26 Nov): the page becomes the genus's own title. A row already on its genus title (the page itself redirects to a species) is left."""
    ident = json.load(open(os.path.join(root, 'data', 'audit', 'identity.json'), encoding='utf-8'))
    tab = {r['sid']: r for r in species.table(root).values() if r.get('sid')}
    out = {}
    for sid, (reason, latin, page, rank) in sorted(identitycheck.mismatches(tab, ident).items()):
        r = tab[sid]
        if not reason.startswith('genus row') or r.get('sk') != 'taxon' or (r.get('wiki') or '').lower() == (latin or '').lower(): continue
        out[sid] = latin
    if write:
        import rows
        w = rows.Rows(root)
        for sid, page in out.items():
            res = w.update(sid, {'wiki': page})
            if res['status'] == 'refused': out[sid] = 'REFUSED: ' + '; '.join(res['errors'])   # the writer refuses a page another row has (R1)
    return out

def latin_names(root=ROOT, write=False):
    """{sid: [old name, new name]} for the genus rows made by this job whose web name check (rowtitles.json, status `latin`) found no common name for the genus (owner, 26 Nov: "Wikipedia genus title where it has one, else the Latin
    genus name"). Only the row's `name` (and the same words at the start of its `desc`) change. A name another row already has is left and listed in `skipped`."""
    web = json.load(open(os.path.join(root, 'data', 'audit', 'rowtitles.json'), encoding='utf-8'))
    conv = {v[0] for v in json.load(open(os.path.join(root, 'data', 'audit', 'rowtogenus.json'), encoding='utf-8')).get('converted', {}).values()}
    tab = {r['sid']: r for r in species.table(root).values() if r.get('sid')}
    taken = {species_norm(r.get('name')) for r in tab.values()}; out, skipped = {}, {}
    for sid in sorted(conv):
        v = web['rows'].get(sid); r = tab.get(sid)
        if not v or v[0] != 'latin' or not r: continue
        new = v[1]
        if species_norm(r.get('wiki')) != species_norm(r.get('latin')): skipped[sid] = 'its page %s is a common-name title: the row keeps the common name (owner, 26 Nov)' % r.get('wiki'); continue
        if species_norm(new) in taken: skipped[sid] = 'the name %r is already a row' % new; continue
        taken.add(species_norm(new)); out[sid] = [r.get('name'), new]
        if write:
            import rows
            old = r.get('name') or ''; ch = {'name': new}
            if old and (r.get('desc') or '').startswith(old): ch['desc'] = new + r['desc'][len(old):]
            res = rows.Rows(root).update(sid, ch)
            if res['status'] == 'refused': skipped[sid] = '; '.join(res['errors']); del out[sid]; continue
    if write:
        def audit(o):
            for sid in out: o['rows'][sid] = ['same', out[sid][1], '']
            return True
        strictrows.edit(os.path.join(root, 'data', 'audit', 'rowtitles.json'), audit)
    return out, skipped

def species_norm(s): return ' '.join((s or '').lower().split())

def apply(root, convert):
    ids = {o: c['sid'] for o, c in convert.items()}
    for old, c in convert.items():   # the row files
        p = species.row_path(old, os.path.join(root, 'data', 'species', 'rows'))
        r = json.load(open(p, encoding='utf-8')); was = r.get('latin') or ''
        r['latin'], r['sid'], r['wiki'], r['name'] = c['latin'], c['sid'], c['wiki'], c['name']
        if c.get('group'): r['sk'] = 'taxon'   # R4a: a group on one genus is the genus row
        if was and r.get('desc'): r['desc'] = r['desc'].replace('(%s)' % was, '(%s)' % c['latin'])
        os.remove(p); species.write_row(r, os.path.join(root, 'data', 'species', 'rows'))
        c['was'] = was
    for f in strictrows.place_files(root):   # the nodes
        def fix(e):
            ch = False
            for n in e.get('nodes') or []:
                if n.get('sp') in ids: n['sp'] = ids[n['sp']]; ch = True
            return ch
        try: strictrows.edit(f, fix)
        except ValueError: pass
    dd = os.path.join(root, 'data', 'diets')
    for sub in sorted(os.listdir(dd)) if os.path.isdir(dd) else []:   # the diets: entries first, then the files
        for fn in sorted(os.listdir(os.path.join(dd, sub))):
            def fixd(o):
                ch = False
                for k in ('prey', 'pred'):
                    if isinstance(o.get(k), dict):
                        for s in [s for s in o[k] if s in ids]: o[k][ids[s]] = o[k].pop(s); ch = True
                if o.get('sid') in ids: o['sid'] = ids[o['sid']]; ch = True
                return ch
            strictrows.edit(os.path.join(dd, sub, fn), fixd)
    for old, new in ids.items():
        p = os.path.join(dd, old[:2], old + '.json')
        if os.path.exists(p):
            q = os.path.join(dd, new[:2], new + '.json'); os.makedirs(os.path.dirname(q), exist_ok=True); os.replace(p, q)
    sp = os.path.join(root, 'data', 'species')
    def drop_ids(o):
        if isinstance(o, dict): return bool([o.pop(s) for s in [s for s in o if s in ids]])
        if isinstance(o, list) and any(s in ids for s in o): o[:] = [s for s in o if s not in ids]; return True
        return False
    for name in ('taxonomy.json', 'conservation.json', 'taxonomy_manual.json', 'taxonomy_review.json', 'conservation_asked.json'):
        p = os.path.join(sp, name)
        if os.path.exists(p): strictrows.edit(p, drop_ids)
    p = os.path.join(sp, 'search_vocabulary.json')
    if os.path.exists(p):
        def vocab(o):
            ac = o.setdefault('also_called', {}); ch = False
            for old, c in sorted(convert.items()):
                names = list(ac.pop(old, []))
                if c['was'] and c['was'].lower() != c['latin'].lower() and c['was'] not in names: names.append(c['was'])
                have = ac.get(c['sid'], []); add = [x for x in names if x not in have]
                if add: ac[c['sid']] = have + add; ch = True
            return ch
        strictrows.edit(p, vocab)
    for name in ('identity.json', 'rowtitles.json'):
        p = os.path.join(root, 'data', 'audit', name)
        def audit(o):
            for old, c in convert.items():
                v = o['rows'].pop(old, None)
                if v is not None: o['rows'][c['sid']] = ['same', c['name'], ''] if name == 'rowtitles.json' else v
            return True
        if os.path.exists(p): strictrows.edit(p, audit)
    from species_photos import SpeciesPhotos
    w = SpeciesPhotos(root)
    for old, new in ids.items(): w.rekey(old, new)
    w.commit()

def record(root, convert, skipped):
    p = os.path.join(root, 'data', 'audit', 'rowtogenus.json'); os.makedirs(os.path.dirname(p), exist_ok=True)
    done = {}
    if os.path.exists(p):
        try: done = json.load(open(p, encoding='utf-8')).get('converted') or {}
        except ValueError: pass
    done.update({o: [c['sid'], c['name']] for o, c in convert.items()})   # earlier runs stay listed
    with open(p, 'w', encoding='utf-8') as h:
        json.dump({'asOf': datetime.date.today().isoformat(), 'converted': dict(sorted(done.items())), 'skipped': dict(sorted(skipped.items()))}, h, ensure_ascii=False, separators=(',', ':'), sort_keys=True)

def main(argv):
    if '--groups' in argv:
        convert, problems = groups(ROOT)
        for o, c in sorted(convert.items()): print('convert', o, '->', c['sid'], '|', c['name'], '|', c['wiki'])
        for q in problems: print('COLLISION', q)
        if problems: sys.exit(1)
        if '--apply' in argv and convert:
            apply(ROOT, convert); record(ROOT, convert, {})
            subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'species.py'), 'pack'], cwd=ROOT, check=True)
        return
    if '--rename' in argv:
        out, skipped = latin_names(ROOT, '--apply' in argv)
        print('%d genus rows %s' % (len(out), 'renamed' if '--apply' in argv else 'to rename'))
        for sid, (a, b) in sorted(out.items()): print('rename', sid, '|', a, '->', b)
        for sid, w in sorted(skipped.items()): print('skip', sid, '|', w)
        if '--apply' in argv and out: subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'species.py'), 'pack'], cwd=ROOT, check=True)
        return
    convert, skipped, problems = plan(ROOT)
    print('%d rows %s, %d skipped' % (len(convert), 'to convert' if '--apply' not in argv else 'converted', len(skipped)))
    for o, c in sorted(convert.items()): print('convert', o, '->', c['sid'], '|', c['name'])
    for s, w in sorted(skipped.items()): print('skip', s, '|', w)
    for sid, page in sorted(repoint(ROOT).items()): print('repoint', sid, '->', page)
    for q in problems: print('COLLISION', q)
    if problems: sys.exit(1)
    if '--apply' in argv:
        apply(ROOT, convert); record(ROOT, convert, skipped); repoint(ROOT, write=True)
        subprocess.run([sys.executable, os.path.join(ROOT, 'build', 'species.py'), 'pack'], cwd=ROOT, check=True)   # the place food web records follow the new ids

if __name__ == '__main__': main(sys.argv[1:])
