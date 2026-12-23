# Regenerate adds nodes too: design draft (#1544, owner 12 Dec 2026)

Part of #1443 and #1544. Owner, 12 Dec: "Irrespective of if we move nodes, regenerate should include nodes." Status (23 Dec): owner answered section 4 on 12 Dec (a node concept needs a stored picture for main; Wikidata then the place text as source; regenerate never removes a node). Class A is built and run; B and C are not (section 6). Read with `docs/NODE-IDENTITY.md` (what a node is), `docs/DATA-RULES.md` (N1 to N6, R3a, D2) and `jobs/regenerate.py`.

## 1. What is true today (12 Dec, measured on main)
- 1,539 places, 139 resource rows in use. Four base rows are in nearly every place: decomposer-community (1,539), sunlight (1,495), rainfall (1,306), soil-and-nutrients (1,293). So 44 places lack sunlight, 233 lack rainfall and 246 lack soil. N5 (an abiotic and a decomposer node) holds everywhere because one abiotic node of any kind satisfies it.
- The other 135 resource rows are place-specific concepts (a climate, a current, a soil type, a water body). 105 of them are used by exactly one place, 126 by three or fewer.
- Those nodes came in when the place was first built (`jobs/autogen.py` writes the four base nodes for every generated place; the specific ones came from the earlier curation and the Gemini passes). `merge` in `jobs/regenerate.py` adds species nodes only; for a species it brings, it carries the sun, rain, soil and decomposer links, and nothing else. No run adds, checks or restores a resource node.
- A node of a resource is not counted in any floor (species 12, plants 3, links 15): resource nodes have trophic level 0 and their links are not feeding links.

## 2. Proposal: three classes, one writer
Every class goes through `lib/places.py` (`Places.update`) from `data-regenerateplaces`, so the same checks apply as for species. No new workflow and no second writer (#1218).

**A. Base nodes (sunlight, rainfall, soil and nutrients, decomposers).** Valid for every place, so no source is needed: they are structure, not a claim about the place. Regenerate adds a missing base node and the `r` links from it to every plant and the `d` links from every species to decomposers, exactly as `autogen.py` does for a new place. This fills the 44, 233 and 246 gaps. Rainfall in a desert is still rainfall.

**B. Place-specific concept nodes (a climate, a current, a soil type, a water body, an aquifer).** Added only when a source says the concept applies to the place, and only if the concept has a row that follows R3a (a generic row, or a specific one that meets all the R3a conditions). Candidate sources, all already allowed hosts: the place's own Wikipedia text (a climate or water body named in the lead or the climate section) and the Wikidata item of the place (climate classification, the body of water it lies on). A concept with no source stays out. The source is recorded in `data/place_inputs.json` beside `area` (a `nodes` map: row id to source), so the place is checkable the way species are by `area`.

**C. Restore.** A node taken out of a main place (for example because its concept row went to pilot for lack of a picture) is put back by the same run once the row is back on main. The recorded node, `xh` position and links are in `place_inputs` (`held`), so a restore does not depend on what a later regenerate would have found. The 12 places and 14 concepts that wait today are recorded on #1443.

## 3. What this needs from the existing tools
- **Holding a node concept out of main needs no new mechanism.** A resource row can carry `stage: pilot` like a species row, and `data-updatespecies` with `remove_nodes` (#1535) takes it out of the main places that show it. To confirm with a dry run before relying on it: the line is written for species rows, and the code does not look at the row kind. The place writer already refuses a main place that uses a pilot row (#1530).
- **Clearing `stage`.** The writer accepts only `pilot` today, so there is no way to take a row back to main. Needed for C: allow `stage` to be unset by an update.
- **Picture for a node concept** stays a property of the concept row (`photos/node_pictures.json`), not of a place. N6 now counts a pilot resource row as a concept (#1543).

## 4. Rules to decide (owner)
1. **Does a node concept need a stored picture to be on main?** Species rows and places do (11 and 12 Dec). If yes, class B nodes without a picture wait in pilot and class C restores them. If no, nothing is moved and the 14 stay where they are. Today 12 main places show a concept with no picture.
2. **Which source is enough for class B?** My proposal: Wikidata first (a structured claim), the place's Wikipedia text second (a sentence that names the concept). No source, no node.
3. **May regenerate remove a node?** Proposal: no. It only adds and restores; removal stays a separate, deliberate line (`data-updatespecies`), as for species.

## 5. Order of work
1. Owner answers section 4.
2. `stage` can be cleared; dry run of the pilot move for one resource row, to confirm it behaves as for species.
3. Class A in `merge` (smallest step, no source question, fixes 44, 233 and 246 gaps), with a dry run on ten places.
4. Class B with the source rule, behind `id:nodes` as a token, dry first.
5. Class C once something is held out.
6. Rules table entries (N7 for the source, N8 for the restore) and the dashboard line "places missing a base node".

## 6. Class B against the data (23 Dec, measured on main)
- 140 resource rows; 113 specific ones are used (excluding sunlight, rain, soil, decomposers), 87 by one place.
- Of 1,180 main places, only 83 show a specific node, all hand-written. None of the 1,037 auto-built places has one. So class B applies to about 1,097 places.
- Sample of 30 auto-built places (saved Wikipedia text, keyword search; Wikidata not checked): 13 matched, only about 2 or 3 named something the place's life depends on, and the sentences rarely say which species depend on it.
- **Owner decision 23 Dec: class B is dropped** (no automatic place-specific nodes). A place that deserves one gets it by hand, with a source. Left in #1544: class C (restore), the rules entries and the dashboard line.
