#!/usr/bin/env python3
"""The dashboard does not ask for a rename the name rule would refuse ("Leaf-cutter ant" while another row is "Leafcutter ant", 23 Dec)."""
import json, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import data_audit, species


class Test(unittest.TestCase):
    def test_no_unappliable_rename_is_listed(self):
        tab = species.table(ROOT); web = data_audit.web_rows(ROOT)
        for r in data_audit.audit(ROOT)[1]:
            sid = r['id']; w = web.get(sid)
            if not r['name_unchecked'] or not w or w[0] != 'change': continue
            self.assertFalse([k for k, o in tab.items() if k != sid and o.get('sk') == tab[sid].get('sk') and species.same_name(o.get('name'), w[1])], sid)


if __name__ == '__main__': unittest.main()
