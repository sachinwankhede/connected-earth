#!/usr/bin/env python3
"""lib/rows.py (#1214): the row writer. add, update and delete each refuse what the data rules forbid and write nothing when they refuse; a delete never leaves a place pointing at a row that is gone.
A deliberately bad write for each rule is refused here, so a rule cannot be dropped without a test failing."""
import json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('build', 'jobs', 'lib'): sys.path.insert(0, os.path.join(ROOT, d))
import rows as R, creation_ledger as cl


def w(root, rel, obj, **kw):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(json.dumps(obj, **kw))


def row(sid, name, wiki, sk='taxon', **kw):
    r = {'latin': kw.pop('latin', sid.replace('-', ' ') if sk != 'resource' else ''), 'name': name, 'tl': 2, 'wiki': wiki, 'desc': 'd', 'descFrom': {'rule': 'legacy'}, 'ic': 'x', 'sid': sid, 'sk': sk, 'about': 'About.'}
    if sk == 'resource': r['cat'] = kw.pop('cat', 'abiotic')
    r.update(kw); return r


def build(root):
    """ten species rows used by the place p1, a coyote, two resource rows, one place with all of them"""
    sp = ['ss%02d-x' % i for i in range(10)]
    for i, sid in enumerate(sp): w(root, 'data/species/rows/%s/%s.json' % (sid[:2], sid), row(sid, 'Species %d' % i, 'Species page %d' % i, latin='Specius n%d' % i), indent=1)
    w(root, 'data/species/rows/ca/canis-latrans.json', row('canis-latrans', 'Coyote', 'Coyote', latin='Canis latrans'), separators=(',', ':'))
    w(root, 'data/species/rows/ca/canis-lupus.json', row('canis-lupus', 'Gray wolf', 'Wolf', latin='Canis lupus'), separators=(',', ':'))
    w(root, 'data/nodes/rows/su/sunlight.json', row('sunlight', 'Sunlight', 'Sunlight', sk='resource'), indent=1)
    w(root, 'data/nodes/rows/su/sunbeam.json', row('sunbeam', 'Sunbeam', 'Sunbeam', sk='resource'), indent=1)
    w(root, 'data/nodes/rows/fu/fungi.json', row('fungi', 'Fungi', 'Fungi', sk='resource', cat='decomp'), indent=1)
    nodes = [{'id': 'n%d' % i, 'sp': s} for i, s in enumerate(sp)] + [{'id': 'nco', 'sp': 'canis-latrans'}, {'id': 'nsu', 'sp': 'sunlight'}, {'id': 'nfu', 'sp': 'fungi'}]
    raw = [['n%d' % i, 'n0'] for i in range(1, 10)] + [['nco', 'n0'], ['nsu', 'n0', 'r'], ['nfu', 'n0', 'r']]
    w(root, 'data/places/p1.json', {'id': 'p1', 'name': 'Park One', 'imgwiki': 'Park One Image', 'tip': {'id': 'n0'}, 'nodes': nodes, 'raw': raw, 'ev': {}}, indent=1)
    w(root, 'data/journeys/j.json', {'ends': []})


def put_tax(root, tax):
    """Test fixture (#1802 stage 2c): give each species id its GBIF match as the row's own `tax`; a row file that is not there yet is made with just the id, the kind and the match."""
    for sid, t in tax.items():
        p = os.path.join(root, 'data', 'species', 'rows', sid[:2], sid + '.json'); os.makedirs(os.path.dirname(p), exist_ok=True)
        r = json.load(open(p)) if os.path.exists(p) else {'sid': sid, 'sk': 'taxon'}
        json.dump(dict(r, tax=t), open(p, 'w'))

def put_cons(root, cons):
    """Test fixture (#1802 stage 3): give each species id its conservation status as the row's own `cons`; a row file that is not there yet is made with just the id, the kind and the status."""
    for sid, c in cons.items():
        p = os.path.join(root, 'data', 'species', 'rows', sid[:2], sid + '.json'); os.makedirs(os.path.dirname(p), exist_ok=True)
        r = json.load(open(p)) if os.path.exists(p) else {'sid': sid, 'sk': 'taxon'}
        json.dump(dict(r, cons=c), open(p, 'w'))


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); build(self.d); self.ledger = cl.Ledger('rows', self.d); self.rows = R.Rows(self.d, self.ledger)

    def read(self, rel): return json.load(open(os.path.join(self.d, rel)))

    def exists(self, rel): return os.path.exists(os.path.join(self.d, rel))

    def refused(self, res, code):
        self.assertEqual(res['status'], 'refused', res); self.assertEqual(res['reason'], code, res)


class Add(Base):
    def test_a_whole_row_is_written_in_the_folder_of_its_kind(self):
        self.assertEqual(self.rows.add(row('felis-catus', 'Cat', 'Cat page', latin='Felis catus'))['status'], 'added')
        self.assertTrue(self.exists('data/species/rows/fe/felis-catus.json'))
        self.assertEqual(self.rows.add(row('rain', 'Rain', 'Rain page', sk='resource', cat='abiotic'))['status'], 'added')
        self.assertTrue(self.exists('data/nodes/rows/ra/rain.json') and not self.exists('data/species/rows/ra/rain.json'))   # R9

    def test_r1_one_page_one_row_per_kind(self):
        self.refused(self.rows.add(row('canis-x', 'Other', 'coyote', latin='Canis x')), 'R1')
        self.assertFalse(self.exists('data/species/rows/ca/canis-x.json'))

    def test_a_page_is_one_row_across_kinds_and_never_a_place(self):
        self.refused(self.rows.add(row('sunlightus', 'Sunny', 'Sunlight', latin='Sunlightus')), 'I3')
        self.refused(self.rows.add(row('park-one', 'Park', 'park one', sk='resource')), 'I4')
        self.refused(self.rows.add(row('park-img', 'Parkimg', 'Park One Image', sk='resource')), 'I4')

    def test_r5a_no_name_another_row_holds(self):
        self.refused(self.rows.add(row('canis-y', 'coyote', 'Other page', latin='Canis y')), 'R5a')
        self.refused(self.rows.add(row('canis-z', 'Grey wolf', 'Other page 2', latin='Canis z')), 'R5a')   # gray and grey are one name
        self.assertEqual(self.rows.add(row('canis-w', 'Coyote', 'Other page 3', sk='resource')) ['status'], 'added')   # another kind may share the word

    def test_r8_a_row_arrives_with_a_summary(self):
        self.refused(self.rows.add(row('felis-catus', 'Cat', 'Cat page', latin='Felis catus', about='')), 'R8')

    def test_shape_and_kind_rules(self):
        self.refused(self.rows.add(row('canis-latrans', 'New', 'New page', latin='Canis latrans')), 'shape')   # the id is taken
        self.refused(self.rows.add(row('Wrong Id', 'Cat', 'Cat page', latin='Felis catus')), 'shape')   # not an id; an id no longer follows the name (#1706)
        self.refused(self.rows.add(row('rain', 'Rain', 'Rain page', sk='resource', cat='biotic')), 'R9')
        self.refused(self.rows.add(row('thing', 'Thing', 'Thing page', sk='plant')), 'kind')
        bare = row('felis-catus', 'Cat', 'Cat page', latin='Felis catus'); del bare['desc']
        self.refused(self.rows.add(bare), 'shape')

    def test_a_refusal_writes_nothing_and_a_dry_run_writes_nothing(self):
        self.assertEqual(self.rows.add(row('felis-catus', 'Cat', 'Cat page', latin='Felis catus'), dry=True)['status'], 'added')
        self.assertFalse(self.exists('data/species/rows/fe/felis-catus.json'))
        self.assertNotIn('felis-catus', self.rows.tab)

    def test_a_refusal_is_logged_with_the_rule(self):
        self.rows.add(row('canis-x', 'Other', 'coyote', latin='Canis x'))
        led = cl.Ledger('rows', self.d).get('add:canis-x')
        self.assertEqual(led['reason'], 'R1'); self.assertIn('canis-latrans', led['steps']['check']['detail'])


class Update(Base):
    def test_a_rename_keeps_the_file_style(self):
        self.assertEqual(self.rows.update('canis-latrans', {'name': 'American coyote'})['status'], 'updated')
        self.assertEqual(self.read('data/species/rows/ca/canis-latrans.json')['name'], 'American coyote')
        self.assertFalse(open(os.path.join(self.d, 'data/species/rows/ca/canis-latrans.json')).read().startswith('{\n'))   # a compact file stays compact
        self.rows.update('ss00-x', {'name': 'Renamed'}); self.assertTrue(open(os.path.join(self.d, 'data/species/rows/ss/ss00-x.json')).read().startswith('{\n "'))   # an indented file stays indented

    def test_r5a_a_rename_onto_another_rows_name_is_refused(self):
        self.refused(self.rows.update('canis-latrans', {'name': 'Gray wolf'}), 'R5a')
        self.refused(self.rows.update('canis-latrans', {'name': 'Grey Wolf'}), 'R5a')
        self.assertEqual(self.read('data/species/rows/ca/canis-latrans.json')['name'], 'Coyote')
        self.assertEqual(self.rows.update('canis-latrans', {'name': 'COYOTE'})['status'], 'updated')   # a row's own name is not another row's

    def test_r1_a_page_change_onto_another_rows_page_is_refused(self):
        self.refused(self.rows.update('canis-latrans', {'wiki': 'wolf'}), 'R1')
        self.refused(self.rows.update('canis-latrans', {'wiki': 'Sunlight'}), 'I3')
        self.refused(self.rows.update('canis-latrans', {'wiki': 'Park One'}), 'I4')

    def test_r12_an_id_never_changes_and_the_kind_does_not_change_except_group_to_taxon(self):
        self.refused(self.rows.update('canis-latrans', {'sid': 'canis-x'}), 'R12')
        self.refused(self.rows.update('canis-latrans', {'sk': 'resource', 'cat': 'abiotic'}), 'kind')
        self.refused(self.rows.update('sunlight', {'sk': 'taxon'}), 'kind')
        self.rows.add(row('grp', 'Group', 'Group page', sk='group', latin='Grp'))
        self.assertEqual(self.rows.update('grp', {'sk': 'taxon'})['status'], 'updated')   # R4a: a group becomes a genus row
        self.assertEqual(self.rows.update('canis-latrans', {'sk': 'group'})['status'], 'updated')   # 17 Dec, #1600: a taxon row that is really a group (Termite, Bamboo) becomes one, and back

    def test_a_taxon_row_becomes_a_group_under_every_group_rule_and_loses_its_taxonomy(self):
        for n, o in (('taxonomy_manual.json', {'note': 'x'}), ('taxonomy_review.json', {})):
            w(self.d, 'data/species/' + n, {'canis-latrans': o, 'other': o}, indent=1)
        self.rows.update('canis-latrans', {'tax': {'key': 1, 'src': 'gbif', 'at': '2026-12-19'}})
        self.rows.add(row('termites', 'Termite', 'Termite', latin='Isoptera'))
        self.assertEqual(self.rows.update('termites', {'sk': 'group', 'cat': 'abiotic'})['reason'], 'R9')   # a group has no cat
        self.assertEqual(self.rows.update('canis-latrans', {'sk': 'group', 'name': 'Coyote'})['status'], 'updated')
        self.rows.add(row('twin', 'Twin', 'Twin page', latin='Twin x')); self.rows.add(row('twin-g', 'Twin', 'Twin g', sk='group', latin='Twin g'))
        self.refused(self.rows.update('twin', {'sk': 'group'}), 'R5a')   # a name another group holds
        for n in ('taxonomy_manual.json', 'taxonomy_review.json'):
            self.assertEqual(sorted(json.load(open(os.path.join(self.d, 'data/species', n)))), ['other'], n)
        self.assertNotIn('tax', self.rows.tab['canis-latrans'])   # its own match went with the kind (#1802)
        self.assertEqual(self.rows.update('canis-latrans', {'sk': 'taxon'})['status'], 'updated')   # back; the dry run writes nothing
        self.rows.update('canis-latrans', {'tax': {'key': 1, 'src': 'gbif', 'at': '2026-12-19'}})
        self.assertEqual(self.rows.update('canis-latrans', {'sk': 'group'}, dry=True)['status'], 'updated')
        self.assertEqual(self.rows.tab['canis-latrans']['tax']['key'], 1)

    def test_a_taxon_row_found_under_another_latin_name_loses_its_old_taxonomy_but_a_dry_run_and_a_hand_entry_do_not(self):
        for n in ('taxonomy_review.json', 'taxonomy_manual.json'):
            w(self.d, 'data/species/' + n, {'canis-latrans': {'key': 1}, 'other': {'key': 2}}, indent=1)
        self.rows.update('canis-latrans', {'tax': {'key': 1, 'src': 'gbif', 'at': '2026-12-19'}}); self.rows.reload()
        self.assertEqual(self.rows.update('canis-latrans', {'latin': 'Canis latrans x'}, dry=True)['status'], 'updated')
        self.assertEqual(self.rows.tab['canis-latrans']['tax']['key'], 1)   # a dry run keeps it
        self.assertEqual(self.rows.update('canis-latrans', {'latin': 'Canis latrans x'})['status'], 'updated')
        self.assertNotIn('tax', self.rows.tab['canis-latrans'])
        for n, left in (('taxonomy_review.json', ['other']), ('taxonomy_manual.json', ['canis-latrans', 'other'])):
            self.assertEqual(sorted(json.load(open(os.path.join(self.d, 'data/species', n)))), left, n)
        self.assertEqual(json.load(open(os.path.join(self.d, 'data/species/taxonomy_renamed.json'))), {'canis-latrans': [1]})   # the old key is kept for the area evidence rule (#1760)
        self.rows.update('canis-latrans', {'latin': 'Canis latrans y'}); self.assertEqual(json.load(open(os.path.join(self.d, 'data/species/taxonomy_renamed.json'))), {'canis-latrans': [1]})   # nothing new to keep: the entry is gone

    def test_a_row_loses_its_tax_when_it_becomes_a_group_or_is_renamed_and_null_removes_it(self):   # #1802
        t = {'key': 1, 'src': 'gbif', 'at': '2026-12-19'}
        self.assertEqual(self.rows.update('canis-latrans', {'tax': t})['status'], 'updated'); self.assertEqual(self.rows.tab['canis-latrans']['tax'], t)
        self.assertEqual(self.rows.update('canis-latrans', {'name': 'Prairie wolf'})['status'], 'updated'); self.assertEqual(self.rows.tab['canis-latrans']['tax'], t)   # an unrelated change keeps it
        self.assertEqual(self.rows.update('canis-latrans', {'latin': 'Canis latrans x'})['status'], 'updated'); self.assertNotIn('tax', self.rows.tab['canis-latrans'])   # matched again
        self.assertEqual(self.rows.update('canis-latrans', {'tax': t})['status'], 'updated')
        self.assertEqual(self.rows.update('canis-latrans', {'tax': None})['status'], 'updated'); self.assertNotIn('tax', json.load(open(os.path.join(self.d, 'data/species/rows/ca/canis-latrans.json'))))
        self.rows.update('canis-latrans', {'tax': t}); self.assertEqual(self.rows.update('canis-latrans', {'sk': 'group', 'name': 'Coyote group'})['status'], 'updated'); self.assertNotIn('tax', self.rows.tab['canis-latrans'])

    def test_a_row_loses_its_status_with_its_kind_or_name_and_the_file_entry_goes_too(self):   # #1802 stage 3
        c = {'c': 'LC', 'q': 'Q1', 'at': '2026-12-18'}
        self.rows.update('canis-latrans', {'cons': c}); self.rows.update('canis-latrans', {'name': 'Prairie wolf'}); self.assertEqual(self.rows.tab['canis-latrans']['cons'], c)
        self.assertEqual(self.rows.update('canis-latrans', {'latin': 'Canis latrans x'}, dry=True)['status'], 'updated'); self.assertEqual(self.rows.tab['canis-latrans']['cons'], c)
        self.assertEqual(self.rows.update('canis-latrans', {'latin': 'Canis latrans x'})['status'], 'updated')
        self.assertNotIn('cons', self.rows.tab['canis-latrans'])

    def test_an_update_checks_only_what_it_changes(self):
        # a row that already shares a name (an old fault) can still get a new summary: the fix is never blocked by the old fault
        w(self.d, 'data/species/rows/ca/canis-twin.json', row('canis-twin', 'Coyote', 'Twin page', latin='Canis twin'), separators=(',', ':')); self.rows.reload()
        self.assertEqual(self.rows.update('canis-twin', {'about': 'New text.'})['status'], 'updated')
        self.refused(self.rows.update('canis-twin', {'name': 'Gray wolf'}), 'R5a')
        self.refused(self.rows.update('canis-twin', {'about': ''}), 'R8')

    def test_unchanged_unknown_and_not_editable(self):
        self.assertEqual(self.rows.update('canis-latrans', {'name': 'Coyote'})['status'], 'unchanged')
        self.refused(self.rows.update('no-such', {'name': 'X'}), 'shape')
        self.refused(self.rows.update('canis-latrans', {'bogus': 1}), 'shape')

    def test_resource_cat_is_checked_when_it_changes(self):
        self.refused(self.rows.update('sunlight', {'cat': 'biotic'}), 'R9')
        self.assertEqual(self.rows.update('sunlight', {'cat': 'decomp'})['status'], 'updated')


class Delete(Base):
    def test_a_row_a_place_uses_is_not_deleted_without_a_replacement_or_remove_nodes(self):
        res = self.rows.delete('canis-latrans', 'wrong page'); self.refused(res, 'D2'); self.assertIn('p1', res['errors'][0])
        self.assertTrue(self.exists('data/species/rows/ca/canis-latrans.json')); self.assertIn('canis-latrans', [n['sp'] for n in self.read('data/places/p1.json')['nodes']])

    def test_a_reason_is_required_and_the_row_must_exist(self):
        self.refused(self.rows.delete('canis-lupus', ''), 'D4'); self.refused(self.rows.delete('no-such', 'x'), 'shape')

    def test_an_unused_row_is_removed_and_recorded(self):
        res = self.rows.delete('canis-lupus', 'no place uses it', batch='t')
        self.assertEqual(res['status'], 'removed'); self.assertFalse(self.exists('data/species/rows/ca/canis-lupus.json')); self.assertNotIn('canis-lupus', self.rows.tab)
        self.assertEqual(self.read('data/audit/strictrows.json')['removed']['canis-lupus'], ['t', 'no place uses it'])   # D4

    def test_a_merge_points_the_nodes_at_the_replacement_then_removes_the_row(self):
        res = self.rows.delete('canis-latrans', 'same animal', replace_with='canis-lupus')
        self.assertEqual((res['status'], res['replaced_by'], res['places']), ('merged', 'canis-lupus', ['p1']))
        self.assertIn('canis-lupus', [n['sp'] for n in self.read('data/places/p1.json')['nodes']]); self.assertFalse(self.exists('data/species/rows/ca/canis-latrans.json'))

    def test_remove_nodes_takes_the_row_with_its_nodes_and_the_place_stays_valid(self):
        self.rows.delete('canis-latrans', 'bad row', remove_nodes=True)
        pl = self.read('data/places/p1.json'); self.assertNotIn('nco', [n['id'] for n in pl['nodes']]); self.assertFalse([r for r in pl['raw'] if 'nco' in r[:2]])

    def test_a_replacement_must_be_a_row_of_the_same_family(self):
        self.refused(self.rows.delete('canis-latrans', 'x', replace_with='sunlight'), 'kind')
        self.refused(self.rows.delete('canis-latrans', 'x', replace_with='no-such'), 'shape')
        self.refused(self.rows.delete('canis-latrans', 'x', replace_with='canis-latrans'), 'shape')
        self.assertEqual(self.rows.delete('sunbeam', 'same concept', replace_with='sunlight')['status'], 'merged')   # two resource rows

    def test_a_row_a_journey_ends_at_is_kept(self):
        w(self.d, 'data/journeys/j.json', {'ends': [{'eco': 'p1', 'node': 'nco'}]})
        res = self.rows.delete('canis-latrans', 'bad row', remove_nodes=True)
        self.assertEqual(res['status'], 'kept'); self.assertTrue(self.exists('data/species/rows/ca/canis-latrans.json'))   # J2

    def test_a_dry_delete_writes_nothing(self):
        self.assertEqual(self.rows.delete('canis-lupus', 'x', dry=True)['status'], 'removed'); self.assertTrue(self.exists('data/species/rows/ca/canis-lupus.json'))
        self.assertEqual(self.rows.delete('canis-latrans', 'x', replace_with='canis-lupus', dry=True)['status'], 'merged'); self.assertTrue(self.exists('data/species/rows/ca/canis-latrans.json'))


class Standalone(Base):
    def test_the_writer_runs_with_only_lib_on_the_path(self):   # a job imports rows from lib/ alone; delete must find its helpers itself
        import subprocess
        code = "import sys; sys.path.insert(0, %r); import rows; r = rows.Rows(%r); print(r.delete('canis-lupus', 'x', dry=True)['status'])" % (os.path.join(ROOT, 'lib'), self.d)
        out = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), 'removed', out.stderr)


if __name__ == '__main__': unittest.main()
