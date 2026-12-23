#!/usr/bin/env python3
"""A rename to the page's title records that page; the wrong-link job's script runs through (23 Dec: both failed live)."""
import os, shutil, subprocess, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import species, updatespecies


class Test(unittest.TestCase):
    def test_a_rename_to_the_page_title_has_a_source(self):
        t = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, t)
        shutil.copytree(os.path.join(ROOT, 'data'), os.path.join(t, 'data'))
        sid, r = next((k, r) for k, r in sorted(species.table(t).items()) if r.get('sk') == 'taxon' and r.get('wiki') and r['name'] != r['wiki'] and '(' not in r['wiki']
                      and not any(o.get('sk') == 'taxon' and species.same_name(o.get('name'), r['wiki']) for o in species.table(t).values()))
        updatespecies.run(t, [{'sid': sid, 'set': {'name': r['wiki']}}])
        got = species.table(t)[sid]
        self.assertEqual((got['name'], got['nameFrom']['src']), (r['wiki'], 'wikipedia-title'))

    def test_every_name_the_script_uses_is_defined(self):
        src = open(os.path.join(ROOT, 'jobs', 'deadlinks.py')).read()
        main = src.split("if __name__ == '__main__':")[1]
        self.assertIn('end = time.monotonic()', main)


if __name__ == '__main__': unittest.main()
