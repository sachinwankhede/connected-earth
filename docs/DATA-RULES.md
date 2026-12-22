# Data rules: one list, each rule enforced where the data is made (26 Nov 2026)

Part of #1061, #1023 and #1211. Written after the bad-data cleanup of 22 to 26 Nov (#1142, #1038, #1138, #1183). The cleanup took many rounds because each rule was found by looking at the result, fixed once, and not written down where a check could hold it. This page lists every rule we hold or have decided, says where it is enforced today and where it is not, and sets one plan to close every gap together. Read with `docs/NODE-NAMES.md` (names), `docs/NODE-IDENTITY.md` (what a node is) and `docs/CREATION-PATHS.md` (how things are created).

**Enforcement levels.** `gate` = fails the pull request check (`build/validate.py`, `build/validate_data.py`, `lib/photo_registry.py validate`, tests). `audit` = found only by an audit job that someone dispatches (`data/audit/*.json`, the data dashboard). `none` = nothing checks it. Only `gate` counts as enforced. **Principle: a rule is closed only when a bad write is refused at the door (the one writer) and a bad edit fails `gate`. The audit is a drift detector for what Wikipedia changes after we wrote the row, never the main defence.**

## 1. Rows (the master list: taxon, group, resource)

| # | Rule | Source | Enforced now | Gap |
|---|---|---|---|---|
| R1 | A row maps to one Wikipedia page, and a page maps to one row per kind. | owner 18 Nov | writer refuses it at add and update (`lib/rows.py`); gate (`PAGE_SHARED_LIMIT` 0, 30 Nov); audit (shared_page flag) | |
| R2 | A row exists only if its page is a separate article (not a redirect, disambiguation, section or missing page). | owner 18 Nov | audit | Nothing refuses it at creation. |
| R3 | The page must be about the row: a species row on that taxon's page; a resource row on the concept (Stream, Tide), not on a named place or another kind of thing (Limpopo River for "Rivers", Oxisol for "Poor acidic soils"). A named feature may have its own row only when the row is named for it. | owner 18 and 24 Nov; reading confirmed 26 Nov: refuse a resource row only when its name and page disagree ("Rivers" on Limpopo River); "Upper Sûre Lake" on Upper Sûre Lake stays | audit (partly) | The "page is about the name" check is by hand today. |
| R3a | A resource is a concept any place can use, so its row is the generic one (Lake, River, Soil). A specific thing (Lake Issyk-Kul, Platte River) may have a row of its own only when ALL hold: it has its own Wikipedia article; that article is not a place's own article (I4); the row name is the article title with no added wording (R5); it is a distinct physical thing and not a wording (a variant such as "Forest soil and litter" has no article and is R6); it arrives complete (R8). A place's own wording of a generic resource is kept on the node (`desc`, N2), never in a row of its own. A generic name on a specific page ("Lake water" on Lake Titicaca) is wrong: merge the row into the generic one. | owner 30 Nov | writer (R1, R5, I4 at add and update); the rest by review and the audit | Whether a page is "a distinct physical thing" is a judgement, not a check. |
| R4 | A species row's page is not a genus, family or other higher rank, and a genus row is not on a species page (sorghum). | owner 24 and 26 Nov | audit | Species-on-genus is not flagged (#1211); the `repoint` status proposes the opposite. |
| R5 | Name: the row name is the Wikipedia article title (brackets dropped); a genus row takes the common name if Wikipedia has one, else the Latin genus name; a common-name page keeps the common name. | owner 22 and 26 Nov, `docs/NODE-NAMES.md` | audit (needs the web) | Not checked at creation. |
| R5a | Redirects and spelling: the row name is the final article title after redirects; an accent or gray/grey is the same name (no rename); a name another row already has is never taken. | owner 26 Nov | writer (add and update refuse a name another row of the kind holds; an accent or gray/grey is the same name); audit and `jobs/namefix.py --titles` | Not yet a `gate` error for a row written by hand. |
| R4a | A group row named "<Genus> spp." on that genus's page is a genus row (built: `rowtogenus.py --groups`); a group named for a clade whose page is that clade stays; a group and a taxon row on one item are merged (R11). A taxon row may become a group row and back (owner 17 Dec, #1600: Termite is an order and Bamboo a subfamily, not species); the group rules then run on the new kind (R9 Latin name and no cat, R5a name unique among groups, R1 and I3 the page), and the row leaves the taxonomy files, which hold taxon rows only. | owner 26 Nov | audit (identity check) and `jobs/rowtogenus.py --groups` | Four groups converted (Alouatta, Comephorus, Dasyprocta, Sebastes), Halimeda merged; Geospiza, Jaculus and Gymnothorax groups accepted in `accepted.json`. |
| R5b | A one-word genus row on a Latin Wikipedia title keeps its Latin genus name, converted or not; a Wikidata common name is not evidence. A species row named only for its genus (Baptisia, Phacelia) takes the Latin species name. | owner 26 Nov | audit (`jobs/rowtitles.py`) | Not checked at creation. |
| R5c | Accepted rows: a wrong-page row whose page is the same species under another scientific name (a synonym) stays and is not listed; role-based groups and groups wider than one taxon are accepted by design. The list is `data/audit/accepted.json`; each entry has a reason. | owner 26 Nov | status page reads it | Five wrong-page rows whose page is another species were removed (herpestes-javanicus, muntiacus-muntjak, trichoglossus-haematodus, lepus-victoriae, sesuvium-revolutifolium); three whose page is the species' own subspecies are accepted. |
| R5d | A species row with a Latin name and no English common name on Wikipedia or Wikidata keeps its Latin name; the web check does not list it. | owner 29 Nov | audit (`jobs/rowtitles.py`) | Not checked at creation. |
| R5e | A species row whose page is the species' own page keeps a wider or regional common name (Lugworm, Soldier Beetle) when no other row holds that name; it is listed in `data/audit/accepted.json` with the reason. A species row on its genus page is a wrong page, and the name check never proposes a genus page for a species row (#1211). Only a WIDER taxon qualifies (a family or genus: Soldier beetle, Lugworm). A name that is the article of a sister species (Green-winged teal on the Eurasian teal, Yellow-lipped sea krait on the New Caledonian one) belongs to another species: the row is renamed to its own page and is bad data (status `wrongname`), whether or not a licensed picture exists for the other species (owner 30 Nov, #1061). | owner 29 and 30 Nov | status page reads it | |
| R6 | No row is created for a spelling, a regional name or a wording of an existing species; no row is created only to hold text. | owner 17 Nov | none | |
| R7 | Subspecies, breeds and populations may have a row of their own if they have a separate article and a licensed picture; the description says what it is a form of. | owner 18 Nov | none | |
| R8 | A new row arrives complete: picture, summary, taxonomy entry. A missing licensed picture means no row, and the node uses the nearest existing row. A conservation status is optional. | owner 18 Nov | writer (a summary is required) and `data-addspecies` (picture, taxonomy) | `build/species.py pack` can still create a bare row until it asks the species process (#1214). |
| R9 | A row is of one kind: resource rows live in `data/nodes/rows/` with `cat` abiotic or decomp; species and group rows in `data/species/rows/`. | #976 | gate | |
| R10 | A row a place uses is not deleted; a row no place uses moves to pilot (`stage: pilot`, owner 12 Dec, #1443), not deleted: only a row with bad data (wrong rank, duplicate, wrong page, no summary) is deleted. | owner 24 Nov | writer (a delete of a used row is refused; an unused row is removed); gate (`UNUSED_ROW_LIMIT` 0, 30 Nov; a row just added by data-addspecies may wait 14 days for a place); audit (no_node) | **Pilot rows (owner 12 Dec, #1443):** a species row with `stage: pilot` may be used by no place and may have no picture (`data-addspecies` candidate `{"pilot": true}`); the gate skips it for R10, and a main place may not use one (`pilot_row_errors`, `lib/places.py`). |
| R11 | A synonym is not kept as a second row: two rows on one Wikidata item are merged into one (Dalibarda into Rubus). Wikipedia merges articles after the fact, so this is re-checked. | owner 23 Nov | audit | The re-check has no schedule. |
| R12 | A row id is a uid: 8 characters minted by the row writer, never derived from a name, frozen once written, unique, and never reused after the row is removed. Ids written before 16 Dec 2026 (the slug of the Latin name) stay valid until the migration of #1706 (docs/ROW-IDS.md) rewrites them. | #276, owner 16 Dec (#1706) | writer (an id never changes; a new id is minted; a removed id is not handed out again); gate (unique ids) | The existing ids are not yet opaque (phase 2 of #1706). |

## 2. Nodes (a box in one place's food web)

| # | Rule | Source | Enforced now | Gap |
|---|---|---|---|---|
| N1 | A node names its row by `sp`; it keeps no `name` or `wiki` of its own. | owner 18 Nov | gate (limits are 0) | |
| N2 | A node keeps its own `desc` when the place needs a different text; the row text is shared. | #1038 | none needed | |
| N3 | Every node is linked to at least one other node. | validator | gate | |
| N4 | Node ids and names are unique inside a place. | validator | gate | |
| N5 | Resource nodes: a place has at least one abiotic and one decomposer node. | #1138, owner 24 Nov | gate | |
| N6 | A node picture entry exists only for a concept some node shows. | #1183 | gate (limit 1, 1 Dec) | An orphan count over the limit fails `gate`; the limit can only go down. 1 today (`lake-titicaca`). |
| N7 | A main place has the four base nodes: sunlight, rainfall, soil (the generic one or a more specific soil) and the decomposer community. They are structure, not a claim about the place, so they need no source; regenerate adds a missing one (`id:base`). | #1544, owner 12 Dec | gate (limit 0, 22 Dec) | |

## 3. Places

| # | Rule | Source | Enforced now | Gap |
|---|---|---|---|---|
| P1 | 10 to 34 species nodes. | validator | gate | |
| P2 | File name = id; id is lowercase letters and digits; country and state are ids from `geo.json`. | validator | gate | Id format is a gate error since 1 Dec (the name-clash half is the place writer's identity step). |
| P3 | 1 to 8 sources with title and https URL; a story is required when `matters` is set; tier and side are valid. | validator | gate | |
| P4 | The food web matches its stamped record (`place_inputs`). | validator | gate | |
| P5 | No place twice under two ids (sdponca and neponca). | DATA-PLAN lesson 6 | gate (a ratchet, `PLACE_DUPLICATE_LIMIT` = 6 pairs today; may be lowered, never raised) and the place writer refuses a new duplicate | The six old pairs stay until each is merged or retired. |
| P6 | A place is created complete (outline, picture or a recorded reason, a story with its provenance record) behind admission rules. | owner 18 Nov, 2 Dec | `jobs/addplace.py` refuses a place unless every step is found; a story enters only through `jobs/addplace.py` or `jobs/story_batch.py`, which record `{at, writer, judge}` in `data/place_inputs/<id>.json` (no research text or hash is kept, owner 2 Dec); gate (a ratchet, `STORY_RECORD_LIMIT` = 342 in `lib/place_inputs.py`) fails a story with no record once the count rises | 342 stories from before the pipeline have no record (a warning); the count comes down only by recording them (#1301). |
| P7 | Bad data is never allowed in any place, pilot included; missing data is allowed in pilot and required for main (`docs/PROMOTION.md`; owner 8 Dec 2026). Main places have at least 8 species, 3 plants and 10 links with an official list (12, 3 and 15 without), and a source behind every feeding link (a GloBI record, or a Wikipedia sentence naming the prey, code `w`; code `a` is no source). | owner Oct 2026 (promotion), 3 Dec (one rule for add, update and promotion) | one function, `lib/admission.py`, read by `lib/places.py` (an add is refused with reason `admission` and written to the ledger; an update is refused if it adds a problem the place did not have, so a place that falls short may still be edited), by `build/promote_check.py` (the pilot report) and by the validator; gate (a ratchet, `PLACE_ADMISSION_LIMIT` = 176 in `build/validate_data.py`) fails a rise in main places that miss it. The numbers are in `lib/contracts.json` (`place.floors`). | 308 of 1,271 main places miss it (3 Dec): 227 hand-built world places fail the plants floor (a floor written for state parks), the rest are short of species or links, over the family cap, or have links with no record. The count comes down by fixing them or by changing a rule with the owner. Pilot places are not counted; promotion is where they are held to it. Rule 2 (a record behind every link) also has its own limit of 0 places in `build/validate_data.py` (`PLACE_UNSOURCED_LIMIT`), so it holds even while the combined limit still allows other places to fall short (6 Dec 2026). |

## 4. Journeys

| # | Rule | Source | Enforced now | Gap |
|---|---|---|---|---|
| J1 | A journey names species by id, and its ends are real nodes of real places. | `CREATION-PATHS.md` | partly (gate for stops, none for the end node) | |
| J2 | A row or place a journey ends at is never removed by a cleanup; it is kept and listed. | #1061 | removal tool | |

## 5. Pictures, credits and names of authors

| # | Rule | Source | Enforced now | Gap |
|---|---|---|---|---|
| X1 | Licences: Wikimedia CC0, CC BY, CC BY-SA, public domain; GBIF CC0 and CC BY with a named author. | #421 | gate (`photo_registry.py validate`) | |
| X2 | Every picture has a named author; "Unknown author" is a licence doubt for the owner. | #421 | gate / dashboard | |
| X3 | Picture files and lists agree (the job that writes a file writes its list entry). | owner 14 Nov, #727 | gate | |
| X4 | A picture is looked up by the article, and a resource row with no usable picture shows its icon. | #976 | build | |

## 6. Removing data (every removal goes through one path)

| # | Rule | Source | Enforced now | Gap |
|---|---|---|---|---|
| D1 | No data is better than bad data: a row that fails R1 to R5 is removed, not patched, with everything that depends on it. | owner 23 Nov | by hand | |
| D2 | A removal keeps every place valid after it: 10 species, every node linked, an abiotic and a decomposer node, the journey ends. A node left without links is kept and relinked, never silently dropped (the palm, welwitschia and fire nodes were lost to this). | #1142 | writer (`Rows.delete` goes through `strictrows.apply`) and its test; `tests/jobs/rows_writes_test.py` fails when another file writes a row | `build/species.py pack` and `rowtogenus.apply` are the two known exceptions. |
| D3 | A removal also removes the row's diet records, taxonomy, conservation and picture entries, its audit entries and its node pictures. | #1061 | `validate_data` fails on leftovers | The orphan node picture cleanup is a separate job. |
| D4 | A removal is recorded in `data/audit/strictrows.json` with its reason. | #1061 | gate | |
| D6 | A link whose consumer is an obligate scavenger (family Cathartidae; genera Gyps, Aegypius, Necrosyrtes, Gypaetus, Torgos, Trigonoceps, Sarcogyps; `lib/contracts.json`) is scavenged (`s`), never eaten. Facultative scavengers (bears, wolves, foxes, corvids) are never changed. | owner 1 Dec (#1270) | add and update place (`lib/places.py` refuses); gate (`OBLIGATE_EATEN_LIMIT` = 0, can only go down); dashboard row | |

## 7. Process (how data and code are changed)

| # | Rule | Source | Enforced now | Gap |
|---|---|---|---|---|
| Q1 | Data by jobs and pull requests; agents do not hand-edit data folders. | CLAUDE.md | convention | |
| Q2 | Run `build/validate.py` with the place files, as CI does; with no arguments it checks nothing. | 26 Nov | gate (1 Dec) | No arguments checks every place file; no place files at all fails. |
| Q3 | A test does not depend on a real limit or on real data (fixtures, or it sets its own limits). | CLAUDE.md rule 9 | convention | |
| Q4 | A test that stubs with `page.route` blocks the service worker. | #1078 | convention | Audit the other stubbing tests. |
| Q5 | Combine related changes in one pull request when they use the same checks. | owner 26 Nov | convention | |
| Q6 | A pull request's audit and `STATE.md` edits conflict when two are open; merge main before the last push. | 26 Nov | none | Keep audit changes out of feature branches. |
| Q7 | After a merge, read the `deploy` result. | CLAUDE.md | convention | |

## 8. What to build, once

Instead of fixing rule by rule, build these together so each rule above is closed at the writer and at `gate`.

1. **One row writer** (`lib/rows.py`, built 30 Nov; three operations: **add**, **update**, **delete**, a merge being a delete with a replacement): the only code that creates, renames, repoints, merges or removes a row. It enforces R1 to R8, R11 and D1 to D4, and logs a refusal with its reason. Jobs and tools call it; none writes a row file directly. (Merge and removal use the paths now in `jobs/mergerows.py` and `jobs/strictrows.py`.)
2. **`gate` rules (offline)**: R1 and R9 as errors (two rows of one kind on one page; resource rows in the right folder); R10 (unused row); N6 (orphan node picture); P2 (clashing place id); Q2 (the validator refuses to run with no places). The web-dependent rules R2 to R5 are checked inside the writer when a data job creates the row, and by the audit as a drift check.
3. **Fix the audit rules** so a clean audit means clean data: flag a species row on a genus page (R4), drop the `repoint` proposal for species rows, let the check say "genus row, Latin name" for rows whose proposed name is a species' common name.
4. **Schedule** the identity and name audits weekly as the drift detector (R11), and open an issue when the dashboard count is not zero.
5. **Done when:** every row of the tables above that says `none`, `audit` or `convention` has a test, and a deliberately bad row (shared page, wrong rank, bare row, a removal that orphans a node) fails `gate` or is refused by the writer.

## 9. Owner decisions to confirm

- Decided (owner, 26 Nov): the admission rules R2 to R8 as drafted (what is refused; refused nodes use the nearest row; the refusal is logged).
- R3 is decided (owner, 26 Nov): a resource row is refused only when its name does not match its page; a named feature with its own matching row stays.
- Audit cadence: weekly (owner, 26 Nov: monthly is too far).

## 10. The row writer (built 30 Nov 2026, #1214)
Three layers, each calling only the one below: places and journeys ask the species process (`lib/species_rows.py`, `ensure`) for the row of a page and never touch a row file; the species process looks up everything that needs the web (a separate article, the rank of the page, a licensed picture, taxonomy, a summary) and calls the writer; the writer (`lib/rows.py`) is the only code that touches a row file.

| Operation | What it refuses | Used by |
|---|---|---|
| `add(row)` | shape (all fields, id format, id taken); an id minted by the writer (R12); resource without `cat` abiotic or decomp, taxon or group without a Latin name (R9); no summary (R8); a name another row of the kind holds (R5a); a page another row has (R1), a page of a row of another kind (I3), a page that is a place's article (I4) | `lib/species_rows.py` (`ensure`, `data-addspecies`) |
| `update(sid, changes)` | the same rules for what changes, nothing else (an old fault never blocks a fix); an id change (R12); a kind change except group to taxon (R4a); fields that are not editable | `jobs/namefix.py` (rename), `jobs/rowtogenus.py` (page, Latin name), `jobs/resourcepages.py` (page) |
| `delete(sid, reason, replace_with, remove_nodes)` | no reason (D4); a row a place still uses unless a replacement is given (a merge, via `jobs/mergerows.py`) or `remove_nodes` (via `jobs/strictrows.py`, D1 to D3; a node a journey ends at keeps its row, J2); a replacement of another family (resource and species rows) | the cleanup tools |

Every result is `{kind: 'row', op, status, id, dry, errors, reason}`; a refusal is logged to `data/ledger/rows.json` when the caller passes a ledger, with the code of the first rule broken. `tests/jobs/rows_test.py` has a deliberately bad write for each rule; `tests/jobs/rows_writes_test.py` fails when a job outside the list writes a row file. `build/species.py pack` no longer creates rows: when a place names a species with no row it stops and says to add it with `data-addspecies` (#1214), and `jobs/addplace.py` leaves such a node out. `rowtogenus.apply` (a one-off that changes ids) is retired with #1218.
