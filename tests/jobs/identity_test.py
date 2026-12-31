#!/usr/bin/env python3
"""jobs/identity.py: rows map to the item of their page, with rank and taxon name; missing pages and rows without a page say why."""
import os, sys, json
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import identity as ID
def get(url):
    if 'prop=pageprops' in url:
        return {'query': {'pages': {'1': {'title': 'Zooplankton', 'pageprops': {'wikibase_item': 'Q1'}}, '2': {'title': 'Ficus', 'pageprops': {'wikibase_item': 'Q2'}}, '3': {'title': 'Nowhere', 'missing': ''}}}}
    return {'entities': {'Q1': {'claims': {}}, 'Q2': {'claims': {'P105': [{'mainsnak': {'datavalue': {'value': {'id': 'Q34740'}}}}], 'P225': [{'mainsnak': {'datavalue': {'value': 'Ficus'}}}]}}}}
rows = [{'sid': 'a', 'wiki': 'Zooplankton', 'sk': 'group'}, {'sid': 'b', 'wiki': 'Ficus', 'sk': 'group'}, {'sid': 'c', 'wiki': 'Nowhere', 'sk': 'resource'}, {'sid': 'd', 'sk': 'taxon'}]
r = ID.decide(rows, get)
assert r['a'][:3] == ['Q1', '', ''] and r['b'][:3] == ['Q2', 'Q34740', 'Ficus'], r
assert r['c'][0] == '' and 'missing' in r['c'][4] and r['d'][4] == 'row has no page', r
old = {'w': ['Q1', 'Q2', 'Canis lupaster', 'taxon', ''], 'x': ['Q3', 'Q2', 'Ficus', 'taxon', ''], 'y': ['Q4', '', '', 'group', '']}
new = {'w': ['Q9', 'Q2', 'Canis anthus', 'taxon', ''], 'x': ['Q3', 'Q2', 'Ficus', 'taxon', ''], 'y': ['Q4', '', '', 'group', ''], 'z': ['Q5', 'Q2', 'Bos', 'taxon', '']}
assert ID.taxon_changes(old, new) == {'w': ['Canis lupaster', 'Canis anthus']}, ID.taxon_changes(old, new)
assert ID.taxon_changes(None, new) == {}
assert ID.shared_items({'a': ['Q1', '', 'X', 'taxon', ''], 'b': ['Q1', '', 'X', 'taxon', ''], 'c': ['Q2', '', 'Y', 'taxon', ''], 'd': ['', '', '', 'taxon', 'no page'], 'e': ['', '', '', 'taxon', 'no page']}) == {'Q1': ['a', 'b']}
# GBIF names (#1760): an accepted usage answers for itself, a synonym answers with its accepted usage, an unanswered key keeps its old answer, the clock stops the run
G = {'https://api.gbif.org/v1/species/1': {'key': 1, 'canonicalName': 'Canis lupus', 'taxonomicStatus': 'ACCEPTED'},
     'https://api.gbif.org/v1/species/2': {'key': 2, 'canonicalName': 'Canis anthus', 'taxonomicStatus': 'SYNONYM', 'acceptedKey': 3},
     'https://api.gbif.org/v1/species/3': {'key': 3, 'canonicalName': 'Canis lupaster', 'taxonomicStatus': 'ACCEPTED'}}
def gget(url):
    if url not in G: raise RuntimeError('no answer')
    return G[url]
n = ID.gbif_names({'a': 1, 'b': 2, 'c': 9}, gget, old={'c': ['Old name', 'ACCEPTED', 9]})
assert n['a'] == ['Canis lupus', 'ACCEPTED', 1] and n['b'] == ['Canis lupaster', 'SYNONYM', 3] and n['c'] == ['Old name', 'ACCEPTED', 9], n
ticks = iter(range(0, 100, 10))
assert list(ID.gbif_names({'a': 1, 'b': 2}, gget, seconds=15, clock=lambda: next(ticks))) == ['a']   # the second row is not asked once 15 s are gone
rows = [{'sid': 'a', 'sk': 'taxon', 'latin': 'Canis lupus'}, {'sid': 'b', 'sk': 'taxon', 'latin': 'Canis anthus'}, {'sid': 'g', 'sk': 'group', 'latin': 'Termitoidae'}, {'sid': 'h', 'sk': 'taxon', 'latin': 'Helianthus \u00d7 laetiflorus'}]
assert ID.gbif_changes(rows, dict(n, h=['Helianthus laetiflorus', 'ACCEPTED', 5])) == {'b': ['Canis anthus', 'Canis lupaster', 'SYNONYM']}
assert ID.to_json({}, {}, '2026-12-17')['rows'] == {} and 'gbif' not in ID.to_json({}, {}, '2026-12-17') and ID.to_json({}, {}, '2026-12-17', n)['gbif'] == n
rows2 = [{'sid': 'a', 'sk': 'taxon', 'latin': 'Canis anthus'}, {'sid': 'b', 'sk': 'taxon', 'latin': 'Felis x'}, {'sid': 'c', 'sk': 'taxon', 'latin': 'Ursus arctos'}, {'sid': 'd', 'sk': 'taxon', 'latin': 'Ursus arctos lasiotus'}, {'sid': 'e', 'sk': 'taxon', 'latin': 'Lynx a'}, {'sid': 'f', 'sk': 'taxon', 'latin': 'Lynx b'}]
ch = {'a': ['Canis anthus', 'Canis lupaster', 'SYNONYM'], 'b': ['Felis x', 'Felis x y', 'ACCEPTED'], 'c': ['Ursus arctos', 'Ursus a', 'ACCEPTED'], 'e': ['Lynx a', 'Lynx b', 'SYNONYM'], 'f': ['Lynx b', 'Lynx c', 'SYNONYM']}
lines, skipped = ID.rename_lines(rows2, ch, cap=2)
assert lines == [{'sid': 'a', 'set': {'latin': 'Canis lupaster'}}, {'sid': 'a', 'retaxonomy': True}, {'sid': 'c', 'set': {'latin': 'Ursus a'}}, {'sid': 'c', 'retaxonomy': True}], lines
assert [(x[0], x[3]) for x in skipped] == [('b', 'another rank'), ('e', 'folded into another row, kept'), ('f', 'over the cap, next run')], skipped
import tempfile, os
_d = tempfile.mkdtemp(); _a = os.path.join(_d, 'id.json'); _o = os.path.join(_d, 'out.json')
json.dump({'rows': {}, 'gbif': {}}, open(_a, 'w'))
assert ID.renames_from_file('.', _a, _o) == 0 and json.load(open(_o)) == []   # no answers, nothing to apply
rows4 = [{'sid': 'p', 'sk': 'taxon', 'latin': 'Lama guanicoe'}, {'sid': 'q', 'sk': 'taxon', 'latin': 'Dendrohyrax validus'}, {'sid': 'r', 'sk': 'taxon', 'latin': 'Dendrohyrax arboreus'}, {'sid': 's', 'sk': 'taxon', 'latin': 'Munida gregaria'}]
l4, s4 = ID.rename_lines(rows4, {'p': ['Lama guanicoe', 'Lama glama guanicoe', 'SYNONYM'], 'q': ['Dendrohyrax validus', 'Dendrohyrax arboreus', 'SYNONYM'], 's': ['Munida gregaria', 'Grimothea', 'ACCEPTED']})
assert [x['sid'] for x in l4 if 'set' in x] == ['p'] and [(x[0], x[3]) for x in s4] == [('q', 'folded into another row, kept'), ('s', 'another rank')], (l4, s4)   # #1775
l5, s5 = ID.rename_lines([{'sid': 'm', 'sk': 'taxon', 'latin': 'Otocolobus manul'}, {'sid': 'k', 'sk': 'taxon', 'latin': 'Crocodylus johnstoni'}], {'m': ['Otocolobus manul', 'Felis manul', 'SYNONYM'], 'k': ['Crocodylus johnstoni', 'Crocodylus johnsoni', 'HOMOTYPIC_SYNONYM']}, wikidata={'m': 'Otocolobus manul', 'k': 'Crocodylus johnsoni'})
assert [x['sid'] for x in l5 if 'set' in x] == ['k'] and [(x[0], x[3]) for x in s5] == [('m', 'Wikidata still uses the old name')], (l5, s5)
print('identity ok')
