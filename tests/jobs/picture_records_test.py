#!/usr/bin/env python3
"""Node and journey pictures: one record file per item (#2020). A commit writes only the records that changed; the readers give back the same rows."""
import json, os, shutil, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
for d in ('lib', 'build'): sys.path.insert(0, os.path.join(HERE, '..', '..', d))
import node_photos as NP, journey_photos as JP, journey_pics as JPC, picture_records as rec

ROW = {'a': 'A. Author', 'l': 'CC BY 2.0', 'lu': 'https://x', 'p': 'https://y', 'f': 'abc.webp', 'checkedAt': '2026-01-01T00:00:00+00:00'}

def put(root, rel, obj):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(obj, open(p, 'w'))


class Records(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d)

    def test_nodes_are_one_file_each_and_only_changed_ones_are_rewritten(self):
        w = NP.NodePhotos(self.d); w.pics.update({'sunlight': dict(ROW), 'rain': dict(ROW, f='def.webp')}); w.commit()
        self.assertEqual(json.load(open(rec.path(self.d, rec.NODES, 'rain')))['pic']['f'], 'def.webp')
        again = NP.NodePhotos(self.d); self.assertEqual(again.pics, w.pics)
        before = os.stat(rec.path(self.d, rec.NODES, 'sunlight')).st_mtime_ns
        again.commit(); self.assertEqual(os.stat(rec.path(self.d, rec.NODES, 'sunlight')).st_mtime_ns, before)   # nothing changed: nothing rewritten

    def test_a_removed_node_loses_its_record(self):
        w = NP.NodePhotos(self.d); w.pics['sunlight'] = dict(ROW); w.commit()
        w = NP.NodePhotos(self.d); w.remove('sunlight', 'notfree'); w.commit()
        self.assertFalse(os.path.exists(rec.path(self.d, rec.NODES, 'sunlight'))); self.assertEqual(NP.NodePhotos(self.d).pics, {})

    def test_a_journey_record_holds_its_picture_and_larger_copy(self):
        w = JP.JourneyPhotos(self.d); w.pics.update({'osprey': dict(ROW, f='osprey.webp'), 'other': dict(ROW, f='other.webp')}); w.large['osprey'] = 'osprey.webp'; w.commit()
        self.assertEqual(json.load(open(rec.path(self.d, rec.JOURNEYS, 'osprey'))), {'pic': dict(ROW, f='osprey.webp'), 'large': 'osprey.webp'})
        self.assertEqual(json.load(open(rec.path(self.d, rec.JOURNEYS, 'other'))), {'pic': dict(ROW, f='other.webp')})
        got = JPC.load(self.d); self.assertEqual((sorted(got['pics']), got['large'], got['shape']), (['osprey', 'other'], {'osprey': 'osprey.webp'}, 'journey'))
        self.assertEqual(JP.JourneyPhotos(self.d).pics, w.pics)

if __name__ == '__main__': unittest.main()
