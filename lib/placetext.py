#!/usr/bin/env python3
"""placetext.py: where the blurb, notes and opening tip of an auto-built place came from (#1941, #1662).

`jobs/autogen.py` writes the same blurb, opening tip and notes sentence for every place it builds. A place records that in `textFrom` {rule, at}:
  autogen-v1  the text is exactly what autogen.py writes (checked by `matches_template`), `at` is the day it was written or the day the rule was verified
  written     the text was changed by hand or by another job after autogen (a place whose notes say so); `at` optional"""
import glob, json, os, re

RULES = ('autogen-v1', 'written')
BLURB = 'Species recorded near the park, linked by recorded feeding.'
NOTES_START = 'Built automatically, not checked by a person.'
TEXT_FIELDS = ('blurb', 'tip', 'notes')


def matches_template(place):
    """True when blurb, tip and notes are the sentences jobs/autogen.py writes (a place without a tip is fine: the writer drops a tip that names a node it lacks)."""
    t = place.get('tip')
    if place.get('blurb') != BLURB or not str(place.get('notes') or '').startswith(NOTES_START): return False
    if t is None: return True
    return isinstance(t, dict) and str(t.get('title', '')).startswith('Remove ') and str(t.get('text', '')).startswith('Set ') and str(t.get('text', '')).endswith(' to -100% and see which species are affected.')


def problems(place):
    """What is wrong with the `textFrom` of one place (empty = ok). An auto-built place says `autogen-v1` or `written`; a hand-written place says `written` (with the day it was recorded)."""
    f = place.get('textFrom')
    if f is None: return []
    if not isinstance(f, dict) or set(f) - {'rule', 'at'} or f.get('rule') not in RULES: return ['textFrom must be {rule: %s [, at]}' % ' | '.join(RULES)]
    if 'at' in f and not re.match(r'^\d{4}-\d\d-\d\d$', str(f['at'])): return ['textFrom.at is not a day (YYYY-MM-DD)']
    if f['rule'] == 'autogen-v1' and not place.get('auto'): return ['textFrom autogen-v1 is only for an auto-built place']   # a hand-written place records `written` (owner 22 Dec, #2117, #2122)
    if f['rule'] == 'autogen-v1' and 'at' not in f: return ['textFrom autogen-v1 needs its day (at)']
    if f['rule'] == 'autogen-v1' and not matches_template(place): return ['textFrom says autogen-v1 but the text is not what autogen.py writes']
    return []


def counts(root):
    """(auto places with text and no textFrom, places whose textFrom is wrong)."""
    un = bad = 0
    for f in glob.glob(os.path.join(root, 'data', 'places', '*.json')):
        if os.path.basename(f) in ('links.json', 'order.json', 'species.json', 'bounds.json'): continue
        p = json.load(open(f, encoding='utf-8'))
        if not p.get('auto'): continue
        if problems(p): bad += 1
        elif p.get('textFrom') is None and any(p.get(k) for k in TEXT_FIELDS): un += 1
    return un, bad
