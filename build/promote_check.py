#!/usr/bin/env python3
"""promote_check.py [id ...]: check pilot places against docs/PROMOTION.md (floors, official list, photo). Does not move anything."""
import json,glob,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import species
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'lib')); import admission, place_pics
man=place_pics.load(ROOT)['pics']   # the rules are one function (DATA-RULES P7), shared with the place writer and the validator
_T=[]
def _tab():   # the species rows by id, read once
    if not _T: import species; _T.append(species.table(ROOT))
    return _T[0]
def _recs():
    if not _T[1:]:
        import place_inputs; _T.append(place_inputs.PlaceInputs(ROOT).recs)
    return _T[1]
def _raw(e):
    """The place as stored: species.load() drops each node's species row id, so the area-record count on a loaded place is always 0 (23 Dec: 13 places read as ready that the writer refused)."""
    f=os.path.join(ROOT,'data','places',e['id']+'.json')
    if not os.path.exists(f): return e
    with open(f,encoding='utf-8') as h: return json.load(h)
def check(e):
    ns,npl,nl,_,_=admission.counts(e,lambda n:n['tl']); why=admission.problems(e,lambda n:n['tl'],has_picture=admission.pictured(e,ROOT),unevidenced=admission.unevidenced(_raw(e),ROOT,_tab())); official=admission.official_list(e)
    sp,pl,links=range(ns),range(npl),range(nl)
    ph='stored' if (e.get('id') in man or e.get('imgwiki') in man) else ('icon/live' )   # the picture list is keyed by place id (new shape, #887) or by Wikipedia title (old shape)
    why = list(why) + admission.unsourced(e, ROOT, _recs())   # owner 22 Dec (#2122): sourced before it moves, no backfilling
    return dict(id=e['id'],name=e['name'],official=official,species=ns,plants=npl,links=nl,photo=ph,pass_=not why,why=why)
if __name__=='__main__':
    want=set(sys.argv[1:]); rows=[]
    tab=species.table()
    for f in sorted(glob.glob(os.path.join(ROOT,'data','places','*.json'))):
        e=species.load(f,tab)
        if e.get('stage')!='pilot': continue
        if want and e['id'] not in want: continue
        rows.append(check(e))
    ok=[r for r in rows if r['pass_']]
    print(len(rows),'checked;',len(ok),'pass')
    for r in rows:
        if not r['pass_']: print('  FAIL',r['name'],'|',', '.join(r['why']))
