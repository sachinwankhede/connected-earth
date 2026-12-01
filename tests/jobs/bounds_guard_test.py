import os, sys, unittest
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(R, d))
import bounds


class Guard(unittest.TestCase):
    def test_download_guard_is_not_shadowed(self):
        # a function named fetch once replaced the guard module, so every PAD-US query failed silently
        self.assertTrue(hasattr(bounds.fetch, 'urlopen'))
        self.assertTrue(callable(bounds.outline_for))


if __name__ == '__main__': unittest.main()
