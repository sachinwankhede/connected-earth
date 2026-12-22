#!/usr/bin/env python3
"""Validate one ecosystem data file: python3 validate.py data_new/<id>.json"""
import json,re,sys,os,difflib
here=os.path.dirname(os.path.abspath(__file__))
ROOT=os.path.dirname(here)
tpl=open(os.path.join(ROOT,'src','app','glyphs.js')).read()   # the icon table lives in this piece of the app (#257)
i0=tpl.index('var ICONS = {'); i1=tpl.index('\n  };',i0)
ICONS=set(re.findall(r"^\s{4}(\w+):",tpl[i0:i1],re.M))
geo=json.load(open(os.path.join(ROOT,'data','geo','geo.json')))
C={c['name']:c['cont'] for c in geo['countries']}; S={s['name'] for s in geo['states']}
sys.path.insert(0,here)
sys.path.insert(0,os.path.join(os.path.dirname(here),"lib"))
import species, geoids, contracts
def check(path, tab=None):
    e=species.load(path, tab); errs=[]; warn=[]
    for x in geoids.name_form(e):
        errs.append('country and state are ids from data/geo/geo.json, not names: %r (rewrite with python3 build/places_ids.py; if it is not found there, the name is wrong)'%x)
    for k in ('id','name','short','place','lat','lon','side','blurb','sources','notes','nodes','raw','country','imgwiki','icon','tier','kind'):
        if k not in e: errs.append('missing field '+k)
    if errs: return errs,warn
    if os.path.basename(path)!=e['id']+'.json': errs.append('file name must be <id>.json')
    if not re.fullmatch(r'[a-z][a-z0-9]*',e['id']): errs.append('id must be lowercase letters/digits')
    if e['side'] not in ('l','r'): errs.append('side must be l or r')
    if not(-90<=e['lat']<=90 and -180<=e['lon']<=180): errs.append('lat/lon out of range')
    if 'cont' in e and e['cont']!=geoids.continent_of(e['country']): errs.append('cont %r does not match the country (the continent comes from the country; remove cont from the file)'%e['cont'])
    geoids.names(e)
    if e['country'] not in C: errs.append('country %r not in geo.json; close: %s'%(e['country'],difflib.get_close_matches(e['country'],list(C),3)))
    elif C[e['country']]!=e['cont']: errs.append('continent for %s should be %s'%(e['country'],C[e['country']]))
    for s in e.get('states',[]):
        if s not in S: errs.append('unknown US state '+s)
    if e.get('states') and 'United States of America' not in e.get('countries',[e['country']]): errs.append('states only for the United States')
    if e['icon'] not in ICONS: errs.append('eco icon %s not in ICONS'%e['icon'])
    for k,(lo,hi) in (('story',contracts.STORY_CHARS),('matters',contracts.WHY_CHARS)):
        if k in e and not (isinstance(e[k],str) and lo<=len(e[k])<=hi): errs.append('%s must be text of %d-%d characters'%(k,lo,hi))
    if ('matters' in e) and 'story' not in e: errs.append('matters needs a story')
    if e['tier'] not in ('overview','detailed'): errs.append('tier must be overview or detailed')
    if e.get('stage','main') not in ('pilot','main'): errs.append('stage must be pilot or main (absent means main)')
    if not (isinstance(e['sources'],list) and 1<=len(e['sources'])<=8 and all(s.get('url','').startswith('https://') and s.get('title') for s in e['sources'])): errs.append('need 1-8 sources (aim for 3 or more) with title and https url')
    if len(e['sources'])<3: warn.append('only %d sources; aim for 3 or more'%len(e['sources']))
    ids=[n['id'] for n in e['nodes']]
    if len(ids)!=len(set(ids)): errs.append('duplicate node ids')
    names=[n['name'] for n in e['nodes']]
    if len(names)!=len(set(names)): errs.append('duplicate node names')
    sp=[n for n in e['nodes'] if not n.get('cat')]
    pilot=e.get('stage','main')=='pilot'; lo=contracts.PLACE_PILOT_MIN_SPECIES if pilot else 10   # a pilot place may be unfinished (owner 9 Dec) but is still a food web
    if not lo<=len(sp)<=34: errs.append('species count %d outside %d-34'%(len(sp),lo))
    if pilot and len(sp)>=lo and not (any(n.get('tl')==1 for n in sp) and any((n.get('tl') or 0)>=2 for n in sp)): warn.append('a pilot place without a plant or without an animal is missing data (needed for main)')
    cats={n.get('cat') for n in e['nodes']}
    if 'abiotic' not in cats or 'decomp' not in cats: errs.append('need an abiotic and a decomp node (#1138)')
    for n in e['nodes']:
        for k in ('id','name','latin','tl','xh','wiki','desc','ic'):
            if k not in n: errs.append('%s missing %s'%(n.get('id'),k))
        if n.get('tl') not in (0,1,2,3,4): errs.append(n['id']+' bad tl')
        if n.get('cat') in ('abiotic','decomp') and n.get('tl')!=0: errs.append(n['id']+' env/decomp must be tl 0')
        if not n.get('cat') and n.get('tl')==0: errs.append(n['id']+' species cannot be tl 0')
        if not 0<=n.get('xh',-1)<=1: errs.append(n['id']+' xh must be 0..1')
        if n.get('ic') not in ICONS: errs.append('%s icon %s unknown'%(n['id'],n.get('ic')))
        if len(n.get('desc',''))<30 or len(n['desc'])>330: warn.append(n['id']+' desc length %d (aim 40-300)'%len(n.get('desc','')))
        if not re.fullmatch(r'[a-z][a-z0-9]*',n.get('id','')): errs.append('bad node id '+str(n.get('id')))
    S_=set(ids); tl={n['id']:n['tl'] for n in e['nodes']}; seen=set()
    for r in e['raw']:
        if len(r) not in (2,3) or r[0] not in S_ or r[1] not in S_: errs.append('bad edge %s'%r); continue
        k=tuple(r)
        if k in seen: errs.append('duplicate edge %s'%r)
        seen.add(k)
        if len(r)==3 and r[2] not in ('s','r','d'): errs.append('bad edge kind %s'%r)
        if len(r)==2 and tl[r[0]]!=0 and tl[r[1]]<=tl[r[0]]-1 and tl[r[1]]<tl[r[0]]: warn.append('eats edge goes downward in tl: %s'%r)
    if e.get('tip') and e['tip'].get('id') not in S_: errs.append('tip.id not a node')   # the opening tip is optional: when it is there it names a node
    deg={i:0 for i in ids}
    for r in e['raw']:
        if r[0] in deg and r[1] in deg: deg[r[0]]+=1; deg[r[1]]+=1
    for i,d in deg.items():
        if d==0: errs.append('node %s has no links'%i)
    for n in sp:
        if n['tl']>=2 and not any(r[1]==n['id'] and (len(r)==2) for r in e['raw']): warn.append('consumer %s has no food (eats) edge'%n['id'])
    return errs,warn
if __name__=='__main__':
    bad=0
    import glob
    paths=sys.argv[1:] or sorted(glob.glob(os.path.join(ROOT,'data','places','*.json')))   # Q2: no arguments checks every place file instead of nothing
    if not paths: print('ERROR no place files to check'); sys.exit(1)   # a run that checked nothing is a failure, never a pass
    tab=species.table()   # one read for every place (#2012)
    for p in paths:
        errs,warn=check(p,tab)
        print(p, 'OK' if not errs else 'ERRORS')
        for x in errs: print('  ERROR',x)
        for x in warn: print('  warn ',x)
        bad+=bool(errs)
    sys.exit(1 if bad else 0)
