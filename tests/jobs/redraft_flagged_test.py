import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('lib', 'jobs'): sys.path.insert(0, os.path.join(ROOT, d))
import ai_task, gemini_stories


def put(root, path, obj='{}'):
    f = os.path.join(root, path); os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, 'w') as h: h.write(obj)


class T(unittest.TestCase):
    def test_a_flagged_draft_gets_exactly_one_fresh_attempt(self):
        with tempfile.TemporaryDirectory() as d:
            data, research, out = (os.path.join(d, n) for n in ('data', 'research', 'out'))
            put(data, 'p.json', json.dumps({'id': 'p', 'name': 'P'})); put(research, 'research/p.md', '## 4. Wikipedia text\n### P\ntext')
            todo = lambda: [t[0] for t in gemini_stories.todo(research, out, False, data_dir=data)]
            put(out, 'p.json'); self.assertEqual(todo(), [])   # drafted and not flagged: left alone
            put(out, 'judge/rejected/p.json'); self.assertEqual(todo(), ['p'])
            ai_task.Stories().replace('p', out)
            self.assertFalse(os.path.exists(os.path.join(out, 'p.json')))
            self.assertFalse(os.path.exists(os.path.join(out, 'judge', 'rejected', 'p.json')))
            put(out, 'p.json'); put(out, 'judge/rejected/p.json')   # the new draft is flagged too
            self.assertEqual(todo(), [])


if __name__ == '__main__':
    unittest.main()
