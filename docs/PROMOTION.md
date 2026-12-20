# Moving a place from the pilot to the main app

**Two kinds of rule (owner, 8 Dec 2026: "bad data rules and missing data rules").**
- **Bad data is never allowed, in main or in pilot:** a feeding link with no record behind it (rule 2, code `a` or no entry), a wrong link found by the spot check (rule 3), a species from outside the place's area or list (rule 1), the same place twice (P5), a story that did not go through the pipeline (P6), and a failing validator or test (rule 6). `build/validate_data.py` counts these for every place, pilot included, and the place writer refuses them.
- **Missing data is allowed in pilot and required for main:** the floors of rule 5 (species, plants, links) and the stored photo of rule 7 (the plain icon no longer counts: owner 11 Dec 2026, #1524). A place that is not finished stays `stage: pilot`; when the missing part is gathered it moves to main (the place writer refuses a change to main while a floor is missed). A place on main that falls below a floor goes back to pilot.
- **Earlier decision (6 Dec: "applicable for all places") still holds for bad data;** it no longer applies to the floors for a pilot place.

Agreed rule (Oct 2026). Places are drafted in `data/places/` with `"stage": "pilot"` (shown in the pilot). A place becomes main (its `stage` is dropped and it joins the main list; it keeps its position in `data/order/`) when all of these hold:

1. **Species.** They come from an official list for that place (for example NPSpecies), or from sightings inside the park outline when no official list exists.
   A pilot place moves to main only with an outline (`data/outlines/<id>.json`), since species are checked against it (#1617; `lib/places.py` refuses it).
2. **Links.** Every feeding link has a source at species, genus or family level, shown in the place's evidence list: a GloBI record, a sentence of the consumer's Wikipedia article that names the prey (code `w`), or a CarniDIET 1.0 record of that consumer eating that prey species (code `cd`, CC0, #1439). A link with no source (code `a`, or no entry) is not allowed (owner, 5 Dec 2026, #1326: "no data is better than bad data"); the 2,202 such links in 306 places were deleted on that date.
3. **Spot check.** 10 random links from the batch are checked against published sources. More than one obviously wrong means the batch does not ship (wrong ones are fixed either way). Every data pull request lists its sources and licences in the pull request body, accompanied by the 10-item spot check results.
4. **(Removed 6 Dec 2026.)** There is no cap on family-level links. Owner: "I want it removed": a species eats another species in its family wherever it lives, so a family-level record says nothing against the place. The link keeps its evidence code `gf`; rule 2 still needs a record behind every link.
5. **Floors.** With an official list: at least 8 species, 3 plants, 10 links. Without one: at least 12 species, 3 plants, 15 links. (Owner, 5 Dec 2026, #1326: 3 plants in both cases; of 1,271 main places 239 had fewer than 5 and 37 fewer than 3, the sampled ones compact hand-built webs with 3 or 4 sensible producers.)
6. **Checks.** `build/validate.py` reports no errors and the test suite passes.
7. **Photo.** A stored photo with a credit line. The plain icon no longer counts (owner 11 Dec 2026, #1524: "We can work on ways to find pictures and move to main"); the writer, the gate and `build/promote_check.py` check `photos/places/places.json` through `admission.pictured`. A place without one stays in, or goes back to, pilot.

8. **Area record for every species.** Each species of the place has a record that it occurs in the place's area: a full GBIF record id or a Wikipedia address (`data/place_inputs/<id>.json`, `admission.unevidenced`; owner 17 Dec 2026, #1599). A genus row with no record counts, so a genus is replaced by the real species GBIF records there before the place moves. The place writer refuses to promote a place that misses it and the data check fails a main place that does. Pilot places may lack them. Main had none missing when the rule was made, so there is no grace limit.
All places on main look alike (no visible tiers); the evidence list carries the detail.
Passing batches are merged without asking; each batch is one commit so it can be reverted. Failing places stay in the pilot.

`python3 build/promote_check.py [ids...]` prints which places pass.

Since 3 Dec 2026 rules 2 (link records) and 5 (floors) are DATA-RULES P7, implemented once in `lib/admission.py` and enforced at add and update by `lib/places.py` (the numbers are in `lib/contracts.json`); `promote_check.py` calls the same function. Rule 1 (where the species come from), rule 3 (the spot check) and rule 7 (photo) are not part of it. Rule 1 is enforced when a species is added to an existing place (#1450): `Places.update` refuses a change that adds a species unless it carries `area` evidence, `gbif` (a sighting within 25 km, `regenerate id:check` `far`) or an en.wikipedia.org address that says it occurs there; `regenerate` passes `search` because its species come from a search of the area. The evidence is stored in `data/place_inputs/<id>.json` (`area`, beside a `species` baseline stamped for each place by the first pack after #1453), and `lib/place_inputs.py check` fails a species in a place that is not in its baseline and has none (#1453). `updateplaces` takes it per change: `{"id": ..., "set": {...}, "area": {"<species row>": "gbif"}}`.

## Shared species table
`data/species/rows/<first two letters of sid>/<sid>.json` is one file per species (the table is read as `species.table()`, key = lowercase Latin name; #276): usual name, wiki page, icon, description, trophic level, category, badge.
Place files keep only each species' id, position and whatever differs from its row. To fix a name, photo page or icon for every place, edit the row.
After generating or editing places, run `python3 build/species.py pack`; CI fails if the files are not packed.

## On-demand loading
The page carries only a light index of each place (name, location, species names, counts). A place's full web (species, links, evidence) lives in `api/<id>.json`, generated by `python3 build/build.py --all` during CI and deployment and fetched the first time the place is opened. Built files in `api/` are build artifacts and are not committed to Git.

## Tests and budget
`npm run test:quick` (about 1 minute) for everyday changes; `npm test` (about 3 minutes) before anything is called done; CI runs the full set. `npm run budget` fails if the pages or data grow past the limits in `build/budget.py`. Park outlines are one small file per park in `data/outlines/<id>.json`, fetched when the park opens (written by `jobs/bounds.py`; no file means no outline).

## Adding a state
`python3 build/state.py IL --top 25` seeds the largest state parks from PAD-US, drafts species (GBIF) and feeding links (GloBI), generates the places, adds them to the pilot (`stage: pilot` in `data/places/`), packs the shared species table and fetches outlines, then prints which places pass the promotion floors. Add `--scratch` to try it without touching the repo. Photos and Wikipedia lines are slow (Wikimedia throttles): run `jobs/fetch_all.sh` and leave it going. A place moves to main only through `regenerate` (workflow `data-regenerateplaces`), after the 10-link spot check.
Known limit: species are sightings within a circle around each park point, not strictly inside its outline. Small parks next to busy places can pick up neighbours' sightings; querying by the real outline (stored in `data/outlines/<id>.json`) would tighten this.

## Finding more journeys (moved from `docs/JOURNEYS.md`, 10 Nov; 20 journeys exist)
1. Candidates from the data: species present in places more than ~2,500 km apart, kept only if listed as migratory (UN migratory-species convention, Wikipedia, Wikidata). Residents such as deer, coyote and raven are not journeys; monarch, bald eagle, mallard, Canada goose and turkey vulture are (`jobs/journeys.py`).
2. Nutrient flows by hand: salmon into forests, whale falls, seabird guano, river silt to deltas, Saharan dust.
3. Each journey written from cited sources, one sentence per place (`jobs/journeyresearch.py` gathers the source material).
4. Review in batches of about 20.

**Pilot minimum (owner 9 Dec, #1366).** A pilot place may be an unfinished food web: missing data is allowed in pilot. It must still be a food web: at least 4 nodes, an abiotic and a decomposer node, at least 2 species (a plant and an animal are expected and flagged as a warning, not refused), and every link sourced. Below that it is refused everywhere (the writer, the validator, `addplace`). A main place keeps the full minimum (10 to 34 species and the floors above). The upper limit of 34 species applies to both. The numbers are `pilotMinNodes` and `pilotMinSpecies` in `lib/contracts.json`.

## Source gaps found in pilot places (20 Dec 2026, #1662; fixed as part of promotion, owner paused pilot data fixes)
The owner paused fixing pilot data on 20 Dec; these gaps are fixed when promotion rules improve, not before. Rule 1 already keeps new gaps from entering any place.
- **Sightings (#1902):** main is complete (21,745 of 21,745 species listings have a sighting). Pilot has 700 species listings with none, across 142 places; they are the 13 Dec baseline (#1453). A dry `regenerate id:check` on those places: 81 checked and 61 refused (no outline to check against). The 61 hold 489 of the 700, the 81 hold 211; of those 211, 203 have no sighting inside the outline plus 2 km and 8 found one. Nothing is held yet: the owner sees the list by place first. Limit `NO_EVIDENCE_LIMIT` is 700 and goes down as they close.
- **Boundaries and map points (#1873, #1845):** 45 map points are `unknown` and 13 are `region`; 43 of the 45 have no outline. About 25 are World Heritage or biosphere places and about 11 are US state parks (PAD-US misses them on a name mismatch such as "Sunnybrook" and "Sunny Brook").
- **World Heritage boundaries, what we learned:** UNESCO's site (all rights reserved) and Protected Planet (no redistribution) cannot be used. OpenStreetMap maps some boundaries (tags `heritage=1`, `ref:whc=<UNESCO id>`) but coverage is uneven. The run of 20 Dec on 15 places found 2 by name (Belize, Cape Floral) and 0 by UNESCO id; 13 had no UNESCO id because their Wikidata item is not linked on the place (`item None`). The run opened no data pull request ("No new outlines"), so it is not yet clear why the 2 "ok" lines wrote nothing. `jobs/bounds_more.py` has the UNESCO-id search (PR 1905, host `overpass-api.de` allowed in 1904).
- **Fix to make first:** link each World Heritage place to its Wikidata item (the Wikipedia source on the place), so the UNESCO id is found. This belongs in the place record, not in the outline job.
- **Hosts not confirmed:** Australia's World Heritage Areas (CC BY 3.0 Australia; download host not found), Canada's park boundaries (open.canada.ca; licence not checked), Glo-CoH (coastal) and Marine Regions (marine sites) licences. Each new host needs the owner's approval.
- **Fallback if no open boundary exists:** record the point as "labelled where the site is, no open boundary found". Not yet approved by the owner.
- **Stories:** every story has its source page (#1898 closed). Not built: a judge check that each story is supported by its source page.
