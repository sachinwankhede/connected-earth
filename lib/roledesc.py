#!/usr/bin/env python3
"""roledesc.py: the sentence of a `role-v1` species description (#1921, #1662).

A species row whose `descFrom.rule` is `role-v1` stores no description. The sentence is built from what the row already holds (usual name, Latin name, trophic level) and, on a place node, the number of GBIF records near the park (`rc`, a whole number the node stores):
  Name (Latin): <role of the level>. Recorded N times near the park in GBIF.
A node with no `rc` gets the sentence without the count. The role words are the ones jobs/autogen.py wrote, so a stored sentence and a built one read the same."""
ROLE = {1: 'a plant that turns sunlight into food', 2: 'eats plants or other primary food sources', 3: 'hunts or scavenges other animals', 4: 'a top predator in this web'}

def sentence(name, latin, tl, rc=None):
    """The description for a row of rule role-v1, or None when the level has no role (it needs a level of 1 to 4)."""
    role = ROLE.get(tl)
    if not role or not name or not latin: return None
    s = '%s (%s): %s.' % (name, latin, role)
    if isinstance(rc, int) and not isinstance(rc, bool) and rc > 0: s += ' Recorded %s %s near the park in GBIF.' % (format(rc, ','), 'time' if rc == 1 else 'times')
    return s

def parse(desc):
    """(name, latin, role level, count or None) from a stored role-v1 sentence, or None when it is not exactly that template."""
    import re
    r = {v: k for k, v in ROLE.items()}
    m = re.match(r'^(.+) \((.+)\): (%s)\.(?: Recorded ([\d,]+) times? near the park in GBIF\.)?$' % '|'.join(re.escape(v) for v in ROLE.values()), desc or '')
    if not m: return None
    return m.group(1), m.group(2), r[m.group(3)], (int(m.group(4).replace(',', '')) if m.group(4) else None)
