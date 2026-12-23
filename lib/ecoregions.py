"""ecoregions.py: read RESOLVE Ecoregions 2017 (CC BY 4.0; ecoregions2017.appspot.com) for the outlines of large natural regions (#1617). Standard library only: the zip holds a shapefile (.shp polygons, .dbf names)."""
import io, struct, urllib.request, zipfile
import fetch

URL = 'https://storage.googleapis.com/teow2016/Ecoregions2017.zip'


def names(dbf, field='ECO_NAME'):
    """The `field` of every record of a .dbf, in record order."""
    n, head, size = struct.unpack('<IHH', dbf[4:12]); at = 1; where = None
    for i in range(32, head - 1, 32):
        f = dbf[i:i + 32]
        if f[0] == 0x0D: break
        name = f[:11].split(b'\0')[0].decode('ascii'); length = f[16]
        if name == field: where = (at, length)
        at += length
    if where is None: raise ValueError('no field %s' % field)
    def text(b):   # the RESOLVE file writes its accented names in Latin-1, not UTF-8
        try: return b.decode('utf-8').strip()
        except UnicodeDecodeError: return b.decode('latin-1').strip()
    return [text(dbf[head + k * size + where[0]: head + k * size + sum(where)]) for k in range(n)]


def shapes(shp):
    """The rings of every record of a polygon .shp: [[(x, y), ...], ...] per record, outer rings only (clockwise in a shapefile)."""
    out = []; i = 100
    while i < len(shp):
        length = struct.unpack('>I', shp[i + 4:i + 8])[0] * 2; rec = shp[i + 8:i + 8 + length]; i += 8 + length
        rings = []
        if struct.unpack('<i', rec[:4])[0] in (5, 15, 25):
            np_, npt = struct.unpack('<ii', rec[36:44]); parts = list(struct.unpack('<%di' % np_, rec[44:44 + 4 * np_])) + [npt]; base = 44 + 4 * np_
            for a, b in zip(parts, parts[1:]):
                v = struct.unpack('<%dd' % (2 * (b - a)), rec[base + 16 * a: base + 16 * b]); pts = list(zip(v[0::2], v[1::2]))
                if sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:])) < 0: rings.append(pts)
        out.append(rings)
    return out


def inside(x, y, rings):
    hit = False
    for r in rings:
        for (x1, y1), (x2, y2) in zip(r, r[1:]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1): hit = not hit
    return hit


def read(data):
    """{ECO_NAME: rings} from the zip's bytes."""
    z = zipfile.ZipFile(io.BytesIO(data)); pick = lambda ext: z.read([n for n in z.namelist() if n.lower().endswith(ext)][0])
    out = {}
    for name, rings in zip(names(pick('.dbf')), shapes(pick('.shp'))): out.setdefault(name, []).extend(rings)
    return out


def union(groups):
    """One outline from several neighbouring ecoregions (the Amazon is many): an edge two of them share is a border inside the region and is dropped, the edges left are joined back into rings, and a ring
    inside another is dropped (a region that fills a hole of its neighbour; outlines keep outer rings only)."""
    edges = {}
    for rings in groups:
        for r in rings:
            pts = [(round(x, 6), round(y, 6)) for x, y in r]
            for a, b in zip(pts, pts[1:]):
                if a == b: continue
                k = (a, b) if a < b else (b, a)
                edges[k] = edges.get(k, 0) + 1
    near = {}
    for (a, b), n in edges.items():
        if n % 2: near.setdefault(a, []).append(b); near.setdefault(b, []).append(a)
    out = []
    for start in list(near):
        while near[start]:
            ring = [start]; at = start
            while near[at]:
                nxt = near[at].pop(); near[nxt].remove(at); ring.append(nxt); at = nxt
                if at == start: break
            if len(ring) >= 4 and ring[0] == ring[-1]: out.append(ring)
    def box(r): xs, ys = zip(*r); return min(xs), min(ys), max(xs), max(ys)
    boxes = [box(r) for r in out]
    def held(i):
        (x1, y1), (x2, y2) = out[i][0], out[i][1]; x, y = (x1 + x2) / 2, (y1 + y2) / 2
        return any(j != i and boxes[j][0] <= x <= boxes[j][2] and boxes[j][1] <= y <= boxes[j][3] and inside(x, y, [out[j]]) for j in range(len(out)))
    return [r for i, r in enumerate(out) if not held(i)]


_cache = {}


def regions():
    if 'r' not in _cache:
        with fetch.urlopen(urllib.request.Request(URL), timeout=600) as h: _cache['r'] = read(h.read())
    return _cache['r']


def at_point(lat, lon):
    """The names of the ecoregions that hold the point."""
    return [n for n, r in regions().items() if inside(lon, lat, r)]
