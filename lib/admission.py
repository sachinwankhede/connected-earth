#!/usr/bin/env python3
"""admission.py: the rules a place must meet to be shown on the main app (docs/PROMOTION.md; DATA-RULES.md P7), in one function.

`problems(place, tl_of)` returns the list of what is wrong (empty = it meets them). `tl_of(node)` is the trophic level of a node (0 resource, 1 plant, 2 and up animals): the
caller knows where it comes from (a node's own `tl`, or its species row). Used by lib/places.py (add and update), build/promote_check.py (the promotion report) and the validator,
so the three cannot drift apart. Floors and the family-level cap are in lib/contracts.json."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import contracts

NOT_FEEDING = ('sun', 'rain', 'soil', 'decomp')   # resource nodes: a link from one of these is not a feeding link


def official_list(place):
    n = (place.get('notes') or '').lower()
    return 'official' in n and 'checklist' in n


def counts(place, tl_of):
    """(species, plants, feeding links, family-level links, links with no evidence). Code `a` (general ecology, no GloBI or Wikipedia record) is no evidence: owner, 5 Dec 2026, "no data is better than bad data" (#1326)."""
    nodes = place.get('nodes') or []
    sp = [n for n in nodes if (tl_of(n) or 0) > 0]; pl = [n for n in sp if tl_of(n) == 1]
    ev = place.get('ev') or {}
    links = [r for r in place.get('raw') or [] if len(r) >= 2 and r[0] not in NOT_FEEDING and r[1] != 'decomp' and (len(r) == 2 or r[2] == 's')]
    key = lambda r: '%s>%s' % (r[0], r[1])
    fam = sum(1 for r in links if (ev.get(key(r)) or [''])[0] == 'gf')
    return len(sp), len(pl), len(links), fam, sum(1 for r in links if key(r) not in ev or (ev[key(r)] or [''])[0] == 'a')


def problems(place, tl_of):
    ns, npl, nl, fam, noev = counts(place, tl_of)
    fl = contracts.PLACE_FLOORS['official' if official_list(place) else 'other']
    why = []
    if ns < fl[0]: why.append('species %d<%d' % (ns, fl[0]))
    if npl < fl[1]: why.append('plants %d<%d' % (npl, fl[1]))
    if nl < fl[2]: why.append('links %d<%d' % (nl, fl[2]))
    if nl and fam / nl > contracts.PLACE_FAMILY_MAX: why.append('family-level links %d%%>%d%%' % (round(100 * fam / nl), round(100 * contracts.PLACE_FAMILY_MAX)))
    if noev: why.append('%d links without evidence' % noev)
    return why
