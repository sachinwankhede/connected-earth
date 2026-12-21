#!/usr/bin/env python3
"""budget.py: fail if the built pages or data grow past agreed sizes (bytes, uncompressed). Raise a limit on purpose, in this file."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMITS = {'index.html': 3_600_000, 'pilot/index.html': 4_200_000}
SPECIES_ROWS_TOTAL = 5_500_000   # 21 Dec #1921: every row with a description also carries `descFrom` {rule[, at]} (about 15 KB for 4,547 rows: 5,465,079 against the old 5,450,000); the later step that builds the template sentences at build time takes the stored text out of 2,622 rows and gives the room back, then this falls. Before: 20 Dec #1662: every taxon row also carries `tlFrom` {rule, at} (about 90 bytes a row, 4,784 rows, +0.43 MB). Before: 20 Dec #1799: 4.95 to 4.99 MB; the rows now also carry the source of the last names and the day of every conservation entry (the total was 4,950,809). 20 Dec #1852: the name link is built from the ids, not stored (rows total 4.91 MB), so the limit comes down from 5.3 MB. Before that, 19 Dec #1802 stage 4: every taxon row also carries `nameFrom` (4.9 to 5.2 MB; #1852 builds its link from the ids so the limit can come down again). Before, stage 3: each taxon row also carries `cons` (the status, or "asked, no status"; 4.6 to 4.9 MB, a move of data/species/conservation.json and conservation_asked.json into the rows, which are then removed). data/species/rows/: every species row file together (#276; it was one 4 MB file). 18 Dec #1802 stage 2: each row also carries `tax` (+1.43 MB, a move of data/species/taxonomy.json, which is retired at the end of the stage and its TAXONOMY_MAX lowered then)
TAXONOMY_MAX = 200_000   # data/species/taxonomy_review.json (#254; the matches themselves are in the species rows since #1802; not published)
DIETS_MAX = 3_000_000   # data/diets/: every consumer file together (#256; about 1.9 MB today; not published, the build joins it into the place web files)
WEB_MAX = 250_000      # one place's web file
ABOUT_MAX = 6_400_000   # api/species/: all the species files together (names, description, picture entry; each is fetched alone, when its sheet or page opens; #420 added the names and pictures: 1.9 MB)
ABOUT_ONE_MAX = 6_000   # one species description file
WEBS_TOTAL = 30_000_000       # fetched one at a time, so only the deploy size grows (25 MB to 30 MB, owner 7 Dec 2026: "Let's make it 30m"; regenerate and add-place runs keep adding nodes and links)
OUTLINE_MAX = 400_000   # one park's outline file (fetched when the park opens)
OUTLINES_TOTAL = 20_000_000
bad = 0
def size(p): return os.path.getsize(os.path.join(ROOT, p))
for p, lim in LIMITS.items():
    n = size(p); ok = n <= lim; bad += not ok
    print('%-22s %9d / %9d %s' % (p, n, lim, 'ok' if ok else 'OVER'))
rt = sum(os.path.getsize(os.path.join(dp, f)) for sub in (('data', 'species', 'rows'), ('data', 'nodes', 'rows')) for dp, _, fs in os.walk(os.path.join(ROOT, *sub)) for f in fs)
bad += rt > SPECIES_ROWS_TOTAL
print('%-22s %9d / %9d %s' % ('data/species/rows/ total', rt, SPECIES_ROWS_TOTAL, 'ok' if rt <= SPECIES_ROWS_TOTAL else 'OVER'))
tx = sum(size('data/species/' + f) for f in ('taxonomy_review.json',) if os.path.exists(os.path.join(ROOT, 'data', 'species', f)))
bad += tx > TAXONOMY_MAX
print('%-22s %9d / %9d %s' % ('species taxonomy files', tx, TAXONOMY_MAX, 'ok' if tx <= TAXONOMY_MAX else 'OVER'))
dt = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(os.path.join(ROOT, 'data', 'diets')) for f in fs)
bad += dt > DIETS_MAX
print('%-22s %9d / %9d %s' % ('data/diets/ total', dt, DIETS_MAX, 'ok' if dt <= DIETS_MAX else 'OVER'))
ws = [(f, size('api/' + f)) for f in os.listdir(os.path.join(ROOT, 'api')) if os.path.isfile(os.path.join(ROOT, 'api', f))]
tot = sum(n for _, n in ws); big = max(ws, key=lambda x: x[1])
os_ = [(f, size('data/outlines/' + f)) for f in os.listdir(os.path.join(ROOT, 'data', 'outlines'))]
obig = max(os_, key=lambda x: x[1]); otot = sum(n for _, n in os_)
ab = [size('api/species/' + f) for f in os.listdir(os.path.join(ROOT, 'api', 'species'))]
for label, n, lim in (('species descriptions (api/species/, total)', sum(ab), ABOUT_MAX), ('largest species description file', max(ab), ABOUT_ONE_MAX), ('webs total', tot, WEBS_TOTAL), ('largest web ' + big[0], big[1], WEB_MAX), ('outlines total', otot, OUTLINES_TOTAL), ('largest outline ' + obig[0], obig[1], OUTLINE_MAX)):
    ok = n <= lim; bad += not ok
    print('%-22s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
SEARCH_WORDS_MAX = 60_000     # api/search[-pilot]/w-<two letters>.json: one bucket of the word list, fetched when a query starts with those letters (#260)
SEARCH_SUGGEST_MAX = 8_000      # api/search[-pilot]/s-<two letters>.json: suggestions for one start, fetched with the word file (#413)
SEARCH_ROWS_MAX = 8_000       # api/search[-pilot]/rows-<n>.json: the ids of 256 places (#561)
SEARCH_TOTAL_MAX = 2_000_000  # one search folder, all files (only the deploy size grows)
for d in ('search', 'search-pilot'):
    fs = [(f, size('api/%s/%s' % (d, f))) for f in os.listdir(os.path.join(ROOT, 'api', d))]
    for label, n, lim in (('api/%s/ total' % d, sum(n for _, n in fs), SEARCH_TOTAL_MAX), ('api/%s/ largest w-*' % d, max(n for f, n in fs if f.startswith('w-')), SEARCH_WORDS_MAX), ('api/%s/ largest rows-*' % d, max(n for f, n in fs if f.startswith('rows-')), SEARCH_ROWS_MAX), ('api/%s/ largest s-*' % d, max(n for f, n in fs if f.startswith('s-')), SEARCH_SUGGEST_MAX)):
        ok = n <= lim; bad += not ok
        print('%-30s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
SPECIES_PLACES_ONE_MAX = 40_000       # api/species-places[-pilot]/<two letters>.json: the places of every species with those first letters, fetched when a species is selected (#253)
SPECIES_PLACES_TOTAL_MAX = 1_500_000  # one folder, all files (only the deploy size grows)
for d in ('species-places', 'species-places-pilot'):
    fs = [size('api/%s/%s' % (d, f)) for f in os.listdir(os.path.join(ROOT, 'api', d))]
    for label, n, lim in (('api/%s/ total' % d, sum(fs), SPECIES_PLACES_TOTAL_MAX), ('api/%s/ largest' % d, max(fs), SPECIES_PLACES_ONE_MAX)):
        ok = n <= lim; bad += not ok
        print('%-30s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
TIES_ONE_MAX = 250_000        # api/ties[-pilot]/<region>.json: the ties of every place of a region, fetched on the first tap in that region (the world file is the largest; #252)
TIES_TOTAL_MAX = 1_000_000    # one folder, all files (only the deploy size grows)
for d in ('ties', 'ties-pilot'):
    fs = [size('api/%s/%s' % (d, f)) for f in os.listdir(os.path.join(ROOT, 'api', d))]
    for label, n, lim in (('api/%s/ total' % d, sum(fs), TIES_TOTAL_MAX), ('api/%s/ largest' % d, max(fs), TIES_ONE_MAX)):
        ok = n <= lim; bad += not ok
        print('%-30s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
PLACES_REGION_ONE_MAX = 300_000   # one file in api/places/main|pilot/ (cards-local.json, all local places together, is the largest; item #313)
PLACES_REGION_TOTAL_MAX = 2_000_000   # all files of one folder (only the deploy size grows; a phone fetches a few of them)
for d in ('main', 'pilot'):
    fs = [(f, size('api/places/%s/%s' % (d, f))) for f in os.listdir(os.path.join(ROOT, 'api', 'places', d))]
    for label, n, lim in (('api/places/%s/ total' % d, sum(n for _, n in fs), PLACES_REGION_TOTAL_MAX), ('api/places/%s/ largest file' % d, max(n for _, n in fs), PLACES_REGION_ONE_MAX)):
        ok = n <= lim; bad += not ok
        print('%-30s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
CHUNK_MAX = 20_000   # src/chunks/species-tab.js: app code outside the first view, loaded when the Species tab opens (#422; raw bytes)
if os.path.getsize(os.path.join(ROOT, 'src', 'chunks', 'species-tab.js')) > CHUNK_MAX: bad += 1; print('src/chunks/species-tab.js is OVER', CHUNK_MAX)
if os.path.getsize(os.path.join(ROOT, 'src', 'chunks', 'pulse.js')) > CHUNK_MAX: bad += 1; print('src/chunks/pulse.js is OVER', CHUNK_MAX)   # the attention pulse (#689)
TAB_ONE_MAX = 30_000       # api/species-tab[-pilot]/: one file (top.json, groups.json or one page of 250 rows of a group), fetched when the Species tab or a group opens (#422)
TAB_TOTAL_MAX = 800_000    # the files of one folder together (only the deploy size grows; a phone fetches a few)
for d in ('species-tab', 'species-tab-pilot'):
    fs = [size('api/%s/%s' % (d, f)) for f in os.listdir(os.path.join(ROOT, 'api', d))]
    for label, n, lim in (('api/%s/ total' % d, sum(fs), TAB_TOTAL_MAX), ('api/%s/ largest' % d, max(fs), TAB_ONE_MAX)):
        ok = n <= lim; bad += not ok
        print('%-30s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
LARGE_PHOTO_ONE_MAX = 100_000   # photos/species-lg/<file>.webp: one larger (400 px) species picture (#421; the first 30 ran 5 to 47 KB, 17 KB on average; raised from 60 KB when the largest in the first 520 reached 56 KB)
LARGE_PHOTOS_MAX = 110_000_000   # photos/species-lg/ together (raised from 15 MB: the owner chose a large copy of every species picture, 12 Nov; about 4,900 at 17 to 22 KB)
MEDIUM_PHOTO_ONE_MAX = 30_000   # photos/species-md/<file>.webp: one 192 px tile picture (#669)
MEDIUM_PHOTOS_MAX = 60_000_000   # photos/species-md/ together (every species picture at about 7 to 12 KB; the owner chose all species, 12 Nov)
lgd = os.path.join(ROOT, 'photos', 'species-lg')
if os.path.isdir(lgd):
    lg = [os.path.getsize(os.path.join(lgd, f)) for f in os.listdir(lgd)]
    for label, n, lim in (('photos/species-lg/ total', sum(lg), LARGE_PHOTOS_MAX), ('photos/species-lg/ largest', max(lg or [0]), LARGE_PHOTO_ONE_MAX)):
        ok = n <= lim; bad += not ok
        print('%-30s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
PLACE_LARGE_ONE_MAX = 100_000   # photos/places-lg/<file>.webp: one larger (400 px) place picture (#727; the first 30 ran 8 to 36 KB, 19 KB on average)
PLACE_LARGE_MAX = 40_000_000   # photos/places-lg/ together (1,312 pictures at about 19 KB is about 25 MB; room for the places still to get a picture)
pld = os.path.join(ROOT, 'photos', 'places-lg')
if os.path.isdir(pld):
    pl = [os.path.getsize(os.path.join(pld, f)) for f in os.listdir(pld)]
    for label, n, lim in (('photos/places-lg/ total', sum(pl), PLACE_LARGE_MAX), ('photos/places-lg/ largest', max(pl or [0]), PLACE_LARGE_ONE_MAX)):
        ok = n <= lim; bad += not ok
        print('%-30s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
mdd = os.path.join(ROOT, 'photos', 'species-md')
if os.path.isdir(mdd):
    md = [os.path.getsize(os.path.join(mdd, f)) for f in os.listdir(mdd)]
    for label, n, lim in (('photos/species-md/ total', sum(md), MEDIUM_PHOTOS_MAX), ('photos/species-md/ largest', max(md or [0]), MEDIUM_PHOTO_ONE_MAX)):
        ok = n <= lim; bad += not ok
        print('%-30s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
NODE_PHOTO_ONE_MAX = 30_000   # photos/nodes/<file>.webp: one 192 px picture of a non-species node (#976; the 188 moved from the species tiles run 7 to 12 KB)
NODE_PHOTOS_MAX = 5_000_000   # photos/nodes/ together (about 250 concepts at 10 KB; published with the app)
nd = os.path.join(ROOT, 'photos', 'nodes')
if os.path.isdir(nd):
    nf = [os.path.getsize(os.path.join(nd, f)) for f in os.listdir(nd)]
    for label, n, lim in (('photos/nodes/ total', sum(nf), NODE_PHOTOS_MAX), ('photos/nodes/ largest', max(nf or [0]), NODE_PHOTO_ONE_MAX)):
        ok = n <= lim; bad += not ok
        print('%-30s %9d / %9d %s' % (label, n, lim, 'ok' if ok else 'OVER'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import firstview   # the first-view weight: gzip bytes of the page, map library and world places, and which outside hosts it reaches (#369)
lines, fv_bad = firstview.check()
print('\n'.join(lines)); bad += fv_bad
sys.exit(1 if bad else 0)
