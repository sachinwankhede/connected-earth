#!/usr/bin/env python3
"""jobs/sourcedates.py: an undated source entry gets the day and revision it was read (Wikipedia) or `unknown` (nobody recorded it); a dated one is left alone."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import sourcedates as S

asked = []
def get(url):
    asked.append(url)
    if 'Silent' in url: return None   # Wikipedia gave no answer at all
    return {'query': {'pages': {'1': {'revisions': [{'revid': 777}]}}}} if 'Alpha' in url else {'query': {'pages': {'2': {'missing': ''}}}}

src = [{'title': 'Wikipedia: Alpha Park', 'url': 'https://en.wikipedia.org/wiki/Alpha_Park'},
       {'title': 'GBIF: species occurrence records', 'url': 'https://www.gbif.org/'},
       {'title': 'Old', 'url': 'https://example.org/', 'at': '2026-01-02'},
       {'title': 'Gone', 'url': 'https://en.wikipedia.org/wiki/Gone_Page'},
       {'title': 'Silent', 'url': 'https://en.wikipedia.org/wiki/Silent_Page'}]
new, n = S.dated(src, get, '2026-12-20')
assert new[0]['at'] == '2026-12-20' and new[0]['rev'] == 777
assert new[1]['at'] == 'unknown' and 'rev' not in new[1]
assert new[2] == src[2]                      # a dated entry stays as it is
assert new[3]['at'] == 'unknown' and 'rev' not in new[3]   # #1935: Wikipedia says the page does not exist: `unknown`, never left blank
assert 'at' not in new[4] and n == 3         # Wikipedia gave no answer at all: left blank for the next run, not guessed
new2, n2 = S.dated(new, get, '2026-12-21'); assert n2 == 0 and new2 == new   # a second run changes nothing: the dated stay, the silent page is asked again and stays blank
d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'places'))
for pid, s in (('a', src[:2]), ('b', [{'title': 'x', 'url': 'https://example.org/', 'at': '2026-01-02'}])):
    json.dump({'id': pid, 'name': pid, 'nodes': [], 'sources': s}, open(os.path.join(d, 'data', 'places', pid + '.json'), 'w'))
lines, cnt = S.decide(d, get, '2026-12-20', 10)
assert [x['id'] for x in lines] == ['a'] and cnt['wikipedia'] == 1 and cnt['unknown'] == 1, (lines, cnt)
assert S.decide(d, get, '2026-12-20', 0)[0] == []   # the cap
for pid in ('c', 'd', 'e'): json.dump({'id': pid, 'name': pid, 'nodes': [], 'sources': src[:2]}, open(os.path.join(d, 'data', 'places', pid + '.json'), 'w'))
lines, cnt = S.decide(d, get, '2026-12-20', 10, max_bytes=1)   # the size cap stops the batch after the first place that passes it
assert len(lines) == 1, lines
# #2146: an `unknown` official page is read again; it gets today only when the page answers; Wikipedia and the GBIF/GloBI pages are not touched
off = [{'title': 'UNESCO World Heritage', 'url': 'https://whc.unesco.org/en/list/159/', 'at': 'unknown'},
       {'title': 'Down', 'url': 'https://down.example/', 'at': 'unknown'},
       {'title': 'GBIF: species occurrence records', 'url': 'https://www.gbif.org/', 'at': 'unknown'},
       {'title': 'Wikipedia: Gone', 'url': 'https://en.wikipedia.org/wiki/Gone_Page', 'at': 'unknown'},
       {'title': 'Old', 'url': 'https://whc.unesco.org/en/list/1/', 'at': '2026-01-02'}]
new3, n3 = S.reread(off, lambda u: 'down' not in u, '2026-12-23')
assert n3 == 1 and new3[0]['at'] == '2026-12-23' and new3[1]['at'] == 'unknown' and new3[2]['at'] == 'unknown' and new3[3]['at'] == 'unknown' and new3[4]['at'] == '2026-01-02'
json.dump({'id': 'u', 'name': 'u', 'nodes': [], 'sources': off}, open(os.path.join(d, 'data', 'places', 'u.json'), 'w'))
lines, cnt = S.decide(d, get, '2026-12-23', 10, page=lambda u: 'down' not in u)
assert [x for x in lines if x['id'] == 'u'] and cnt['reread'] == 1, cnt
print('OK')
