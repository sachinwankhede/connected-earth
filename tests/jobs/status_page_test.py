#!/usr/bin/env python3
"""The data status page (build/status_page.py): the payload has the audit's totals, every override node and every flagged row; the page fetches audit.json and has every element it fills."""
import json, os, re, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import status_page as SP, data_audit
with tempfile.TemporaryDirectory() as d:
    assert SP.write(d) == ['status/index.html', 'status/audit.html', 'status/audit.json']
    a = json.load(open(os.path.join(d, 'status', 'audit.json'))); html = open(os.path.join(d, 'status', 'index.html')).read(); audit_html = open(os.path.join(d, 'status', 'audit.html'), encoding='utf-8').read()
nodes, rows, dups, S = data_audit.audit(ROOT)
import species as _sp0; _pil = {k for k, r in _sp0.table(ROOT).items() if r.get('stage') == 'pilot'}
assert a['totals'][0]['value'] == sum(1 for r in rows if r['id'] not in _pil) and 0 < a['totals'][1]['value'] <= len(nodes)   # main only (owner, 12 Dec)
assert len(a['overrides']) <= sum(1 for n in nodes if n['outcome']) and len(a['dups']) == len(dups)
assert len(a['rows']) == sum(1 for r in rows if r['id'] not in _pil and any(r[f] for f in data_audit.FLAGS))
assert {f['flag'] for f in a['flags']} == set(data_audit.FLAGS)
for PAGE in (html, audit_html):
    ids = set(re.findall(r"\$\('([a-z]+)'\)", PAGE)); have = set(re.findall(r'id="([a-z]+)"', PAGE))
    assert ids <= have, 'the page script uses elements it does not have: %r' % sorted(ids - have)
    assert "fetch('audit.json'" in PAGE
assert 'no_about' not in a['flags'].__str__()
assert len(a['accepted']) == len(SP.accepted(ROOT)['names']) + len(SP.accepted(ROOT)['groups']) + len(SP.accepted(ROOT)['identity']) and all(x['reason'] for x in a['accepted'])
assert {'Species rows', 'Group rows', 'Accepted by design (checked and left as they are)'} <= {x['label'] for x in a['fixfirst']['stats']}
assert {x['label']: x['value'] for x in a['fixfirst']['stats']}['Accepted by design (checked and left as they are)'] == len(a['accepted'])
_t = {x['label']: x for x in a['fixfirst']['stats'] if x.get('stage') == 'main'}   # the "where did this come from" counts (owner, 22 Dec): each present, never above its total
for label in ('Species with a conservation status', 'Conservation statuses with the day they were read', 'Species names with their source and day', 'Trophic levels with their rule and day', 'Species descriptions with their rule',
              'Places with all four base nodes (sunlight, rainfall, soil, decomposers)', 'Card lines (blurb, notes, tip) with their rule and day', 'Stories with a record of their source page', 'Food webs with a record of what they were built from', 'Eating links with their evidence'):
    assert label in _t and 0 <= _t[label]['value'] <= _t[label]['of'], label
tb = a['tables']; assert set(tb) == {'main', 'pilot'} and set(tb['main']) == {'Places', 'Species', 'Journeys'} and all(r['complete'] or r['sourced'] for st in tb.values() for v in st.values() for r in v)
assert all(0 <= x[0] <= x[1] for st in tb.values() for v in st.values() for r in v for x in (r['complete'], r['sourced']) if x) and all(r['count'] > 0 for st in tb.values() for v in st.values() for r in v)   # one line per field: count, complete, sourced; main and pilot apart (owner, 22 Dec)
pk = a['pilotkinds']; assert [k['kind'] for k in pk][0] == 'Places' and all(0 <= k[c][0] <= k[c][1] for k in pk for c in ('complete', 'sourced')) and pk[0]['count'] > 0   # pilot has its own table, same columns (owner, 22 Dec)
one = a['fixfirst']['oneStep']; assert all(x['count'] == len(x['places']) > 0 for x in one) and [x['count'] for x in one] == sorted((x['count'] for x in one), reverse=True)   # pilot places one thing from main, by what they lack
assert sum(x['count'] for x in one) <= pk[0]['count']
# a ready place has a sighting record for every species (checked on the stored file: species.join rewrites the nodes)
import glob, admission, species as _sp
_tab = _sp.table(ROOT); _raw = {json.load(open(f))['id']: json.load(open(f)) for f in glob.glob(os.path.join(ROOT, 'data', 'places', '*.json')) if 'stage' in open(f).read()}
_pm = SP.pilot_missing(ROOT); _none = [e for e in _raw.values() if e.get('stage') == 'pilot' and not admission.unevidenced(e, ROOT, _tab)]
assert _pm['ready'] <= len(_none), (_pm['ready'], len(_none))
assert {'Species in places', 'Eating links'} <= {k['kind'] for k in pk} and {'Species in places', 'Eating links'} <= {r['kind'] for r in tb['pilot']['Places']}   # the pilot tables have them too (owner, 23 Dec)
assert "$('pkinds')" in html and "$('ptables')" in html
assert "$('tables')" in html and 'd.tables' in html   # the field tables, main and pilot (#2089)
print('status page ok')

# the web name check (data/audit/rowtitles.json): absent before the first run, otherwise counts by status and only the rows whose name is not already right
assert SP.web(ROOT, rows) is None or isinstance(SP.web(ROOT, rows)['asOf'], str)
with tempfile.TemporaryDirectory() as d:
    os.makedirs(os.path.join(d, 'data', 'audit'))
    ids = [r['id'] for r in rows[:3]]
    json.dump({'asOf': '2026-11-23', 'rows': {ids[0]: ['same', 'A', ''], ids[1]: ['change', 'B', 'article title'], ids[2]: ['unresolved', '', 'no name']}}, open(os.path.join(d, 'data', 'audit', 'rowtitles.json'), 'w'))
    w = SP.web(d, rows)
    assert w['asOf'] == '2026-11-23' and {x['status']: x['rows'] for x in w['status']} == {'name already right': 1, 'would be renamed': 1, 'cannot be settled': 1}
    assert [x['id'] for x in w['rows']] == sorted(ids[1:]) and all(x['status'] != 'name already right' for x in w['rows'])
# a row in data/audit/accepted.json is not listed and not counted (owner, 26 Nov)
with tempfile.TemporaryDirectory() as d:
    os.makedirs(os.path.join(d, 'data', 'audit'))
    ids = [r['id'] for r in rows[:3]]
    json.dump({'asOf': '2026-11-23', 'rows': {ids[0]: ['wrongpage', '', 'x'], ids[1]: ['change', 'B', 'article title'], ids[2]: ['same', '', '']}}, open(os.path.join(d, 'data', 'audit', 'rowtitles.json'), 'w'))
    json.dump({'names': {ids[0]: 'synonym'}, 'identity': []}, open(os.path.join(d, 'data', 'audit', 'accepted.json'), 'w'))
    w = SP.web(d, rows)
    assert [x['id'] for x in w['rows']] == [ids[1]] and {x['status']: x['rows'] for x in w['status']} == {'name already right': 1, 'would be renamed': 1}, w
assert "$('webcard')" in audit_html and 'd.web' in audit_html
print('web check ok')

# the identity check (data/audit/identity.json): absent before the first run; shared items, groups by view, rows without an item
assert SP.identity(ROOT, rows) is None or isinstance(SP.identity(ROOT, rows)['asOf'], str)
r1 = {'latin': 'Acer spp.'}; r2 = {'latin': 'Abies spectabilis, Juniperus'}; r3 = {'latin': 'Festuca and other grasses'}
assert SP.group_view(r1, ['Q1', 'Q2', 'Acer', 'group', ''], {'Q2': 'genus'}) == SP.VIEWS[2]
assert SP.group_view(r2, ['Q1', 'Q2', 'Abies spectabilis', 'group', ''], {'Q2': 'species'}) == SP.VIEWS[3]
assert SP.group_view(r3, ['Q1', 'Q2', 'Festuca', 'group', ''], {'Q2': 'genus'}) == SP.VIEWS[3]
assert SP.group_view(r1, ['Q1', 'Q2', 'Felidae', 'group', ''], {'Q2': 'family'}) == SP.VIEWS[4]
assert SP.group_view(r1, ['Q1', '', '', 'group', ''], {}) == SP.VIEWS[1] and SP.group_view(r1, ['', '', '', 'group', 'x'], {}) == SP.VIEWS[5]
assert "$('idcard')" in audit_html and 'd.identity' in audit_html
print('identity view ok')

# problems (wrong or unneeded data) are kept apart from missing data (not there yet, pictures included)
ff = a['fixfirst']; P, M = ff['problems'], ff['missing']
assert P and M and all(isinstance(x['count'], int) and x['item'].startswith('#') for x in P + M)
assert {x['what'] for x in P}.isdisjoint({x['what'] for x in M})
assert any('picture' in x['what'].lower() for x in M)
assert any(x['what'] == 'Rows on a Wikipedia page of the wrong rank' and isinstance(x['count'], int) and x['who'] == 'you' for x in P)   # #1142
assert any(x['what'] == 'Node picture entries no place shows' and isinstance(x['count'], int) for x in P)   # orphan node entries are on the Fix first card (#1183)
assert all(x['who'] in ('me', 'job', 'you') for x in P + M) and a['fixfirst']['stats'] and all(isinstance(x['value'], int) for x in a['fixfirst']['stats'])
assert "$('needlist')" in html and "$('kinds')" in html and "$('pkinds')" in html and 'd.bykind' in html and 'd.fixfirst' in html and 'audit.html' in html   # the main page (#2089)
# the table by kind (#2089): every kind has its count and shares; a share never passes its total; a problem is listed under one kind; the audit page keeps the detail and has no top sections
bk = a['bykind']; assert [k['kind'] for k in bk][0] == 'Places' and bk[0]['count'] > 0
assert all(k['kind'] and isinstance(k['count'], int) and all(0 <= k[c][0] <= k[c][1] for c in ('complete', 'sourced')) for k in bk)
assert sum(len(k['problems']) for k in bk) == sum(1 for x in P if x['count'] > 0 and x.get('stage') != 'pilot')
assert "$('flagbars')" in audit_html and 'fixfirst' not in audit_html and 'href="./"' in audit_html
assert set(re.findall(r"\$\('([a-z]+)'\)", audit_html)) <= set(re.findall(r'id="([a-z]+)"', audit_html))
# a pilot row that no place uses is not bad data (owner, 12 Dec): the "Rows no place uses" count leaves it out
import species as _sp
_unused = sum(1 for r in rows if r['no_node'] and (_sp.table(ROOT).get(r['id']) or {}).get('stage') != 'pilot')
assert next(x['count'] for x in P if x['what'] == 'Rows no place uses') == _unused
print('problems and missing ok')

# the rules card shows the place-rule counts for every place (pilot included)
pc = SP.place_rule_counts(ROOT)
assert pc['any'] <= pc['places'] and pc['pilot'] <= pc['places']
rr = {x['rule']: x for x in SP.rules(ROOT)}
assert {'Place rule 1', 'Place rule 2', 'Place rule 5', 'Place rules, all'} <= set(rr)
assert 'Place rule 4' not in rr and str(pc['any']) in rr['Place rules, all']['broken']
print('place rule rows ok')

# the place nodes split (#1608): by type and by food web level, each adding up to its total
_st = a['fixfirst']['stats']; _v = {x['label']: x['value'] for x in _st}
for _sub in ('Place nodes by type', 'Species nodes by food web level'):
    _g = [x for x in _st if x.get('sub') == _sub]
    assert _g and sum(x['value'] for x in _g) <= _g[0]['of'], _sub
assert sum(x['value'] for x in _st if x.get('sub') == 'Place nodes by type') == _v['Place nodes']
print('node split ok')
_wr = [r for r in P if r['what'].startswith('Rows on a Wikipedia page of the wrong rank')]   # #1142: a species whose genus is monotypic sits on the genus page by design (accepted.json), so it is not listed
import identitycheck
_mm = set(identitycheck.mismatches({r['sid']: r for r in _sp.table(ROOT).values() if r.get('sid')}, json.load(open(os.path.join(ROOT, 'data', 'audit', 'identity.json'))))) - set(SP.accepted(ROOT)['names'])
assert _wr and sum(r['count'] for r in _wr) <= len(_mm), (_wr, len(_mm))   # accepted rows are never counted; how many others there are is the data's business (a data pull request must not turn main red, #787)
print('wrong-rank row ok')
