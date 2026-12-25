"""Tests for jobs/syncmain.py: every kind of clash the data jobs have produced, built as a small throwaway git repository.
Run: python3 -m unittest tests/sync_test.py   (or node --test tests/sync.test.mjs, which CI runs)"""
import json, os, shutil, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); SCRIPT = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'jobs', 'syncmain.py')

def git(cwd, *a, check=True):
    return subprocess.run(('git',) + a, cwd=cwd, capture_output=True, text=True, check=check)

class Repo:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix='synctest_')
        git(self.dir, 'init', '-q', '-b', 'main'); git(self.dir, 'config', 'user.email', 't@t'); git(self.dir, 'config', 'user.name', 't')
        for d in ('data', 'jobs'): os.makedirs(os.path.join(self.dir, d))
    def put(self, path, obj):
        p = os.path.join(self.dir, path); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w').write(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False))
    def get(self, path): return json.load(open(os.path.join(self.dir, path)))
    def exists(self, path): return os.path.exists(os.path.join(self.dir, path))
    def commit(self, msg): git(self.dir, 'add', '-A'); git(self.dir, 'commit', '-q', '-m', msg)
    def branch(self, name): git(self.dir, 'checkout', '-q', '-b', name)
    def checkout(self, name): git(self.dir, 'checkout', '-q', name)
    def merge_main(self, *opts): return git(self.dir, 'merge', '--no-edit', *opts, 'main', check=False)
    def sync(self):
        return subprocess.run([sys.executable, SCRIPT], cwd=self.dir, env=dict(os.environ, SYNC_ROOT=self.dir), capture_output=True, text=True)
    def cleanup(self): shutil.rmtree(self.dir, ignore_errors=True)

def place(**kw):
    e = {'id': 'p', 'name': 'P', 'story': None, 'nodes': [{'id': 'a', 'sp': 'x', 'xh': 1}], 'raw': [['a', 'b']], 'ev': {'a>b': ['g', 'x', 'y']}, 'tip': {'id': 'a'}}
    e.update(kw); return e

class SyncTests(unittest.TestCase):
    def setUp(self): self.r = Repo(); self.addCleanup(self.r.cleanup)

    def start(self, files):
        for p, o in files.items(): self.r.put(p, o)
        self.r.commit('base'); self.r.branch('feature'); self.r.checkout('main')

    def promote(self):
        # main promotes the place in the same file: the stage key is dropped and the place is rewritten (packing, story, photo...)
        self.r.put('data/places/p.json', {'id': 'p', 'name': 'Promoted', 'story': 'S', 'imgwiki': 'I', 'level': 'local', 'sources': [{'t': 'x'}] * 5, 'nodes': [{'id': 'zz', 'sp': 'q', 'xh': 9}] * 6, 'raw': [], 'ev': {}})
        self.r.commit('promote')

    def test_slimmed_place_on_main_and_a_story_on_the_branch(self):
        # #256: main moved the evidence into data/diets/ (the place has no ev any more); a branch from before only added a story
        self.start({'data/places/p.json': place()})
        self.r.checkout('feature'); self.r.put('data/places/p.json', place(story='A story.')); self.r.commit('story')
        self.r.checkout('main'); self.r.put('data/places/p.json', place(ev={})); self.r.commit('strip ev')
        self.r.checkout('feature'); self.assertNotEqual(self.r.merge_main().returncode, 0)
        out = self.r.sync(); self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        e = self.r.get('data/places/p.json'); self.assertEqual(e['story'], 'A story.'); self.assertEqual(e['ev'], {})   # the story is kept, the evidence stays in the table

    def test_both_sides_change_the_source_list_and_both_changes_stay(self):
        # 22 Dec: a finder run added the place's own Wikipedia article; a date batch on main stamped read days on the other entries: the article must not be lost
        G = {'title': 'GBIF', 'at': 'unknown'}
        self.start({'data/places/p.json': place(sources=[G])})
        self.r.checkout('feature'); self.r.put('data/places/p.json', place(sources=[{'title': 'Wikipedia: P', 'rev': 5}, G], imgwiki='P State Park')); self.r.commit('finder')
        self.r.checkout('main'); self.r.put('data/places/p.json', place(sources=[{'title': 'GBIF', 'at': '2026-12-22'}], nodes=[{'id': 'a', 'sp': 'x', 'xh': 1}, {'id': 'c', 'sp': 'z'}])); self.r.commit('date batch')
        self.r.checkout('feature'); self.assertNotEqual(self.r.merge_main().returncode, 0)
        out = self.r.sync(); self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        e = self.r.get('data/places/p.json'); self.assertEqual([x['title'] for x in e['sources']], ['Wikipedia: P', 'GBIF']); self.assertEqual(e['sources'][1]['at'], '2026-12-22'); self.assertEqual(e['imgwiki'], 'P State Park')

    def test_two_add_runs_record_picture_attempts(self):
        f = 'photos/places_tried.json'
        self.start({f: {'a': {'commons': '2026-12-01'}, 'done': {'nearby': '2026-12-01'}}})
        self.r.checkout('feature'); self.r.put(f, {'a': {'commons': '2026-12-20'}, 'done': {'nearby': '2026-12-01'}, 'new1': {'commons': '2026-12-25'}}); self.r.commit('one')
        self.r.checkout('main'); self.r.put(f, {'a': {'commons': '2026-12-01', 'nearby': '2026-12-21'}, 'new2': {'commons': '2026-12-25'}}); self.r.commit('two')
        self.r.checkout('feature'); self.assertNotEqual(self.r.merge_main().returncode, 0)
        out = self.r.sync(); self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(self.r.get(f), {'a': {'commons': '2026-12-20', 'nearby': '2026-12-21'}, 'new1': {'commons': '2026-12-25'}, 'new2': {'commons': '2026-12-25'}})

    def test_two_branches_add_prey_to_the_same_consumer(self):
        f = 'data/diets/wo/wolf.json'
        self.start({f: {'sid': 'wolf', 'prey': {'deer': {'ev': ['g'], 'k': 'e'}}}})
        self.r.checkout('feature'); self.r.put(f, {'sid': 'wolf', 'prey': {'deer': {'ev': ['g'], 'k': 'e'}, 'elk': {'ev': ['gg'], 'k': 'e', 'src': 'job-a'}}}); self.r.commit('elk')
        self.r.checkout('main'); self.r.put(f, {'sid': 'wolf', 'prey': {'deer': {'ev': ['g'], 'k': 'e'}, 'moose': {'ev': ['ga'], 'k': 'e', 'src': 'job-b'}}}); self.r.commit('moose')
        self.r.checkout('feature'); self.assertNotEqual(self.r.merge_main().returncode, 0)
        out = self.r.sync(); self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(sorted(self.r.get(f)['prey']), ['deer', 'elk', 'moose'])

    def test_repack_on_branch_new_story_on_main(self):
        self.start({'data/places/p.json': place()})
        self.r.checkout('feature'); self.r.put('data/places/p.json', place(nodes=[{'id': 'a', 'sp': 'x', 'xh': 1, 'no': ['tl']}])); self.r.commit('repack')
        self.r.checkout('main'); self.r.put('data/places/p.json', place(story='A story.')); self.r.commit('story')
        self.r.checkout('feature'); self.assertNotEqual(self.r.merge_main().returncode, 0)
        out = self.r.sync(); self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        e = self.r.get('data/places/p.json'); self.assertEqual(e['story'], 'A story.'); self.assertEqual(e['nodes'], place()['nodes'])   # main's story and main's web

    def test_branch_rebuilt_web_is_kept_while_main_changes_the_rest(self):
        self.start({'data/places/p.json': place(stage='pilot')})
        new = {'raw': [['a', 'c']], 'ev': {'a>c': ['gg', 'x', 'z']}, 'nodes': [{'id': 'a', 'sp': 'x', 'xh': 1}, {'id': 'c', 'sp': 'z', 'xh': 2}], 'tip': {'id': 'c'}}
        self.r.checkout('feature'); self.r.put('data/places/p.json', place(stage='pilot', **new)); self.r.commit('regen')
        self.r.checkout('main'); self.r.put('data/places/p.json', place(stage='pilot', imgwiki='Photo', nodes=[{'id': 'a', 'sp': 'x', 'xh': 1, 'no': ['tl']}])); self.r.commit('photo and repack')
        self.r.checkout('feature'); self.assertNotEqual(self.r.merge_main().returncode, 0)
        out = self.r.sync(); self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        e = self.r.get('data/places/p.json')
        self.assertEqual(e['raw'], new['raw']); self.assertEqual(e['tip'], new['tip']); self.assertEqual(e['imgwiki'], 'Photo')

    def test_promotion_on_main_stands_when_branch_only_repacked(self):
        self.start({'data/places/p.json': place(stage='pilot')})
        self.r.checkout('feature'); self.r.put('data/places/p.json', place(stage='pilot', nodes=[{'id': 'a', 'sp': 'x', 'xh': 1, 'no': ['tl']}])); self.r.commit('repack')
        self.r.checkout('main'); self.promote()
        self.r.checkout('feature'); self.assertNotEqual(self.r.merge_main().returncode, 0)
        out = self.r.sync(); self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        e = self.r.get('data/places/p.json'); self.assertNotIn('stage', e); self.assertEqual(e['name'], 'Promoted')

    def test_promotion_on_main_keeps_the_branch_web_when_branch_rebuilt_the_place(self):
        self.start({'data/places/p.json': place(stage='pilot')})
        self.r.checkout('feature'); self.r.put('data/places/p.json', place(stage='pilot', raw=[['a', 'c']])); self.r.commit('regen')
        self.r.checkout('main'); self.promote()
        self.r.checkout('feature'); self.r.merge_main()
        out = self.r.sync(); self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        e = self.r.get('data/places/p.json'); self.assertNotIn('stage', e); self.assertEqual(e['raw'], [['a', 'c']])

    def test_names_are_unioned(self):
        self.start({'jobs/names.json': {'a': None, 'b': 'B'}})
        self.r.checkout('feature')
        self.r.put('jobs/names.json', {'a': None, 'b': 'B', 'c': 'C'})
        self.r.put('data/places/of.json', place(id='of', stage='pilot')); self.r.commit('feature')
        self.r.checkout('main')
        self.r.put('jobs/names.json', {'a': 'A', 'b': 'B', 'd': 'D'})
        self.r.put('data/places/om.json', place(id='om', stage='pilot')); self.r.commit('main')
        self.r.checkout('feature'); self.assertNotEqual(self.r.merge_main().returncode, 0)
        out = self.r.sync(); self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(self.r.get('jobs/names.json'), {'a': 'A', 'b': 'B', 'c': 'C', 'd': 'D'})

    def test_other_files_always_need_a_person(self):
        self.start({'docs/notes.md': 'base\n'})
        self.r.checkout('feature'); self.r.put('docs/notes.md', 'feature\n'); self.r.commit('f')
        self.r.checkout('main'); self.r.put('docs/notes.md', 'main\n'); self.r.commit('m')
        self.r.checkout('feature'); self.r.merge_main()
        out = self.r.sync(); self.assertEqual(out.returncode, 1); self.assertIn('docs/notes.md', out.stdout)

if __name__ == '__main__': unittest.main()
