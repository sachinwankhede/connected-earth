#!/usr/bin/env python3
"""story_batch.py: turn the judged story drafts into ONE batch for a data pull request (#779 step c).
Usage: story_batch.py <drafts dir> [--data data/places] [--n 25] [--min 1] [--body batch-body.md] [--research <research checkout>]   (--research: check every draft again against the current rules; --min: exit 3, nothing written, when fewer judge-passed drafts qualify; the hourly run uses 10)
  <drafts dir>  a checkout of the `gemini-stories` branch (the writer's <id>.json, the judge's judge/<id>.json and judge/rejected/<id>.json)
What goes in the batch: the first N drafts (id order) that the judge PASSED (judge/<id>.json exists, no judge/rejected/<id>.json), whose place file exists and has no story yet. A draft the judge flagged, one
the judge has not read yet, and one the checks rejected stay out and are only counted and listed in the pull request body. The chosen stories are written into the place files with promote_stories.promote (the
diff is the review: merging is the approval) and the body is written to --body: counts, the table of what is in, what the judge flagged and why, the sources and licences line, and the 10-item spot check
(`docs/PROMOTION.md`): ten evenly spaced stories to read against their research text. Exit 3 and no change when nothing qualifies. Nothing is fetched and no model is called."""
import os, re, sys, json, glob, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import promote_stories, gemini_stories

def load(d, sub=''):
    out = {}
    for f in sorted(glob.glob(os.path.join(d, sub, '*.json'))):
        with open(f, encoding='utf-8') as h: x = json.load(h)
        if 'id' in x: out[x['id']] = x
    return out

def research_revision(research_dir, pid):
    """The revision number of the article read for the place (#1795), or None."""
    for f in ((os.path.join(research_dir, 'research', pid + '.md'), os.path.join(research_dir, pid + '.md')) if research_dir else ()):
        if os.path.exists(f):
            with open(f, encoding='utf-8') as h: m = re.search(r'Revision (\d+)\.', h.read())
            return int(m.group(1)) if m else None
    return None


def article_of(research_dir, pid):
    """(title, revision or None) of the article jobs/research.py read for the place (#1795), or None."""
    for f in ((os.path.join(research_dir, 'research', pid + '.md'), os.path.join(research_dir, pid + '.md')) if research_dir else ()):
        if os.path.exists(f):
            with open(f, encoding='utf-8') as h: return gemini_stories.article_read(h.read())
    return None


def source_revision(path, title):
    """The revision the place's own source entry records for `title` (research text saved before #1795 has no revision line), else None: the same rule as the `storysrc` change in lib/places.py."""
    import places
    try: place = json.load(open(path, encoding='utf-8'))
    except (OSError, ValueError): return None
    page, rev, _ = places._source_read(place, title)
    return rev if page == title else None


def select(drafts_dir, data_dir, n, research_dir=None):
    """-> (chosen drafts in id order, flagged {id: record}, counts). A draft counts as passed only when the judge's pass file exists and its flag file does not.
    With `research_dir` (a checkout of the `research` branch) every draft is checked again against the CURRENT rules (gemini_stories.check, with the place's Kind label) before it can be chosen: a draft written before a rule
    existed never ships (4 Dec: three drafts that leaked the Kind label were judged and passed before the #1315 fix). A draft with no research text to check against is left out too."""
    drafts = {i: d for i, d in load(drafts_dir).items() if 'story' in d and 'matters' in d}
    passed, flagged = load(drafts_dir, 'judge'), load(drafts_dir, os.path.join('judge', 'rejected'))
    rejected = load(drafts_dir, 'rejected'); chosen = []; has_story = missing = short = stale = 0; stale_why = {}
    for pid in sorted(drafts):
        if pid not in passed or pid in flagged: continue
        f = os.path.join(data_dir, pid + '.json')
        if not os.path.exists(f): missing += 1; continue
        with open(f, encoding='utf-8') as h: p = json.load(h)
        if p.get('story') or p.get('matters'): has_story += 1; continue
        if gemini_stories.old_draft(os.path.join(drafts_dir, pid + '.json'), p): stale += 1; stale_why[pid] = 'written before the article was read'; continue
        sc, wc = gemini_stories.STORY_CHARS, gemini_stories.WHY_CHARS
        if not (sc[0] <= len(drafts[pid]['story']) <= sc[1] and wc[0] <= len(drafts[pid]['matters']) <= wc[1]): short += 1; continue   # the place check would refuse it and fail the whole batch (14 Nov: two thin drafts did)
        if research_dir is not None:
            rf = os.path.join(research_dir, 'research', pid + '.md')   # the research branch keeps its texts in research/ (jobs/ai_task.py reads the same path); #1340 looked one folder up and left every draft out
            if not os.path.exists(rf): rf = os.path.join(research_dir, pid + '.md')
            if not os.path.exists(rf): stale += 1; stale_why[pid] = 'no research text to check against'; continue
            with open(rf, encoding='utf-8') as h: text = h.read()
            if not gemini_stories.article_read(text): stale += 1; stale_why[pid] = 'no Wikipedia article was read for this place'; continue
            why = gemini_stories.check(drafts[pid], text, p.get('kind', ''), [n.get('id', '') for n in p.get('nodes') or []])
            if not why and p.get('name') and not gemini_stories.names_the_place(drafts[pid].get('story') or '', p['name']): why = 'the story does not start with the place itself (%s)' % p['name']   # #2108
            if why: stale += 1; stale_why[pid] = why; continue
        chosen.append(dict(drafts[pid], judge=passed[pid]))
    unjudged = sorted(i for i in drafts if i not in passed and i not in flagged)
    newest = sorted(chosen, key=lambda d: str(d.get('at') or ''), reverse=True)[:n]   # the newest drafts make the batch: a place written again is not left behind older ones
    return sorted(newest, key=lambda d: d['id']), flagged, dict(drafts=len(drafts), passed=len(passed), flagged=len(flagged), rejected=len(rejected), unjudged=len(unjudged), qualified=len(chosen), has_story=has_story, missing_place=missing, short=short, stale=stale, stale_why=stale_why)

def spot_ids(chosen, k=10):
    """k evenly spaced items (all of them when there are fewer)."""
    if len(chosen) <= k: return [d['id'] for d in chosen]
    return [chosen[int(i * len(chosen) / k)]['id'] for i in range(k)]

def words(s): return len(s.split())

def body(chosen, flagged, c):
    models = sorted({d.get('model', '') for d in chosen if d.get('model')}); jmodels = sorted({d['judge'].get('model', '') for d in chosen if d['judge'].get('model')})
    L = ['Part of #779 (story pipeline). Merging this pull request is the approval of these stories: the diff is the review.', '',
         '**%d stories** are in this batch (of %d that qualify). %d drafts so far: %d judge-passed, %d flagged by the judge (not here), %d rejected by the checks, %d not judged yet.' % (len(chosen), c['qualified'], c['drafts'], c['passed'], c['flagged'], c['rejected'], c['unjudged']) + (' %d judge-passed drafts were left out because they are too short for the place check (story under %d or why under %d characters); they stay on `gemini-stories`.' % (c['short'], gemini_stories.STORY_CHARS[0], gemini_stories.WHY_CHARS[0]) if c.get('short') else '') + (' %d judge-passed drafts were left out because the current checks refuse them (a rule written after the draft): %s.' % (c['stale'], '; '.join('`%s` (%s)' % kv for kv in sorted(c['stale_why'].items()))) if c.get('stale') else ''), '',
         '## Sources and licences',
         'Each story and "why it matters" line was drafted by Gemini (%s) from the place\'s research text on the `research` branch (Wikipedia text, CC BY-SA 4.0, and the other hosts in `lib/allowed_sources.json`), and only from it: the checks refuse a number or a name that is not in that text, a story over 60 words and a why line over 40. A second model (%s) then read each story against the same text and passed it; the ones it flagged are not in this pull request. The judge and the writer share the research text, so an error in the source passes both.' % (', '.join(models) or 'n/a', ', '.join(jmodels) or 'n/a'), '',
         '## In this batch', '', '| place | id | story words | why words | writer | judge |', '|---|---|---|---|---|---|']
    L += ['| %s | `%s` | %d | %d | %s | %s |' % (d.get('name', d['id']), d['id'], words(d['story']), words(d['matters']), d.get('model', ''), d['judge'].get('model', '')) for d in chosen]
    L += ['', '## Flagged by the judge (not in this batch)']
    L += ['- `%s` %s: %s' % (i, r.get('name', ''), r.get('rejected', '')) for i, r in sorted(flagged.items())] or ['None.']
    ids = spot_ids(chosen); by = {d['id']: d for d in chosen}
    L += ['', '## 10-item spot check (`docs/PROMOTION.md`)', 'Read each against its research text (`research/<id>.md` on the `research` branch). More than one obviously wrong means the batch does not ship.', '']
    for i in ids: L += ['- [ ] **%s** (`%s`): %s %s' % (by[i].get('name', i), i, by[i]['story'], by[i]['matters']), '']
    return '\n'.join(L) + '\n'

def main():
    a = sys.argv[1:]
    if not a or a[0].startswith('--'): print(__doc__); sys.exit(2)
    opt = lambda k, d: a[a.index(k) + 1] if k in a else d
    data, n, out = opt('--data', 'data/places'), int(opt('--n', '25')), opt('--body', 'batch-body.md')
    a_dir = a[0]
    chosen, flagged, c = select(a[0], data, n, opt('--research', None)); print(json.dumps({k: v for k, v in c.items() if k != 'stale_why'}))
    for k, v in sorted(c['stale_why'].items()): print('left out (current checks):', k, '-', v)
    minimum = int(opt('--min', '1'))
    if len(chosen) < max(1, minimum): print('nothing qualifies' if not chosen else 'only %d qualify, fewer than --min %d' % (len(chosen), minimum)); sys.exit(3)
    tmp = tempfile.mkdtemp()
    try:
        for d in chosen: json.dump({k: d[k] for k in ('id', 'story', 'matters')}, open(os.path.join(tmp, d['id'] + '.json'), 'w'), ensure_ascii=False)
        done, skipped = promote_stories.promote(tmp, data)
    finally: shutil.rmtree(tmp, ignore_errors=True)
    if skipped: print('skipped by promote:', skipped)
    chosen = [d for d in chosen if d['id'] in done]
    root = os.path.dirname(os.path.dirname(os.path.abspath(data)))
    import oldstories
    old = oldstories.record(root, os.path.join(a_dir, 'judgeold')) if os.path.isdir(os.path.join(a_dir, 'judgeold')) else []   # older stories the judge passed get their record in the same pull request (#1438)
    print('older stories recorded:', len(old))
    if os.path.isdir(os.path.join(root, 'data', 'place_inputs')):   # #1301: a story enters with its provenance record (writer, judge, date); the gate fails a new story without one
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib')); import place_inputs
        pi = place_inputs.PlaceInputs(root)
        for d in chosen:
            try: title = json.load(open(os.path.join(data, d['id'] + '.json'), encoding='utf-8')).get('imgwiki')   # the page the story was written from (#1898)
            except (OSError, ValueError): title = None
            rev = None; art = article_of(opt('--research', None), d['id'])
            if art: title, rev = art   # the page whose text was read, not the one the place names
            rev = rev or source_revision(os.path.join(data, d['id'] + '.json'), title)
            pi.set_story(d['id'], d.get('model') or 'unknown', (d.get('judge') or {}).get('model') or 'unknown', title=title, rev=rev)
        pi.commit()
    open(out, 'w', encoding='utf-8').write(body(chosen, flagged, c))
    print('%d stories written into %s; body in %s' % (len(done), data, out))

if __name__ == '__main__': main()
