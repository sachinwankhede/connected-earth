#!/usr/bin/env python3
"""A rename drops a row's conservation status; updatespecies asks for it again in the same run (23 Dec: 14 rows were left without one)."""
import json, os, shutil, subprocess, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import conservation, species


class Test(unittest.TestCase):
    def test_status_is_asked_again(self):
        sid = next(k for k, r in sorted(species.table(ROOT).items()) if r.get('sk') == 'taxon' and r.get('cons'))
        t = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, t)
        shutil.copytree(os.path.join(ROOT, 'data'), os.path.join(t, 'data'))
        import rows
        rows.Rows(t).update(sid, {'cons': None})
        self.assertFalse(species.table(t)[sid].get('cons'))
        kept = {k: r['cons'] for k, r in species.table(t).items() if (r.get('cons') or {}).get('c')}
        self.assertTrue(kept)
        asked = []
        conservation.fill(t, lambda names: asked.extend(names) or [], pause=0)
        self.assertIn(species.table(t)[sid]['latin'], asked)
        self.assertTrue(species.table(t)[sid]['cons']['none'])
        now = species.table(t)
        self.assertEqual({k: now[k].get('cons') for k in kept}, kept)   # the other rows keep theirs


if __name__ == '__main__': unittest.main()
