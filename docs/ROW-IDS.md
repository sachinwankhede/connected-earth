# Row ids: a permanent uid that never follows the name (design, 16 Dec 2026, #1706)

Status: direction chosen by the owner on 16 Dec ("inclined towards opaque", #1706): opaque ids for new and existing rows, in two phases. Phase 1 is built first; phase 2 (the migration of existing ids) runs only after its dry run is reviewed.

## Why
A species row's id is today the slug of its scientific name (`canis-lupaster`). `build/validate_data.py` (#1013) and `lib/rows.py` (R12) enforce it, so a name change on Wikipedia (the wolf, now Canis anthus) cannot be applied by an edit: the id would have to change, and every record filed under the id (place nodes, journeys, diets, taxonomy, conservation, picture, audit, links) would have to move. Rule R12 already says "ids are frozen once written", so the data rules disagree with the check that enforces them.

## The decision
An id is a **uid**: an opaque string that is unique, written once and never changes, never reused, and never read for its meaning. The name, scientific name and page are fields that can change.

## What changes and what does not
1. **Phase 1: existing ids keep working while new rows get opaque ones.** Until phase 2 an old id is a valid uid (unique, written once, frozen); nothing is renamed.
   **Phase 2: the existing 5,068 ids become opaque too** (owner's direction). One scripted job, never by hand: it builds the list old id to new id, rewrites every file that holds an id (about 4,930 row files, 1,539 place and 1,539 place-input files, 9 journeys, about 2,000 diet files named by the consumer and keyed by prey, the species description, taxonomy, conservation and picture files, 238 held listings, the order files, tests and fixtures) in one pull request, keeps the old id on the row as `was` (so an old audit or ledger line stays readable and is looked up through it; the history files are not rewritten), and ships as one build so a phone has the old set or the new set, never a mix. Old shared links are not kept (owner: not a concern). The job's dry run counts every place an old id appears, and the validator runs in both directions: no old id anywhere, every new id resolves to exactly one row. It does not merge unless the counts agree.
2. **New rows get a minted uid** (`lib/species_rows.py sid_for`), no longer the slug of the name. Format: lowercase letters and digits, fixed length, file-name and URL safe, the same shape for every kind. The first two characters are a good shard key for `data/diets/` (today the shards are uneven because names are).
3. **The check that an id equals the slug of the name goes** (`build/validate_data.py` line 293 and `lib/rows.py` line 131). It is replaced by: every row has an id, ids are unique, an id never changes once written (checked against the previous main), and an id of a deleted row is never reused.
4. **Code and tests that assume id = slug(name) are fixed in the same change.** Found so far: `lib/species_rows.py sid_for`, the two checks above, and the tests `species_links`, `search_suggest`, `species_add`, `web_nodes_carry_ids`, `species_rows_carry_ids` and `diets`. Anything that looks a row up by its Latin name goes through the table (latin to id), not through a slug.
5. **The wolf** is then updated by a plain edit: id `canis-lupaster` stays, `latin` becomes Canis anthus.

## How each current data rule is handled
| Rule | What happens |
|---|---|
| R1 one page per row, R5 and R5a names | Unchanged. They are about the page and the name, which stay unique fields. The writer still refuses a page or name another row holds. |
| R11 synonyms merge | The winner keeps its id; the loser's id is retired and never reused (it stays in the audit record so old links can be explained). |
| R12 ids frozen | Reworded: the id is a minted uid, frozen. The "derives from the Latin name, with -2 on a clash" part is dropped for new rows (resource rows already use their own rule). |
| R10 and D1 to D4 (delete, move to pilot) | Unchanged. Deletion still goes through `lib/strictrows.py`; a deleted id is recorded and never handed out again, so a species added back later gets a new uid. |
| Add door identity (ADD-SPECIES) | Unchanged: the same page, then the same GBIF key, returns the existing id. Only the minting of a new id differs. |
| One writer per kind (#1214) | Only the row writer mints ids. |
| Node ids inside a place (`deer`, `monarch`) | Not touched: they are per place and already independent of the row id. |
| App links (`sp=<id>`), `api/species/<id>.json`, picture files | Still read the stored id as an opaque string; old links keep working because old ids do not change. |
| Journeys, place nodes (`sp`), diets, taxonomy, conservation, audit | They already store the id; nothing moves. |

## Two species on one Wikipedia page (R1, R11), whatever the id
The id plays no part in this: it is guarded by the page, not by the id. Today a duplicate row would also clash on its slug id (a second, accidental guard); with a minted id that guard is gone, so the page checks must be complete:
- At add and update the writer refuses a page another row holds (R1); the add door finds the row by page, then by GBIF key.
- The build fails when two rows hold one page (`PAGE_SHARED_LIMIT` 0).
- The gap is Wikipedia changing after a row was made (articles merge, titles become redirects). The dashboard refresh (`jobs/identity.py`) now also lists every Wikidata item held by more than one row (16 Dec, #1706): the first run finds one pair, `cirsium-scariosum` and `cirsium-tioganum`. A listed pair is merged through the row writer's delete with a replacement (R11), never left.

## Open points for the owner
- Format of the minted uid: 8 random base-32 characters is enough for the expected size; a longer one costs nothing but reads worse in a diff. The row's name stays in the row, so a diff stays readable.
- Whether to also keep the readable slug as a `slug` field for web addresses and file names, or leave the uid as the address. Recommendation: no extra field, the uid is the address; the name shows in the app.
- Wikidata item ids are stable for taxa but not for resource rows, and they change when items merge, so they are not used as the uid.

## Build order (one pull request each, no stopgaps)
1. Replace the two checks, `sid_for`, and the tests that assume the slug; add the "id never changes" and "no reuse" checks. Dry run on the real data: the validator passes with all 5,068 existing ids.
2. Mint uids in the row writer; add-species and the other adders get their ids from it.
3. Update the wolf and clear its dashboard flag; reword R12 and the docs (`DATA-RULES.md`, `ADD-SPECIES.md`, `ARCHITECTURE-DATA.md`).

## Phase 2: rewrite the existing ids (dry-run design, 16 Dec 2026; not run until the owner agrees)
Done first (this pull request): a merge of two rows now moves the loser's "occurs in this area" record to the row that stays (`lib/rows.py` `_carry_area`), so a merge can no longer leave a placement with no evidence.

The job, one manual workflow, one writer, one pull request:
1. **Map.** Read every row id (5,067) and give each a uid from the same minting function as new rows. Write the old-to-new list to `jobs/reports/rowids_map.json` (not data). A row keeps its old id in a `was` field, so any record from before can be traced.
2. **Rewrite, in one pass, everything that holds an id:** row files and their shard folder (first two characters of the id), each place's nodes (`sp`) and place inputs (`area`, `species`), journeys, diet files (named by the eater and keyed by the prey), species about, taxonomy, conservation and picture files, held listings, order files and the audit and ledger files that name a row. History files (the removed-rows ledger, closed pull requests) are not rewritten; the `was` field answers any question about them.
3. **Check both ways before anything is written:** every old id is found nowhere afterwards; every new id is held by exactly one row; counts before and after agree for rows, place nodes, links, diet files and evidence records; the validator, the build and the placements-with-evidence count give the same numbers as before.
4. **Dry run** prints those counts and the list of files it would change, and writes nothing. The pull request is opened only on a live run, and the owner's go-ahead is needed for that run.
5. **Failure rule:** all or nothing; any mismatch stops the run with the list of ids involved.

### What the scan found (16 Dec 2026, `jobs/rowids_scan.py`, read-only)
5,067 row ids (4,927 species and group rows, 140 resource rows). Where an id appears as a whole string:
- **Rewritten (an id slot):** each row file's `sid` and its folder (`data/species/rows/XX`, `data/nodes/rows/XX`); each diet file's `sid`, folder and prey keys (2,002 files, 24,936 prey keys); each place's node `sp` (33,768) and place-input `area` keys and `species` lists (26,767 and 26,134); held listings' node `sp` (470); the eight journeys' `species`; keys in `taxonomy`, `conservation`, `conservation_asked`, `taxonomy_manual`, `search_vocabulary` (`data/species`), in `photos/species_pictures`, `species_large`, `species_medium`, `species_missing`, `species_tried`, and in the audit files (`identity`, `rowtitles`, `rowtogenus`, `accepted`, `strictrows`).
- **Not rewritten (looks like an id, is not):** a node's own `id` (175 nodes in 126 places have an id equal to a row id, for example `miconia`), the `raw` link ends and `ev` keys and `tip.id` that name those node ids, node pictures (keyed by node id), and plain text fields that happen to equal an id (`water`). The rewrite touches only the slots in the first list, never a bare string match, so a node named like a row cannot be changed by mistake.
- **Code and tests:** 30 test files name a row id in quotes (mostly `tests/rows_test.py`); they are updated in the same pull request. `src/` names none.
The rewrite job (the next pull request) is built from this list; the scan is removed with it.

### The job and its dry run (16 Dec 2026)
`jobs/rowids_rewrite.py` (unit test `tests/jobs/rowids_rewrite_test.py`) does the rewrite; the workflow `data-rowids` runs it (dry by default; owner-merged, removed with the job when the rewrite is done). Decisions made while building it:
- **Resource rows keep their ids** (140: sunlight, water, decomposer community and similar). They are concept ids with no scientific name, code names them (`jobs/regenerate.py` adds sunlight by id), and the confusion the owner raised, an id that disagrees with the scientific name, cannot happen for them. The 4,927 species and group rows are rewritten.
- A row gets a `was` field (the old id; allowed by the row schema and by `lib/rows.py`; never read by the app).
- A place's `web` record in `data/place_inputs/` hashes each node's species id, so the job stamps it again from the rewritten place and stops if a place changed size.
- Retired ids in `data/audit/strictrows.json` (`removed`) are history and stay as written; new uids are never one of them.
Dry run on 16 Dec (real data, on a copy): 4,927 rows, 2,002 diet files moved (24,936 prey keys), 28,209 node links to species, 26,767 area records, 26,134 species-list entries, 8 journeys, the keys of the taxonomy, conservation, picture and audit files; counts before and after equal (5,067 rows, 34,238 nodes, 111,904 links, 817 evidence keys, 26,770 area records, 2,002 diet files, 24,936 prey keys); 10,271 files changed. The live run was also done in a throwaway copy: `build/validate_data.py` 0 problems, the build and the first-view budget pass, and every data and job test passes (two data tests and one node test that named an old id were made id-independent in this pull request).
