#!/usr/bin/env python3
"""jobs/oldstories.py and the judgeold task (#1438): places with a story and no record are gathered (main first, then pilot), a page that cannot be read is left out, and the judge task reads what was gathered."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import oldstories, ai_task

def get(url): return {'query': {'pages': {'1': {'extract': 'Park text.'}}}} if 'Good' in url else {'query': {'pages': {'2': {'missing': ''}}}}

class OldStories(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); os.makedirs(os.path.join(self.d, 'data', 'places')); os.makedirs(os.path.join(self.d, 'data', 'places_inputs'))
        def w(pid, title='Good_Park', story='A story.', stage=None, at='2026-12-01'):
            p = {'id': pid, 'name': pid, 'nodes': [], 'story': story, 'matters': 'It matters.', 'sources': [{'title': 'Wikipedia: x', 'url': 'https://en.wikipedia.org/wiki/' + title, 'at': at}]}
            if stage: p['stage'] = stage
            json.dump(p, open(os.path.join(self.d, 'data', 'places', pid + '.json'), 'w'))
        w('a'); w('nopage', 'Gone_Park'); w('pilot', stage='pilot'); w('nostory', story=''); w('undated', at='unknown')
        self.ids = None
    def test_gather_and_judge_items(self):
        import place_inputs
        os.makedirs(os.path.join(self.d, *place_inputs.DIR), exist_ok=True)
        json.dump({'story': {'at': '2026-12-01', 'writer': 'w', 'judge': 'j'}}, open(os.path.join(self.d, *place_inputs.DIR, 'recorded.json'), 'w'))
        json.dump({'id': 'recorded', 'name': 'r', 'nodes': [], 'story': 's', 'matters': 'm', 'sources': [{'title': 'W', 'url': 'https://en.wikipedia.org/wiki/Good_Park', 'at': '2026-12-01'}]}, open(os.path.join(self.d, 'data', 'places', 'recorded.json'), 'w'))
        json.dump({'story': {'from': {'src': 'https://en.wikipedia.org/wiki/Good_Park', 'at': '2026-12-01'}}}, open(os.path.join(self.d, *place_inputs.DIR, 'fromonly.json'), 'w'))   # a record with only the source page still counts as no record
        json.dump({'id': 'fromonly', 'name': 'f', 'nodes': [], 'story': 's', 'matters': 'm', 'sources': []}, open(os.path.join(self.d, 'data', 'places', 'fromonly.json'), 'w'))
        out = tempfile.mkdtemp(); done, left = oldstories.gather(self.d, out, get)
        self.assertEqual(sorted(done), ['a', 'fromonly', 'pilot']); self.assertEqual(done[-1], 'pilot')   # pilot last, not without a story, not already recorded
        self.assertEqual(sorted(x[0] for x in left), ['nopage', 'undated'])
        v = tempfile.mkdtemp(); os.makedirs(os.path.join(v, 'rejected')); json.dump({}, open(os.path.join(v, 'rejected', 'a.json'), 'w'))   # an earlier run flagged a: the next run does not gather it again
        out2 = tempfile.mkdtemp(); done2, _ = oldstories.gather(self.d, out2, get, 50, v); self.assertEqual(done2, ['fromonly', 'pilot'])
        its = ai_task.JudgeOld().items(out, tempfile.mkdtemp(), False)
        self.assertEqual([i.id for i in its], ['a', 'fromonly', 'pilot']); self.assertIn('SOURCE TEXT:\nPark text.', its[0].text)

    def test_a_pass_is_recorded_only_for_the_judged_text(self):
        import place_inputs
        os.makedirs(os.path.join(self.d, *place_inputs.DIR), exist_ok=True)
        v = tempfile.mkdtemp()
        ok = {'verdict': 'ok', 'story': 'A story.', 'matters': 'It matters.', 'model': 'm', 'at': '2026-12-21T12:00:00+00:00'}
        json.dump(ok, open(os.path.join(v, 'a.json'), 'w'))
        json.dump(dict(ok, story='Another story.'), open(os.path.join(v, 'pilot.json'), 'w'))   # the story changed since it was judged
        self.assertEqual(oldstories.record(self.d, v), ['a'])
        self.assertEqual(place_inputs.PlaceInputs(self.d).recs['a']['story'], {'at': '2026-12-21', 'writer': 'unknown', 'judge': 'm'})
        self.assertEqual(oldstories.record(self.d, v), [])

if __name__ == '__main__': unittest.main()
