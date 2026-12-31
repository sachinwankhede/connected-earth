#!/usr/bin/env python3
"""outlinegeom.py: the park outline as a GBIF search area (rule 1 of docs/PROMOTION.md, #1326; owner, 5 Dec 2026: sightings inside the outline with a margin of up to 2 km).

`search_wkt(rings, margin_km)` returns a WKT polygon for the outline widened by the margin, or None when it cannot be used (no shapely, no usable ring, a result too long for a GBIF
request) so the caller falls back to the circle and records that. Rings are the outline file's own format: a flat [lon, lat, lon, lat, ...] list per ring. Needs the `shapely` package
(a 100-outline sample and all 1,387 outlines buffer to a valid shape with it; a plain-Python buffer failed on a third of them). Shapes are simplified until the URL-encoded WKT fits `max_chars` (3,200): GBIF answers 400 to a request URL longer than about 3,700 characters (measured 7 Dec 2026: 3,600 works, 3,900 fails), and the request adds about 230 characters to the WKT. The old limit was 7,000 raw characters (about 9,500 encoded), so every outline over about 2,400 characters made the species search return nothing (Olympic National Park: 0 species)."""
import math
from urllib.parse import quote as _quote

KM_LAT = 110.57
try:
    from shapely.geometry import Polygon, box as _box
    from shapely.ops import unary_union
    from shapely.validation import make_valid
    from shapely import wkt as _wkt
    from shapely.affinity import scale as _scale
except ImportError:   # the caller falls back to the circle
    Polygon = None


def _clean(w):
    """`w` (a rounded WKT) without its degenerate rings: the shape read back, rings of fewer than 3 distinct points removed, written again. None when nothing is left."""
    g = _wkt.loads(w)
    parts = list(g.geoms) if hasattr(g, 'geoms') else [g]
    keep = []
    for p in parts:
        if p.geom_type != 'Polygon' or len({tuple(c) for c in p.exterior.coords}) < 3: continue
        holes = [h for h in p.interiors if len({tuple(c) for c in h.coords}) >= 3]
        keep.append(Polygon(p.exterior.coords, holes))
    if not keep: return None
    from shapely.geometry import MultiPolygon
    return _wkt.dumps(keep[0] if len(keep) == 1 else MultiPolygon(keep), rounding_precision=4)


def search_wkt(rings, margin_km=2.0, max_chars=3200):
    if Polygon is None: return None
    rings = [r for r in (rings or []) if r and len(r) >= 8]
    if not rings: return None
    lats = [y for r in rings for y in r[1::2]]; k = math.cos(math.radians(sum(lats) / len(lats))); kx = 111.32 * k
    polys = []
    for r in rings:
        p = [(x * kx, y * KM_LAT) for x, y in zip(r[0::2], r[1::2])]
        if len(p) >= 4: polys.append(make_valid(Polygon(p)))
    if not polys: return None
    g = unary_union(polys).buffer(max(margin_km, 0.0))
    if g.is_empty or not g.is_valid: return None
    widest = 0.025 * math.sqrt(g.area)   # km: a very large region (the Amazon) may be drawn more roughly, by up to 2.5% of its width, rather than fall back to a small circle
    tols = [0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.4] + [t for t in (12.8, 25.6, 51.2) if t <= widest]
    if widest > 12.8:   # and its slivers and gaps are not worth their length
        g = unary_union([Polygon(p.exterior.coords) for p in getattr(g, 'geoms', [g]) if p.area >= 0.001 * g.area])
    def fit(s):
        if s.is_empty or not s.is_valid: return None
        s = _scale(s, xfact=1 / kx, yfact=1 / KM_LAT, origin=(0, 0))   # km back to degrees
        b = s.bounds
        if b[0] < -180 or b[2] > 180:   # the margin of an outline on the date line passes 180 degrees and GBIF answers 400 (Wrangel, 30 Dec): cut it there
            s = s.intersection(_box(-180, -90, 180, 90))
        w = _wkt.dumps(s, rounding_precision=4)
        w = _clean(w)   # rounding to 4 decimals can collapse a sliver ring to fewer than 3 distinct points, which GBIF answers with 400 (Buffalo Gap, 11 Dec)
        return w if w and len(_quote(w)) <= max_chars else None
    for tol in tols:
        w = fit(g.simplify(tol))
        if w: return w
    # an outline of too many parts to send (Greenland, Eritrea's islands): search its largest parts, as many as fit, not a small circle round one point. A part left out can only lose a sighting.
    kept, best = [], None
    for part in sorted(getattr(g, 'geoms', [g]), key=lambda x: -x.area):
        piece = part.simplify(tols[-1])
        if piece.is_empty or not piece.is_valid: continue
        w = fit(unary_union(kept + [piece]))
        if w: kept.append(piece); best = w
    return best
