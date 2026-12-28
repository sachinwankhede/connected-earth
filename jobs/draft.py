#!/usr/bin/env python3
"""draft.py <id>|all : species near each park (GBIF) + what each animal eats (GloBI), cached. Writes drafts/<id>.json"""
import sys,json,math,subprocess,urllib.parse,os,csv,io,hashlib
from concurrent.futures import ThreadPoolExecutor
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'lib')); import fetch, carnidiet   # every download goes through the allowed-sources guard (lib/fetch.py)
here=os.environ.get('WORK') or os.path.dirname(os.path.abspath(__file__))  # work dir holds cache/ drafts/ parks.json
UA = {'User-Agent': 'ConnectedEarth/1.0 (+https://connected-earth-5ps.pages.dev/)'}   # GloBI answers 403 to Python's default User-Agent (14 Nov, #863); the live site is the contact
def getu(u, errs=None):
    """The text of `u`, retried three times; None when all fail. With `errs` (a list) the last error is appended, so a failed request is counted and not read as "no result" (#1413)."""
    last = None
    for _ in range(3):
        try: return fetch.fetch_text(u, timeout=90, encoding='utf8', headers=UA)
        except PermissionError: raise
        except Exception as ex: last = ex
    if errs is not None: errs.append('%s: %s' % (u.split('?')[0].replace('https://', '')[:60], str(last)[:100]))
    return None
def cached(key,fn):
    p=os.path.join(here,'cache',hashlib.md5(key.encode()).hexdigest()+'.json')
    if os.path.exists(p):
        try: return json.load(open(p))
        except ValueError: pass            # a half-written file (two threads asked for the same key): fetch again
    v=fn()
    if v is not None:
        t='%s.%d.%d.tmp'%(p,os.getpid(),__import__('threading').get_ident()); json.dump(v,open(t,'w')); os.replace(t,p)   # written whole, then moved into place
    return v
G={'Mammals':359,'Birds':212,'Reptiles':11592253,'Amphibians':131,'Fish':204,'Insects':216,'Plants':7707728}
LIM={'Mammals':20,'Birds':34,'Reptiles':10,'Amphibians':8,'Fish':14,'Insects':18,'Plants':30}
def circ(lat,lon,rad):
    pts=[(lon+rad/(111.32*math.cos(math.radians(lat)))*math.cos(2*math.pi*i/16), lat+rad/110.57*math.sin(2*math.pi*i/16)) for i in range(16)]; pts.append(pts[0])
    return 'POLYGON(('+','.join('%.4f %.4f'%p for p in pts)+'))'
def search_area(p):
    """(WKT, how) for one point of the park: the outline widened by the margin when the park has one (rule 1, #1326), else the circle. p['speciesArea'] records which."""
    if p.get('outline'):
        import outlinegeom
        w=outlinegeom.search_wkt(p['outline'],p.get('margin',2.0))
        if w: return w,'outline'
    return None,'circle'
def sp(k, errs=None):
    def f():
        t=getu('https://api.gbif.org/v1/species/%s'%k, errs)
        if not t: return None
        d=json.loads(t); return {'name':d.get('canonicalName') or d.get('species'),'common':d.get('vernacularName'),'family':d.get('family'),'order':d.get('order'),'cls':d.get('class'),'genus':d.get('genus')}
    return k,cached('sp'+str(k),f)
def eats_names(n, errs=None):
    """The names GloBI says `n` eats (species and the taxa above them); None when the request failed."""
    u='https://api.globalbioticinteractions.org/interaction?sourceTaxon=%s&interactionType=eats&field=source_taxon_name&field=target_taxon_name&field=target_taxon_path&limit=1500&type=csv'%urllib.parse.quote(n)
    t=getu(u, errs)
    if t is None: return None
    rows=list(csv.reader(io.StringIO(t)))[1:]
    names=set()
    for r in rows:
        if len(r)>2 and r[0].lower()==n.lower():
            names.add(r[1])
            for x in r[2].split('|'): names.add(x.strip())
    return sorted(names)
def eats(n, errs=None):
    return n,cached('eats'+n,lambda:eats_names(n,errs))
def run(p):
    import licences
    area_wkt,how=search_area(p)
    p=dict(p,speciesArea=how); rings=p.pop('outline',None)
    out={'id':p['id'],'park':p,'groups':{}}; fails=[]   # failed requests of this place: counted, never read as "no species" (#1413)
    pts=p.get('points') or [[p['lon'],p['lat']]]
    def facet(g):
        tot={}
        for (lo,la) in pts:
            wkt=area_wkt or circ(la,lo,p['radius'])
            u='https://api.gbif.org/v1/occurrence/search?limit=0&hasCoordinate=true&occurrenceStatus=PRESENT%s&taxonKey=%d&geometry=%s&facet=speciesKey&facetLimit=%d'%(licences.gbif_query(),G[g],urllib.parse.quote(wkt),LIM[g])
            key='facet%s%s'%(p['id'],g) if len(pts)==1 else 'facet%s%s%.4f%.4f'%(p['id'],g,lo,la)
            t=cached(key,lambda:(lambda r:r and json.loads(r))(getu(u,fails)))
            f=(t or {}).get('facets',[{}])
            for c in (f[0].get('counts',[]) if f else []): tot[c['name']]=tot.get(c['name'],0)+c['count']
        return g,sorted(tot.items(),key=lambda x:-x[1])[:LIM[g]]
    facs=dict(facet(g) for g in G)
    keys=sorted({k for v in facs.values() for k,_ in v})
    with ThreadPoolExecutor(8) as ex: info=dict(ex.map(lambda k:sp(k,fails),keys))
    allsp=[]
    for g,v in facs.items():
        out['groups'][g]=[]
        for k,c in v:
            i=info.get(k)
            if i and i['name'] and len(i['name'].split())>=2:
                out['groups'][g].append(dict(latin=i['name'],common=i['common'],family=i['family'],order=i['order'],cls=i['cls'],genus=i['genus'],records=c)); allsp.append(i['name'])
    cons=[x['latin'] for g in ('Mammals','Birds','Reptiles','Amphibians','Fish','Insects') for x in out['groups'][g]]
    with ThreadPoolExecutor(6) as ex: out['eats']=dict(ex.map(lambda n:eats(n,fails),cons))
    out['eats_cd']=carnidiet.eats(cons)   # CarniDIET 1.0 prey of those consumers (code cd, #1439); {} when the file is not available
    if fails: out['failed']=len(fails); out['failed_first']=fails[0]; print('%s: %d request(s) failed, first: %s'%(p['id'],len(fails),fails[0]),flush=True)
    json.dump(out,open(os.path.join(here,'drafts',p['id']+'.json'),'w'),ensure_ascii=False)
    return p['id'],{g:len(v) for g,v in out['groups'].items()}
if __name__=='__main__':
    for d in ('cache','drafts'): os.makedirs(os.path.join(here,d),exist_ok=True)
    P=json.load(open(os.path.join(here,'parks.json')))
    sel=[p for p in P if sys.argv[1]=='all' or p['id']==sys.argv[1]]
    with ThreadPoolExecutor(3) as ex:
        for r in ex.map(run,sel): print(*r,flush=True)
