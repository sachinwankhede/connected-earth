"""Test helper (#2017): write species picture fixtures as one record per species, the shape the data has. put_list(root, 'pic'|'medium'|'large', {sid: value}) sets that part of the records exactly as the old
combined list file was written: the species not in the mapping lose it (a record with no part left is removed)."""
import json, os

def _path(root, sid): return os.path.join(root, 'photos', 'species-records', sid[:2], sid + '.json')

def put_list(root, part, mapping):
    base = os.path.join(root, 'photos', 'species-records')
    for d in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        for f in sorted(os.listdir(os.path.join(base, d))):
            sid = f[:-5]; p = os.path.join(base, d, f)
            if sid in mapping: continue
            rec = json.load(open(p)); rec.pop(part, None)
            if rec: json.dump(rec, open(p, 'w'))
            else: os.remove(p)
    for sid, v in mapping.items():
        p = _path(root, sid); os.makedirs(os.path.dirname(p), exist_ok=True)
        rec = json.load(open(p)) if os.path.exists(p) else {}
        rec[part] = v; json.dump(rec, open(p, 'w'))

def add(root, part, sid, value):
    """Set one species' part and leave every other record as it is."""
    p = _path(root, sid); os.makedirs(os.path.dirname(p), exist_ok=True)
    rec = json.load(open(p)) if os.path.exists(p) else {}
    rec[part] = value; json.dump(rec, open(p, 'w'))
