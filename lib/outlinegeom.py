#!/usr/bin/env python3
"""outlinegeom.py: the park outline as a GBIF search area (rule 1 of docs/PROMOTION.md, #1326; owner, 5 Dec 2026: sightings inside the outline with a margin of up to 2 km).

`search_wkt(rings, margin_km)` returns a WKT polygon for the outline widened by the margin, or None when it cannot be used (no shapely, no usable ring, a result too long for a GBIF
request) so the caller falls back to the circle and records that. Rings are the outline file's own format: a flat [lon, lat, lon, lat, ...] list per ring. Needs the `shapely` package
(a 100-outline sample and all 1,387 outlines buffer to a valid shape with it; a plain-Python buffer failed on a third of them). Shapes are simplified until the WKT fits `max_chars`: 5,000, because the request carries the WKT URL-encoded (about 1.34 times longer) and GBIF answers 400 to a URL over about 8,190 characters; at 7,000 an outline of 5,900 to 7,000 characters made the species search return nothing (Olympic National Park, 7 Dec)."""
import math

KM_LAT = 110.57
try:
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from shapely.validation import make_valid
    from shapely import wkt as _wkt
    from shapely.affinity import scale as _scale
except ImportError:   # the caller falls back to the circle
    Polygon = None


def search_wkt(rings, margin_km=2.0, max_chars=5000):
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
    for tol in (0.05, 0.1, 0.2, 0.4, 0.8, 1.6):
        s = g.simplify(tol)
        if s.is_empty or not s.is_valid: continue
        s = _scale(s, xfact=1 / kx, yfact=1 / KM_LAT, origin=(0, 0))   # km back to degrees
        w = _wkt.dumps(s, rounding_precision=4)
        if len(w) <= max_chars: return w
    return None
