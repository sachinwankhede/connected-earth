# Jobs audit (#1218 step 1)

Which workflows and scripts to keep, fold into a writer, retire, or decide. **Nothing is deleted by this document**; each retire or fold is a separate pull request after the owner agrees.

Date: 1 Dec 2026. Counts: 41 workflows, 66 scripts under `jobs/`. Owner 1 Dec: keep the journey workflows (journeys will get add, update, delete like places and species) and `data-gemini-stories` for now.

- **keep**: has a clear job and an owner.
- **fold**: its work belongs inside a writer (`lib/places.py`, `lib/species.py`) so one place makes it.
- **retire**: unreferenced, superseded or one-off; delete.
- **decide**: owner call.

## Workflows

### keep (26)

- `checks.yml` (was ci.yml): the checks; 2,050 runs in 30 days
- `data-addplaces.yml`: the place add writer
- `data-addspecies.yml`: the species add writer
- `data-deleteplaces.yml`: the place delete writer
- `data-deletespecies.yml`: the species delete writer
- `data-gemini-stories.yml`: the one story workflow (guard, research, writer, judge, batch PR; owner 1 Dec)
- `data-journeyresearch.yml`: owner 1 Dec: keep with journeys
- `data-journeys.yml`: owner 1 Dec: keep; journeys will get add, update, delete writers like places and species
- `data-outlines.yml`: weekly outline retry
- `data-pictures.yml`: the one picture job for every kind, scheduled
- `data-promote.yml`: (owner 1 Dec: keep; later route its `stage` change through `lib/places.py` so one writer changes a place) pilot to main promotion; no run in 30 days only because nothing was promoted
- `data-refresh-dashboard.yml`: the one dashboard refresh (runs identity and row titles itself), scheduled
- `data-updateplaces.yml`: the place update writer
- `data-updatespecies.yml`: the species update writer
- `deploy.yml` (was pages.yml): publishes the site
- `perf-ab.yml`: branch speed comparison before merging app changes
- `perf.yml`: live-site timings, scheduled
- `readonly-placecandidates.yml`: the one candidate finder (a state or countries; identify only, read-only; owner 1 Dec)
- `nightly-build-check.yml` (was real-data-nightly): request and size budgets on the real build, every night; a failure opens one issue
- `screenshots.yml` (was screens.yml): phone screenshots on every PR
- `status.yml`: project status, 2,500 runs

### fold (2)

- `data-fixcoords.yml`: a place-update operation plus the gate rule on points outside their outline
- `data-regenplaces.yml`: a "rebuild the web" operation of the place writer (update)

### retire (11)

- `data-after-promote.yml`: only chains data-pictures after a promote PR merges, and fires on every PR (865 runs in 30 days). Add already gathers a picture and the scheduled data-pictures picks up any gap
- `data-cleanwikis.yml`: a one-off cleanup (#1038), last run 17 Nov
- `data-gemini-trial.yml`: a five-row API trial, done
- `data-identity.yml`: duplicate of data-refresh-dashboard, which runs identity.py
- `data-names.yml`: 0 runs; the place writer's article step does this for each new place
- `data-regen.yml`: 0 runs; rebuilt state-park food webs, and the state path is gone
- `data-rowtitles.yml`: duplicate of data-refresh-dashboard, which runs rowtitles.py
- `data-sync.yml`: 0 runs in 30 days
- `data-syncall.yml`: 0 runs in 30 days
- `delete-branches.yml`: a one-off clean-up of listed branches
- `readonly-header-check.yml`: answered a one-time question (#678); 0 runs

### decide (2)

- `data-diets.yml`: makes eating-link kinds consistent (2 runs, last 11 Nov); lean: fold into a gate check on the row writer

## Scripts (`jobs/`)

### keep (39)

- `about.py`
- `addplace.py`
- `addspecies.py`
- `ai_task.py`
- `authorlookup.py`
- `autogen.py`
- `bounds.py`
- `bounds_more.py`
- `conservation.py`
- `deleteplaces.py`
- `deletespecies.py`
- `draft.py`
- `dupes.py`
- `gemini_stories.py`
- `identity.py`
- `identitycheck.py`
- `journeypictures.py`
- `journeyresearch.py`: owner 1 Dec: keep with journeys
- `journeys.py`: owner 1 Dec: keep with journeys
- `names.py`
- `nodepictures.py`
- `parks.py`
- `photos.py`
- `placepictures.py`
- `points.py`
- `promote_stories.py`
- `promotesummary.py`
- `research.py`
- `researchlist.py`
- `rowtitles.py`
- `speciespictures.py`
- `status.sh`
- `story_batch.py`
- `syncmain.py`
- `syncstep.sh`: used by outlines and promote; goes when they no longer need it
- `taxonomy.py`
- `updateplaces.py`
- `updatespecies.py`
- `wikinames.py`

### fold (8)

- `diets_resolve.py`
- `dropoutlines.py`
- `fixcoords.py`
- `fixoutlinepoints.py`
- `namefix.py`
- `regenplaces.py`
- `rowtogenus.py`
- `strictrows.py`

### retire (17)

- `cleanoverrides.py`
- `cleanspelling.py`
- `cleanwikis.py`
- `drop96px.py`
- `droplinks.py`
- `droporphans.py`
- `droppictures.py`
- `fetch_all.sh`
- `gemini_batch.py`
- `linkcompare.py`
- `mergerows.py`
- `refine.py`
- `regen.py`
- `rekeyjourneyphotos.py`
- `resourcepages.py`
- `stampoutlines.py`
- `usdata.py`

### decide (2)

- `addabiotic.py`
- `worldparks.py`

## Progress

- Retire PR 1 (1 Dec): 11 workflows, 14 scripts (fetch_all.sh and 13 `.py`) and their tests. `mergerows` stays (`lib/rows.py` imports it), `cleanoverrides` and `stampoutlines` stay (tests use them): fold them into the writers, then retire.
- Retire PR 2 (1 Dec, owner: "Retire data-diets. Also fold the 3"): `data-diets.yml` and `diets_resolve.py` (D6 is enforced by the writer and the gate; the 74 links are fixed), `mergerows.py` (its merge is now `merge_nodes` in `lib/rows.py`, used by the row delete with a replacement), `cleanoverrides.py` and `stampoutlines.py` (their jobs are done; the gate holds the limits). #1270 closed.
- Story workflow (1 Dec, owner: one end-to-end workflow named data-gemini-stories): `data-story-run`, `data-story-batch`, `data-research` and `data-gemini-task` are folded into it as jobs; `jobs/ai_task.py` and `jobs/story_batch.py` are unchanged.
- Retire PR 3 (1 Dec, owner: yes): `readonly-scavengers.yml` (answered #1270, closed) and `readonly-authorlookup.yml` (one run, 15 Nov, #887). `jobs/authorlookup.py` stays: `placepictures.py` and its test use it. `readonly-statecandidates.yml` stays (the candidate lister for data-addplaces).
- Candidate finder (1 Dec, owner: one job to identify new place candidates, adding stays in data-addplaces): `data-worldparks` is folded into `readonly-placecandidates` (a state code or countries; result in the run summary, no pull request); `readonly-statecandidates` renamed.
- 1 Dec (#1299): `addabiotic.py` (retired in #1278), `cleanoverrides.py` and `stampoutlines.py` are already gone from `jobs/`; the 'decide' and 'stay' notes above for them are history.
