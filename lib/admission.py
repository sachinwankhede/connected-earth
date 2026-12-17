#!/usr/bin/env python3
"""admission.py: the rules a place must meet to be shown on the main app (docs/PROMOTION.md; DATA-RULES.md P7), in one function.

`problems(place, tl_of)` returns the list of what is wrong (empty = it meets them). `tl_of(node)` is the trophic level of a node (0 resource, 1 plant, 2 and up animals): the
caller knows where it comes from (a node's own `tl`, or its species row). Used by lib/places.py (add and update), build/promote_check.py (the promotion report) and the validator,
so the three cannot drift apart. Floors are in lib/contracts.json."""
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


def implausible_link(eaten, eater):
    """Why a link joining these two species (taxonomy rows) cannot be right, or None (#1410, owner 9 Dec: bad data is never allowed): a whale, dolphin or porpoise (order Cetacea) does not eat a land plant. Sirenians are left out: they graze seagrass and mangrove. Narrow on purpose: it fires only where the taxonomy settles it."""
    if (eater or {}).get('order') == 'Odonata' and (eaten or {}).get('kingdom') == 'Plantae': return 'a dragonfly or damselfly does not eat a plant'   # #1628
    if (eater or {}).get('order') == 'Cetacea' and (eaten or {}).get('kingdom') == 'Plantae': return 'a cetacean does not eat a plant'
    return None


def bad(place, tl_of):
    """BAD data: wrong or unsupported, never allowed in main or in pilot (owner 8 Dec 2026): a feeding link with no record behind it."""
    noev = counts(place, tl_of)[4]
    return ['%d links without evidence' % noev] if noev else []


def pictured(place, root):
    """True when the place has a stored picture (photos/places/places.json, keyed by place id or, in the old shape, by its Wikipedia title); owner 11 Dec 2026 (#1524): the plain icon no longer counts for main."""
    import json
    try: man = json.load(open(os.path.join(root, 'photos', 'places', 'places.json')))
    except (OSError, ValueError): return False
    return place.get('id') in man or (place.get('imgwiki') or '\0') in man


def unevidenced(place, root, tab, extra=()):
    """How many species of the place have no evidence that they occur in its area (a GBIF record or a Wikipedia address, `place_inputs._evidence_ok`); `extra` names species being added in this very change, whose evidence is written with it.
    A genus row with no record is one of these (owner 13 Dec: a genus is replaced by the real species GBIF records there). `tab` is the species-row table by id."""
    import place_inputs
    have = place_inputs.area_of(root, place.get('id') or '')
    return sum(1 for s in place_inputs.species_of(place, tab) if s not in extra and not place_inputs._evidence_ok(have.get(s)))


def missing(place, tl_of, has_picture=None, unevidenced=None):
    """MISSING data: the place is not finished. Allowed in pilot, required for main (owner 8 Dec 2026): the floors for species, plants and links, and (owner 11 Dec 2026, #1524) a stored picture.
    `has_picture` is None when the caller does not know (no check), else True or False. `unevidenced` is the number of species with no area record (owner 17 Dec: a main place has one for every species), None when the caller does not know."""
    ns, npl, nl = counts(place, tl_of)[:3]
    fl = contracts.PLACE_FLOORS['official' if official_list(place) else 'other']
    why = []
    if ns < fl[0]: why.append('species %d<%d' % (ns, fl[0]))
    if npl < fl[1]: why.append('plants %d<%d' % (npl, fl[1]))
    if nl < fl[2]: why.append('links %d<%d' % (nl, fl[2]))
    if has_picture is False: why.append('no stored picture')
    if unevidenced: why.append('%d species without area evidence' % unevidenced)
    return why


def problems(place, tl_of, pilot=False, has_picture=None, unevidenced=None):
    """What is wrong with a place: a pilot place only has to be free of bad data; a main place also has to have no missing data."""
    return missing(place, tl_of, has_picture, unevidenced) + bad(place, tl_of) if not pilot else bad(place, tl_of)
