#!/usr/bin/env python3
"""The rules that jobs, validators and tests share, in one place (docs/DATA-PLAN.md step 2).

The numbers live in lib/contracts.json so the Node tests can read them too. Before this, the retry windows were written in photo_registry (180 days) and in each acquire job (90 days), the story limits in the story writer, the place check in build/validate.py and a Node test, and a status list in the code and again in the schema.
"""
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, 'contracts.json'), encoding='utf-8') as _f:
    _C = json.load(_f)

PERMANENT_STATUSES = frozenset(_C['photoPermanentStatuses'])   # a picture that will not appear: kept as a miss for PERMANENT_RETRY_DAYS
PERMANENT_RETRY_DAYS = _C['permanentRetryDays']
TRANSIENT_RETRY_MAX_HOURS = _C['transientRetryMaxHours']   # a failure that may pass (network, quota): tried again after 2^attempts hours, at most this many
SOURCE_RETRY_DAYS = _C['sourceRetryDays']   # a source that found nothing for a place or species is tried again this long after its date

INPUT_MOVE_KM = _C['inputMoveKm']   # a place that moved less than this since a miss was recorded is the same place for it; more, and the miss is stale (#887 step 5)

STORY_WORDS = _C['story']['words']; STORY_CHARS = tuple(_C['story']['chars'])
WHY_WORDS = _C['matters']['words']; WHY_CHARS = tuple(_C['matters']['chars'])

LEDGER_HOLD_DAYS = _C['ledgerHoldDays']   # a refused candidate (species, place or journey) is tried again this long after its date (docs/ADD-SPECIES.md, the refusal ledger)
SPECIES_REQUIRED = {k: tuple(v) for k, v in _C['species']['required'].items()}   # per kind of row (taxon, group, resource): the steps that must be found before the row is added
SPECIES_OPTIONAL = tuple(_C['species']['optional'])   # run and recorded, never a reason to refuse

PLACE_REQUIRED = tuple(_C['place']['required'])   # the steps a place needs before it is added (identity always runs first; docs/ADD-PLACE.md)
PLACE_PILOT_MIN_NODES = _C['place']['pilotMinNodes']; PLACE_PILOT_MIN_SPECIES = _C['place']['pilotMinSpecies']   # a pilot place may be unfinished (owner 9 Dec: missing data is allowed in pilot), but it must still be a food web: an abiotic and a decomposer node and at least one plant and one animal
PLACE_MIN_NODES = _C['place']['minNodes']   # a food web smaller than this is refused: `web`
PLACE_FLOORS = {k: (v['species'], v['plants'], v['links']) for k, v in _C['place']['floors'].items()}   # (species, plants, links) a place needs, with an official list (`official`) or without (`other`) (docs/PROMOTION.md, DATA-RULES P7)
PLACE_SAME_NAME_KM = _C['place']['sameNameKm']; PLACE_NEAR_KM = _C['place']['nearKm']   # duplicate distances (lib/places.py identify)

OBLIGATE_FAMILIES = frozenset(_C['obligateScavengers']['families']); OBLIGATE_GENERA = frozenset(_C['obligateScavengers']['genera'])   # D6: a consumer that lives on carrion only scavenges


def obligate_scavenger(tx):
    """True for a taxonomy entry (data/species/taxonomy.json) of an obligate scavenger: its family or genus is in lib/contracts.json obligateScavengers."""
    if not isinstance(tx, dict): return False
    genus = (tx.get('gname') or '').split(' ')[0]
    return tx.get('family') in OBLIGATE_FAMILIES or genus in OBLIGATE_GENERA
