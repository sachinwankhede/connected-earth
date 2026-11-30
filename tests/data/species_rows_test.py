"""One file per species (#276 step 2): the folder reads back as the old table, pack never rewrites an existing row, and only a missing species gets a new row."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'build'))
import species

def row(latin, sid, **kw):
    return {'latin': latin, 'name': latin.upper(), 'tl': 2, 'wiki': latin, 'desc': 'd', 'ic': 'x', 'sid': sid, 'sk': 'taxon', **kw}

class Rows(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.root = self.d.name
        self.rows = os.path.join(self.root, 'data', 'species', 'rows'); os.makedirs(self.rows)
    def tearDown(self): self.d.cleanup()
    def test_row_path_uses_first_two_letters_of_sid(self):
        self.assertEqual(species.row_path('abies-balsamea', '/r'), '/r/ab/abies-balsamea.json')
    def test_table_reads_the_folder_like_the_old_file(self):
        a, b = row('Abies x', 'abies-x'), row('Zea y', 'zea-y', about='A.')
        for r in (b, a): species.write_row(r, self.rows)
        self.assertEqual(species.table(self.root), {'abies-x': a, 'zea-y': b})   # keyed by species id (#1013)
        self.assertEqual(list(species.table(self.root)), ['abies-x', 'zea-y'])   # sorted by id; by_name gives the Latin-name view
        self.assertEqual(list(species.by_name(species.table(self.root))), ['abies x', 'zea y'])
    def test_table_falls_back_to_the_old_file(self):
        os.makedirs(os.path.join(self.root, 'x')); r2 = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(r2.name, 'data', 'species')); json.dump({'a b': row('A b', 'a-b')}, open(os.path.join(r2.name, 'data', 'species', 'species.json'), 'w'))
        self.assertEqual(list(species.table(r2.name)), ['a-b']); r2.cleanup()
    def test_provenance_fields_do_not_reach_the_built_nodes(self):
        tab = {'a b': row('A b', 'a-b', src='legacy', at='2026-11-03')}
        node = species.join({'id': 'p', 'nodes': [{'id': 'n', 'sp': 'a-b', 'xh': 1}]}, tab)['nodes'][0]
        self.assertNotIn('src', node); self.assertNotIn('at', node)
        self.assertEqual(node['sid'], 'a-b')   # a species node keeps the id of its row (#1013)
        res = species.join({'id': 'p', 'nodes': [{'id': 'r', 'sp': 'rain', 'xh': 1}]}, {'rain': {'name': 'Rain', 'cat': 'rain', 'tl': 0, 'sid': 'rain', 'sk': 'resource'}})['nodes'][0]
        self.assertNotIn('sid', res)   # a resource has a concept id instead

class PackAndSplit(unittest.TestCase):
    """pack() and split() on a throwaway tree (the module's paths are pointed at it)."""
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); r = self.d.name
        self.keep = (species.ROOT, species.TABLE, species.ROWS, species.NODES, species.files)
        species.ROOT = r; species.TABLE = os.path.join(r, 'data', 'species', 'species.json'); species.ROWS = os.path.join(r, 'data', 'species', 'rows'); species.NODES = os.path.join(r, 'data', 'nodes', 'rows')
        os.makedirs(os.path.join(r, 'data', 'species')); os.makedirs(os.path.join(r, 'data', 'places'))
        self.place = os.path.join(r, 'data', 'places', 'p.json')
        species.files = lambda: iter([self.place])
        self.stdout = sys.stdout; sys.stdout = open(os.devnull, 'w')
    def tearDown(self):
        sys.stdout = self.stdout; species.ROOT, species.TABLE, species.ROWS, species.NODES, species.files = self.keep; self.d.cleanup()
    def node(self, i, latin, name):
        return {'id': i, 'latin': latin, 'name': name, 'tl': 2, 'xh': 1, 'wiki': latin, 'desc': 'd', 'ic': 'x'}
    def test_split_then_table_is_the_old_table(self):
        old = {'a b': row('A b', 'a-b'), 'c d': row('C d', 'c-d', about='x')}
        json.dump(old, open(species.TABLE, 'w')); species.split()
        self.assertFalse(os.path.exists(species.TABLE))
        self.assertEqual(species.table(), {v['sid']: {**v, 'src': 'legacy'} for v in old.values()})
    def test_pack_leaves_an_existing_row_alone_and_never_creates_one(self):   # #1214: a row is made whole by the species process, never by pack
        species.write_row(row('A b', 'a-b', name='Old name', src='legacy'))
        json.dump({'id': 'p', 'nodes': [self.node('n1', 'A b', 'Changed by a vote')]}, open(self.place, 'w'))
        species.pack()
        tab = species.by_name()
        self.assertEqual(tab['a b']['name'], 'Old name')                       # never re-voted
        slim = json.load(open(self.place))['nodes']
        self.assertEqual(slim[0]['name'], 'Changed by a vote')                  # the place keeps what differs from the row
        before = json.dumps(tab, sort_keys=True); species.pack()
        self.assertEqual(json.dumps(species.by_name(), sort_keys=True), before)  # safe to repeat
        json.dump({'id': 'p', 'nodes': [self.node('n1', 'A b', 'Changed by a vote'), self.node('n2', 'E f', 'New one')]}, open(self.place, 'w'))
        with self.assertRaises(SystemExit) as ex: species.pack()
        self.assertIn('data-addspecies', str(ex.exception)); self.assertIn('e f', str(ex.exception))
        self.assertNotIn('e f', species.by_name())                              # nothing was written
    def test_a_node_that_names_its_row_is_counted_under_that_row_whatever_name_it_holds(self):
        # #1088: a node without a Latin name was matched by its name, so dropping or changing that name made pack add a duplicate row
        os.makedirs(species.ROWS, exist_ok=True)
        species.write_row({'name': 'Rain', 'tl': 1, 'wiki': 'Rain', 'desc': 'd', 'ic': 'x', 'sid': 'rain', 'sk': 'resource', 'cat': 'water'}, os.path.join(species.ROOT, 'data', 'nodes', 'rows'))
        for name in (None, 'Heavy rain'):
            n = {'id': 'n1', 'sp': 'rain', 'xh': 1}
            if name: n['name'] = name
            json.dump({'id': 'p', 'nodes': [n]}, open(self.place, 'w')); species.pack()
            self.assertEqual(sorted(species.table()), ['rain'])
            self.assertEqual(json.load(open(self.place))['nodes'][0].get('name'), name)

if __name__ == '__main__': unittest.main()
