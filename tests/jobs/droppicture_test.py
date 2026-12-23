import os, sys, unittest
from unittest import mock
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', d))
import updateplaces as U, place_photos


class Drop(unittest.TestCase):
    def run_one(self, stage, moved='updated', pics={'a': {}}):
        w = mock.Mock(places={'a': {'stage': stage}}); w.update.return_value = {'status': moved}
        p = mock.Mock(pics=pics)
        with mock.patch.object(place_photos, 'PlacePhotos', return_value=p): r = U.drop_picture('.', w, 'a')
        return r, w, p

    def test_a_main_place_moves_to_pilot_and_loses_the_picture(self):
        r, w, p = self.run_one('main')
        w.update.assert_called_once_with('a', {'stage': 'pilot'}, dry=False); p.remove.assert_called_once_with('a', 'wrongpage', 'wikipedia'); p.commit.assert_called_once()

    def test_a_refused_move_removes_nothing(self):
        r, w, p = self.run_one('main', 'refused'); self.assertEqual(r['status'], 'refused'); p.remove.assert_not_called()

    def test_no_picture_is_refused(self):
        r, w, p = self.run_one('main', pics={}); self.assertEqual(r['status'], 'refused'); w.update.assert_not_called()

    def test_the_line_is_accepted(self):
        self.assertTrue(U.parse('[{"id": "a", "drop_picture": "wrong"}]'))


if __name__ == '__main__': unittest.main()
