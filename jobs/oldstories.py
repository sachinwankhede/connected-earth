#!/usr/bin/env python3
"""jobs/oldstories.py: gather the older main stories for the judge (#1438, #1662).
A place with a story and a why-it-matters text but no story record (nobody recorded how it was made or checked) is written to <dir>/stories/<id>.json, and the English Wikipedia text of its own source page (the Wikipedia entry of its `sources`) to <dir>/research/<id>.md, read-only through lib/wm.py. The judge task `judgeold` of jobs/ai_task.py then reads each story against that text. No key is used here; a place whose source page cannot be read is listed and left out, never guessed.
Usage: oldstories.py <dir> [--max 50] [--judged <dir of verdicts>]"""
import json, os, sys, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for d in ('lib', 'build', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))

def wiki_title(place, st=None):
    """The title of the story's own source page (its record `from`), else the place's first dated Wikipedia source page, or None."""
    u = str(((st or {}).get('from') or {}).get('src') or '')
    if u.startswith('https://en.wikipedia.org/wiki/'): return urllib.parse.unquote(u.split('/wiki/', 1)[1].split('#')[0]).replace('_', ' ')
    for s in place.get('sources') or []:
        u = str(s.get('url') or '')
        if u.startswith('https://en.wikipedia.org/wiki/') and s.get('at') != 'unknown': return urllib.parse.unquote(u.split('/wiki/', 1)[1].split('#')[0]).replace('_', ' ')
    return None

def record(root, judged):
    """Write the story record of every older story the judge passed (#1438, #1662): {at: the verdict's day, writer: 'unknown', judge, and the `from` it already had}. Only when the story and why text are still exactly the ones judged; a flagged or unjudged story gets nothing. -> the ids recorded."""
    import place_inputs
    pi = place_inputs.PlaceInputs(root); done = []
    for pid, e, st in todo(root):
        try: v = json.load(open(os.path.join(judged, pid + '.json'), encoding='utf-8'))
        except (OSError, ValueError): continue
        if v.get('verdict') != 'ok' or v.get('story') != e.get('story') or v.get('matters') != e.get('matters') or not v.get('model') or not v.get('at'): continue
        rec = {'at': str(v['at'])[:10], 'writer': 'unknown', 'judge': v['model']}
        if (st or {}).get('from'): rec['from'] = st['from']
        pi.recs.setdefault(pid, {})['story'] = rec; done.append(pid)
    if done: pi.commit()
    return done

def todo(root):
    """-> [(id, place, story record)] places with a story and matters and no record of how it was made: main first, then pilot (#2122: a pilot story is checked before the place can be promoted)."""
    import place_inputs
    recs = place_inputs.PlaceInputs(root).recs
    out = []
    for pid, e in place_inputs.places(root):
        st = (recs.get(pid) or {}).get('story')
        if e.get('story') and e.get('matters') and (not st or set(st) <= {'from', 'noArticle'}): out.append((pid, e, st))   # a record with only the source page still has no record of how it was made (the P6 rule of lib/place_inputs.py)
    return sorted(out, key=lambda x: x[1].get('stage') == 'pilot')

def page_text(get, title):
    d = get('https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&prop=extracts&explaintext=1&titles=' + urllib.parse.quote(title))
    for p in (((d or {}).get('query') or {}).get('pages') or {}).values():
        if 'missing' not in p and p.get('extract'): return p['extract']
    return None

def gather(root, out, get, cap=50, judged=None):
    """Writes the files; -> (written ids, [(id, why left out)])."""
    os.makedirs(os.path.join(out, 'stories'), exist_ok=True); os.makedirs(os.path.join(out, 'research'), exist_ok=True)
    done, left = [], []
    for pid, e, st in todo(root):
        if len(done) >= cap: break
        if os.path.exists(os.path.join(out, 'stories', pid + '.json')): continue
        if judged and any(os.path.exists(os.path.join(judged, *x, pid + '.json')) for x in ((), ('rejected',))): continue   # already judged by an earlier run: the next run takes the next ones
        t = wiki_title(e, st)
        if not t: left.append((pid, 'no dated Wikipedia source page')); continue
        txt = page_text(get, t)
        if not txt: left.append((pid, 'the page %r could not be read' % t)); continue
        json.dump({'id': pid, 'name': e.get('name', pid), 'story': e['story'], 'matters': e['matters'], 'page': t}, open(os.path.join(out, 'stories', pid + '.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        open(os.path.join(out, 'research', pid + '.md'), 'w', encoding='utf-8').write(txt); done.append(pid)
    return done, left

if __name__ == '__main__':
    import wm
    argv = sys.argv[1:]; opt = {}
    for k in ('--max', '--judged'):
        if k in argv: i = argv.index(k); opt[k] = argv[i + 1]; del argv[i:i + 2]
    done, left = gather(ROOT, argv[0], wm.get, int(opt.get('--max', 50)), opt.get('--judged'))
    print('%d stories gathered, %d left out' % (len(done), len(left))); [print('  left out: %s (%s)' % x) for x in left]
