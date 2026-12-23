#!/usr/bin/env python3
"""#1617: lib/ecoregions.py reads names and outer rings from a zipped shapefile."""
import io, os, struct, sys, unittest, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'lib'))
import ecoregions


def archive():
    pts = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
    rec = struct.pack('<i4dii', 5, 0, 0, 1, 1, 1, len(pts)) + struct.pack('<i', 0) + b''.join(struct.pack('<2d', *p) for p in pts)
    shp = b'\0' * 100 + struct.pack('>II', 1, len(rec) // 2) + rec
    field = b'ECO_NAME'.ljust(11, b'\0') + b'C' + b'\0' * 4 + bytes([10]) + b'\0' * 15
    dbf = struct.pack('<B3BIHH', 3, 0, 0, 0, 1, 65, 11).ljust(32, b'\0') + field + b'\r' + b' ' + b'Desert'.ljust(10)
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z: z.writestr('e.shp', shp); z.writestr('e.dbf', dbf)
    return b.getvalue()


class T(unittest.TestCase):
    def test_read_and_point_in_region(self):
        r = ecoregions.read(archive())
        self.assertEqual(list(r), ['Desert']); self.assertEqual(len(r['Desert']), 1)
        self.assertTrue(ecoregions.inside(0.5, 0.5, r['Desert'])); self.assertFalse(ecoregions.inside(2, 0.5, r['Desert']))

    def test_union_drops_shared_borders_and_nested_rings(self):
        sq = lambda x, y, n=1.0: [(x, y), (x, y + n), (x + n, y + n), (x + n, y), (x, y)]
        two = ecoregions.union([[sq(0, 0)], [sq(1, 0)]])
        self.assertEqual(len(two), 1); self.assertTrue(ecoregions.inside(0.5, 0.5, two)); self.assertTrue(ecoregions.inside(1.5, 0.5, two))
        self.assertNotIn(((1.0, 0.0), (1.0, 1.0)), [tuple(p) for p in zip(two[0], two[0][1:])])
        held = ecoregions.union([[sq(0, 0, 4)], [sq(1, 1)]])   # a region filling a hole of its neighbour: outer rings only
        self.assertEqual(len(held), 1); self.assertTrue(ecoregions.inside(1.5, 1.5, held))

    def test_accented_names_in_latin1_or_utf8(self):
        for enc in ('latin-1', 'utf-8'):
            field = b'ECO_NAME'.ljust(11, b'\0') + b'C' + b'\0' * 4 + bytes([10]) + b'\0' * 15
            dbf = struct.pack('<B3BIHH', 3, 0, 0, 0, 1, 65, 11).ljust(32, b'\0') + field + b'\r' + b' ' + 'várzea'.encode(enc).ljust(10)
            self.assertEqual(ecoregions.names(dbf), ['várzea'], enc)


if __name__ == '__main__': unittest.main()
