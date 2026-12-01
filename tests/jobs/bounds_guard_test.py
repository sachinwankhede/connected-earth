import os, sys, unittest
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(R, d))
import bounds


class Guard(unittest.TestCase):
    def test_download_guard_is_not_shadowed_by_fetch_function(self):
        # bounds.fetch(place) is a function; the download guard must stay reachable as a module (it was shadowed, so every PAD-US query failed silently)
        self.assertTrue(hasattr(bounds._guard, 'urlopen'))
        self.assertTrue(callable(bounds.fetch))


if __name__ == '__main__': unittest.main()
