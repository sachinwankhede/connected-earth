#!/usr/bin/env python3
"""Node and journey pictures: one record file per item (#2020). The old combined lists are read until the first commit, which writes every record and removes them; the readers give the same rows either way."""
import json, os, shutil, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
for d in ('lib', 'build'): sys.path.insert(0, os.path.join(HERE, '..', '..', d))
import node_photos as NP, journey_photos as JP, journey_pics as JPC, picture_records as rec

ROW = {'a': 'A. Author', 'l': 'CC BY 2.0', 'lu': 'https://x', 'p': 'https://y', 'f': 'abc.webp', 'checkedAt': '2026-01-01T00:00:00+00:00'}

def put(root, rel, obj):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(obj, open(p, 'w'))


class Records(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d)

    def test_nodes_move_from_the_old_list_to_one_file_each(self):
        put(self.d, 'photos/node_pictures.json', {'sunlight': dict(ROW), 'rain': dict(ROW, f='def.webp')})
        w = NP.NodePhotos(self.d); self.assertEqual(sorted(w.pics), ['rain', 'sunlight'])
        w.commit()
        self.assertFalse(os.path.exists(os.path.join(self.d, 'photos', 'node_pictures.json')))
        self.assertEqual(json.load(open(rec.path(self.d, rec.NODES, 'rain')))['pic']['f'], 'def.webp')
        again = NP.NodePhotos(self.d); self.assertEqual(again.pics, w.pics)
        before = os.stat(rec.path(self.d, rec.NODES, 'sunlight')).st_mtime_ns
        again.commit(); self.assertEqual(os.stat(rec.path(self.d, rec.NODES, 'sunlight')).st_mtime_ns, before)   # nothing changed: nothing rewritten

    def test_a_removed_node_loses_its_record(self):
        put(self.d, 'photos/node_pictures.json', {'sunlight': dict(ROW)}); w = NP.NodePhotos(self.d); w.commit()
        w = NP.NodePhotos(self.d); w.remove('sunlight', 'notfree'); w.commit()
        self.assertFalse(os.path.exists(rec.path(self.d, rec.NODES, 'sunlight'))); self.assertEqual(NP.NodePhotos(self.d).pics, {})

    def test_journeys_move_with_their_larger_copy(self):
        put(self.d, 'photos/journey_pictures.json', {'osprey': dict(ROW, f='osprey.webp'), 'other': dict(ROW, f='other.webp')}); put(self.d, 'photos/journey_large.json', {'osprey': 'osprey.webp'})
        self.assertEqual(JPC.load(self.d)['large'], {'osprey': 'osprey.webp'})
        w = JP.JourneyPhotos(self.d); w.commit()
        for f in ('journey_pictures.json', 'journey_large.json'): self.assertFalse(os.path.exists(os.path.join(self.d, 'photos', f)))
        self.assertEqual(json.load(open(rec.path(self.d, rec.JOURNEYS, 'osprey'))), {'pic': dict(ROW, f='osprey.webp'), 'large': 'osprey.webp'})
        self.assertEqual(json.load(open(rec.path(self.d, rec.JOURNEYS, 'other'))), {'pic': dict(ROW, f='other.webp')})
        got = JPC.load(self.d); self.assertEqual((sorted(got['pics']), got['large'], got['shape']), (['osprey', 'other'], {'osprey': 'osprey.webp'}, 'journey'))
        self.assertEqual(JP.JourneyPhotos(self.d).pics, w.pics)

    def test_the_real_lists_read_the_same_before_and_after(self):
        root = os.path.dirname(os.path.dirname(HERE))
        if not os.path.exists(os.path.join(root, 'photos', 'node_pictures.json')): self.skipTest('the real lists have already moved')
        for f in ('node_pictures.json', 'journey_pictures.json', 'journey_large.json', 'node_missing.json', 'node_tried.json', 'journey_missing.json', 'journey_tried.json'): put(self.d, 'photos/' + f, json.load(open(os.path.join(root, 'photos', f))))
        n0, j0 = NP.NodePhotos(self.d).pics, JP.JourneyPhotos(self.d); n0 = dict(n0); p0, l0 = dict(j0.pics), dict(j0.large)
        NP.NodePhotos(self.d).commit(); JP.JourneyPhotos(self.d).commit()
        self.assertEqual(NP.NodePhotos(self.d).pics, n0); j1 = JP.JourneyPhotos(self.d); self.assertEqual((j1.pics, j1.large), (p0, l0))

if __name__ == '__main__': unittest.main()
