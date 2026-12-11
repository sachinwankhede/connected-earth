"""carnidiet.py: eating links from CarniDIET 1.0 (Middleton et al. 2021; CC0; Zenodo record 6363484, the copy of Dryad doi 10.5061/dryad.2v6wwpzmr; #1439, owner 11 Dec).
One record says a named carnivore species was found eating a named prey species (scat, stomach or tissue studies). A link built from it has evidence code `cd`: [cd, consumer Latin name, prey Latin name],
like the GloBI code `g`. Only a record whose prey is a full species name (two or more words, not NA) counts; a genus or a group never makes a link.
The file (25 MB) is fetched once per process through lib/fetch.py (host zenodo.org, listed in lib/allowed_sources.json); a failed download means no `cd` links, never an error in the caller."""
import csv, io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
URL = 'https://zenodo.org/records/6363484/files/CarniDIET_1.0.csv?download=1'
_cache = {}


def norm(v): return (v or '').strip().replace('_', ' ').lower()


def pairs(text):
    """{consumer Latin name (lower case): set of prey Latin names (lower case)} from the CSV text."""
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        c, p = norm(r.get('scientificNameCarni')), norm(r.get('scientificNamePrey'))
        if c and p != 'na' and len(p.split()) >= 2 and len(c.split()) >= 2: out.setdefault(c, set()).add(p)
    return out


def _disk():
    import tempfile
    return os.environ.get('CARNIDIET_CACHE') or os.path.join(tempfile.gettempdir(), 'carnidiet-pairs.json')


def load():
    """The pairs of the whole file, fetched once per run (kept in a temporary file, because the place builder runs in a new process for each place); {} when the file cannot be read."""
    if 'p' not in _cache:
        import json
        f = _disk()
        try:
            if os.path.exists(f):
                _cache['p'] = {c: set(v) for c, v in json.load(open(f)).items()}
            else:
                import fetch
                _cache['p'] = pairs(fetch.fetch_bytes(URL, timeout=300).decode('utf-8', errors='replace'))
                if _cache['p']: json.dump({c: sorted(v) for c, v in _cache['p'].items()}, open(f + '.tmp', 'w')); os.replace(f + '.tmp', f)
        except Exception as ex:
            print('carnidiet: not available (%s)' % ex, flush=True); _cache['p'] = {}
    return _cache['p']


def eats(consumers):
    """{consumer: sorted prey names} for those of the given consumer Latin names the file knows."""
    p = load()
    return {c: sorted(p[norm(c)]) for c in consumers if norm(c) in p}
