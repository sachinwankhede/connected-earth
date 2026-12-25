# Adding a place: the one standing process, whole or not at all (design, 22 Nov 2026)

Part of #1023 (how a place, a species and a journey are created). **This is the standing process for every place that will ever be added**, whatever starts it: a state run, a list of world parks, a manual request. Read with `docs/ADD-SPECIES.md`, which sets the frame this document reuses (a candidate, ordered steps with a recorded result each, an all-or-nothing commit, a refusal ledger, admission rules in `lib/contracts.py`). Facts about today's code come from `docs/CREATION-PATHS.md` (#1054, still unmerged); claims not checked in code are marked **unverified**.

Owner requirements carried over (18 Nov): a place is created in one go with all its data, behind admission rules that can be tightened or relaxed; a refusal is written down; **a place depends on species, a species never on a place**.

Terms: a **place** is one file in `data/places/`; a **node** is one circle in its food web and points at a species row by `sp`; a **candidate** is what a run is asked to add.

## 1. What exists today
Only `build/state.py` creates a place (run by `data-state` and `data-states`). Its steps: `seed()` reads PAD-US and removes near-duplicates inside the state; `jobs/draft.py` and `jobs/autogen.py` build the food web; the file is copied to `data/places/<id>.json` with `stage: pilot`; `jobs/wikinames.py` fixes the name; `build/species.py pack` turns Latin names into `sp` ids and creates missing species rows; `jobs/bounds.py` writes the outline. Pictures, about lines and stories come later from other jobs. `jobs/worldparks.py` only lists candidates; no job turns that list into places (**unverified** for the first national parks).

Where it goes wrong today:
- The place id is a name (the unit name cut to 16 characters), not an identity. `state.py` skips an existing non-pilot file silently and overwrites a pilot one.
- Duplicates are looked for only inside one run's list. The same park under two ids (`sdponca`, `neponca`) got through.
- `validate_data.place_ids()` takes the id from the file name and does not require the `id` field to match.
- Step order is not checked; a killed run leaves nodes with a Latin name and no `sp`.
- A species row is created as a side effect of `pack()`, with no picture, summary or taxonomy.
- `build/state.py` has no test.

## 2. The shape
**A script that composes the existing pieces, run by one workflow**, as for species. `jobs/addplace.py` takes candidates and, for each, runs the steps below in order. Identity failing stops the candidate (nothing is written); every other step is run and its result recorded, so the ledger shows everything that is missing. The place is committed only when every required step passed.

A candidate is `{source (PAD-US unit id, Wikidata id or a Wikipedia title), name, point, state or country, kind of place}`. It carries nothing about species: the food web is built from the species that are available.

| Step | Check | On failure |
|---|---|---|
| 1 Identity | Look the candidate up against **all** existing places (section 3): same Wikipedia article, same name within 8 km, or a point within 5 km that shares a distinctive word. | Refuse: `duplicate of <id>` (or `conflict`, both named). |
| 2 Id | Compute `<state><slug>` once. A clash with a different place gets a numbered id and the pair is reported; never an overwrite and never a silent skip. | Refuse: `id clash` if it cannot be resolved. |
| 3 Position | The point lies inside the place's own state or country and, once the outline exists, inside the outline. | Refuse: `point outside`. |
| 4 Species | Every node's organism resolves to a species row that is available, by id (`ensure(title)` of the species process). A node whose species is refused uses the nearest available species, or is left out; this choice belongs to this process. A web with fewer than the minimum number of nodes is refused. | Refuse: `web too small`. |
| 5 Food web | `jobs/autogen.py` builds the web with `sp` set on every node from the start. `pack()` no longer matches by name. | Refuse: `no web`. |
| 6 Outline | `jobs/bounds.py`. | Refuse: `no outline`. |
| 7 Picture | Place picture sources as in `lib/place_photos.py` (licences of #421, named author). | A missing picture does not refuse the place (owner, 10 Dec): it is added to pilot without one and the step is recorded as missing; a picture is required for main. |
| 8 Name and wiki | `jobs/wikinames.py`: name and Wikipedia source from the matched article; a place with no article is refused. | Refuse: `no article`. |
| 9 Commit | The file, the order entry, the outline, the picture and the food-web records are written together; files first, lists last, as `lib/place_photos.py` does. | The whole candidate is dropped. |

Which steps are required is decided in `lib/contracts.py` (for example: is a picture required, or only wanted). The first run can relax picture and article to optional; tightening is one edit with a test.

## 3. Integrity and duplicates
**Identity is decided before anything is written, against the whole set, and a doubt is reported, never merged.** Moves the `dupes.py` and `worldparks.py` rules into one place (`lib/places.py`): same Wikipedia article, same normalised name within 8 km, a point within 5 km with a shared distinctive word. A hit is a refusal naming the other place; a person overrides with an explicit flag (two parks 3 km apart with similar names are possible).

The validator gains, as errors for places added by this process: `id` equals the file name; no two places share a Wikipedia article; no two places are within the duplicate distance with a shared word; every node's `sp` is an existing row. Existing violations are held by a count limit that only goes down, as the override limits are.

Other guards: all-or-nothing commit; `create` is idempotent (asking twice gives the same id and one file); one concurrency group, so two runs never add at once; validators run on the finished tree before a pull request opens. Not covered: two open pull requests adding the same park; the second conflicts and is resolved by hand.

## 4. Schema and model
Every file the process writes has a schema in `build/schemas/` checked through `shape()`, and a real-writer entry in `tests/data/writer_schema_test.py`: the place file, the outline record, the place picture credit and the ledger. The model rules (a node's `sp` exists, a node id is unique inside its place, the point is inside the outline, a place has a name, a wiki source and a state or country) live in `build/validate_data.py` and read their limits from `lib/contracts.py`, so the process and the check cannot drift apart.

## 5. Input, entry points, and GitHub
1. **By hand:** a list in the workflow input (`candidates`).
2. **A state run:** `seed()` produces candidates for a state; each goes through the steps above instead of being written directly.
3. **A world-park list:** `jobs/worldparks.py` output becomes candidates; this is the missing creation path for non-US places.
4. **The refusal ledger:** candidates whose hold has expired (weekly retry; by hand first, then scheduled).

`.github/workflows/data-addplace.yml` (owner-merged) modelled on `data-state`: `workflow_dispatch` with `candidates`, `dry` (default yes), `limit` and `minutes`; `GITHUB_TOKEN` only, downloads through `lib/fetch.py`; one data pull request whose body lists sources, licences, refusals with reasons and the 10-item spot check of `docs/PROMOTION.md`. A dry run does every lookup and writes nothing. `data-state` and `data-states` then call this script instead of `state.py`'s own chain.

## 6. The ledger
Same record shape as species (`{key, steps: {name: found|missing|skipped, detail}, tried at, hold until}`), one writer in `lib/`, **one file for places** so data pull requests do not clash. A count of refusals by step is the priority list for the next source (a picture source, a better article match).

## 7. Risks
- **A duplicate refusal hides a real second park:** the reason is listed and a person can override.
- **Changing how `state.py` works without a test:** an offline fixture run of `state.py` comes first.
- **Node ids stay as they are** (common name cut to 14 characters); re-keying nodes touches journeys, layout and the app and is not part of this.
- **Waiting on species:** the place process needs the species process first; until it exists a node keeps today's behaviour.

## 8. Order of work
1. This document read and decided (owner). The species process (`docs/ADD-SPECIES.md`) comes first because step 4 depends on it.
2. Read-only audit of today's places: same-park candidates, id versus file name, nodes without `sp`.
3. A fixture test of `build/state.py` as it is.
4. `lib/places.py` (identity, id, ledger) with tests, nothing calling it; then `jobs/addplace.py` with fakes and `--dry`.
5. `data-addplace.yml`; a dry run on one state; then `data-state` calls it. The validator rules.

## 9. Decisions
- Decided (owner, 18 Nov): complete creation in one go; a place depends on species, never the reverse; one ledger writer and shape for all kinds, one file per kind (recommended, species side).
- Decided (owner, 30 Nov): **every step of section 2 is required**, the picture included: a place with no licensed picture is refused (`no licensed picture`), so section 2's "first run can relax picture and article" does not apply. A place with no Wikipedia article is refused (`no article`). The duplicate distances stay at 8 km (same name) and 5 km (point and a shared distinctive word). `data-state` and `data-states` are rewritten to call the new writer; `build/state.py` only supplies candidates (PAD-US seeds), so there is one place-creation path.

## 10. Keeping it general
The steps, rules and ledger mention no state and no particular park. A new kind of place (a marine area, a city park) is a new entry in `lib/contracts.py`, not new code; a new source of candidates is a new input, not a new step.

## 11. The interface
Same REST-like contract as the other kinds: `POST` a candidate (with `dry`), a response with `status` (`added`, `exists`, `refused`), `id`, every step's result and a `reason`; idempotent; read calls for the record and the ledger. The shape, the function behind it (`add(kind, candidate, dry)`), the command line and the optional Cloudflare Worker are in `docs/ADD-SPECIES.md`, section 12. The steps of this document are the `steps` of the response.

## 12. Updating a place (design, 22 Nov 2026)
A change to an existing place goes through the generic update of `docs/ADD-SPECIES.md`, section 12.4 (`PATCH /places/{id}`), which reruns the steps of section 2 on the place as it would be after the change. Repointing a node to another species row, dropping a node's `name` or `wiki` override, or adding a node are all this call. The checks that matter for the cleanup of `docs/NODE-IDENTITY.md`: the node's `sp` is an existing row (step "species by id"); a node carries no `name` or `wiki` once the override limit is zero; no node's article is a place; and, before any write, the journeys whose stops name the node are listed and must still be valid (`docs/ADD-JOURNEY.md`: the node's `sp` must be the journey's species). A node's edge records (`raw`, `ev`) refer to node ids and are checked in the same step. The repoint is therefore an update of a place, not an edit of a species row.

## 13. What is built (30 Nov 2026)
`lib/places.py` is the one writer of a place file: `identify` (same article; same distinctive name within 8 km; a point within 5 km sharing a distinctive word; `override` skips the two distance rules, never the article), `new_id` (a clash gets a number), `check_place`, `ensure` (add whole or not at all, every required step run and recorded, a refusal goes to `data/ledger/place.json`), `update` and `delete` (a place a journey ends in is kept). The numbers and the required steps are in `lib/contracts.json` (`place`). `data-updateplaces` and `data-deleteplaces` run it by hand (JSON list, dry by default, one data pull request; delete is all or nothing). The gate now fails on a place whose id is not its file name (P1) and on more place duplicates than the six held today (P3, limit only goes down); the status page lists P1, P3 and P4. All 1,539 existing places pass `check_place`.
`jobs/addplace.py` and the workflow `data-addplaces` add places through that writer (dry by default). A candidate is `{name, state, lat, lon, pinsrc, kind?, radius?, prefix?}`; `pinsrc` says where the point came from (a link or named record) and is kept in `data/place_inputs/<id>.json`. Moving a point with `data-updateplaces` needs `pinsrc` in `set` too (#1662). Identity runs first, so a duplicate costs no download. Then the steps: web (GBIF species and GloBI feeding links, built by `jobs/draft.py` and `jobs/autogen.py` in a scratch folder), species (every node must be a row of the master list; a node with no row is left out, and the place must keep at least 10 nodes, so add missing species with `data-addspecies` first), article (`jobs/wikinames.py`), outline (`jobs/bounds.py`) and picture (`jobs/placepictures.py` sources, looked for in a scratch folder). The place is written only when every step was found; the article found is also checked against every place's article (duplicate). Nothing was run against the web when this was written: the first runs are dry, and what they refuse is what to fix next.
Not built yet: the larger picture copy at add time (the picture job makes it afterwards), and countries other than the United States (now built: #1286, see below).

**Stories (owner, 1 Dec 2026).** The story and why-it-matters are a sixth required step (`story`, last). After the five steps pass, `jobs/addplace.py` builds the research text (`jobs/research.py build`), the writer model drafts the two texts under the `stories` checks, and a second model (the `judge` task) reads them against the same text. A draft the checks reject or the judge flags, or a judge that gives no verdict, no longer refuses the place (owner, 10 Dec: a missing story is missing data, not bad data): the place is added to pilot without a story, the step is recorded as missing with the draft in its detail, and the story pipeline (`data-gemini-stories`) writes it later. Nothing is edited by hand. The research text is not kept; `data/place_inputs/<id>.json` records only the date and the writer and judge models (owner, 2 Dec). Needs `GEMINI_API_KEY` (`CLAUDE.md` ground rule 4 names `data-addplaces` as a second exception); a dry run makes no call and reports the step as `dry`; a live run adds at most 25 places. No paid call is made for a place already refused by an earlier step.

**States (owner, 1 Dec 2026: "avoid multiple add places workflows"; "add places should not make the candidate list").** `data-addplaces` is the only workflow that adds places, and it takes a list: it adds or refuses each entry and never builds the list. The list of a state comes from `build/state.py`, which only reads (PAD-US and the place files) and prints the largest state parks of a state that the writer would not call existing or duplicate; the read-only workflow `readonly-placecandidates` runs it and prints the JSON for `data-addplaces`. `data-state`, `data-states` and `data-linktest` (a LINKSWAP experiment that ran `state.py --scratch`) are removed, with `jobs/statesummary.py`. A live run adds at most 25 places, so a state of 25 parks is one run.

**Any country (owner, 1 Dec 2026, #1286: "it should be generic").** A candidate takes a `state` (two letters, US) or a `country` (the English name used in `data/geo/geo.json`, optional `region`); `state` stays for the US. `where_of` names it; an unknown one is a missing `web` step, not a crash. For a country candidate the generated place gets `place` = "Region, Country" or the country, the country id, and no `states`; the id prefix is `x` unless the candidate gives one (a US place keeps the state code). The outline step is PAD-US for a state candidate and `jobs/bounds_more.outline_for` otherwise: the Wikidata map boundary (P3896, CC0), then OpenStreetMap through Nominatim (ODbL), both already in `lib/allowed_sources.json`, with the same "about where the place is" check; the credit record names the source and page. The candidate list for a country comes from `readonly-placecandidates` (a country name or `all`): it prints the JSON for `data-addplaces`, the first 25.

**Admission rules (owner, 3 Dec 2026: "all these need to get to rules and Add and Update Places").** The promotion rules of `docs/PROMOTION.md` (floors, the 60% family-level cap, a record behind every link) are now DATA-RULES P7 and one function, `lib/admission.py`. `ensure` runs it after the six steps and refuses a place that falls short with reason `admission` (an `admission` step in the ledger record, with each shortfall named); `update` refuses a change that adds a problem the place did not already have, and lets an edit through on a place that already falls short (the 308 main places held by the validator's count). `build/promote_check.py` calls the same function, so the add, the update, the validator and the promotion report cannot disagree. The numbers are in `lib/contracts.json`. The 10-link spot check stays a rule of the data pull request (`CLAUDE.md`, `docs/PROMOTION.md`), as it samples a batch.

**A candidate may carry its own Wikipedia title (`wiki`, owner 9 Dec, #1380).** The article search accepts only titles with a park word within 80 km (built for state parks), so a lake, a reserve or a World Heritage site never matches. With `wiki` the page must exist, name the state or country and lie within 500 km of the point; the other steps and the writer still apply.

## After the add: the main check (owner 25 Dec)

A live run of `data-addplaces` runs the regenerate step on the places it just added, in the same pull request. A place that meets every rule of `docs/PROMOTION.md` moves to main; the others stay pilot. The rules live only in the promotion code; the add step does not repeat them.

## Running adds in parallel (owner 25 Dec)

Several live runs may run at once, each with different candidates (one state or list per run); start with 2 or 3. Merge their pull requests one at a time: before the next one, bring it up to date with `data-sync` and merge only on a green `gate` on the updated branch, so the cross-place checks (duplicates, shared files) see the merged places.
