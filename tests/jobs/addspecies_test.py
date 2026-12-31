"""jobs/addspecies.py (docs/ADD-SPECIES.md): the job composes the sources through lib/species_rows.ensure; the sources are fakes here, so nothing is downloaded."""
import datetime, json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('jobs', 'lib', 'build'): sys.path.insert(0, os.path.join(ROOT, d))
import addspecies as A, species_rows as sr, creation_ledger as cl, species_photos, node_photos
from place_sources import Res

DAY = datetime.date(2026, 11, 22)
CREDIT = {'a': 'Jane Doe', 'l': 'CC BY 4.0', 'lu': 'https://creativecommons.org/licenses/by/4.0', 'p': 'https://commons.wikimedia.org/wiki/File:X.jpg', 'wiki': 'X', 'page': 'https://en.wikipedia.org/wiki/X', 'u': 'a/b/X.jpg'}

FAKE_TEXT = 'The eastern coyote (var, one, two, pic, damo, minor, latrans) is a canid living in the east.'   # names every epithet the tests use: a binomial's summary must name its species


class Fake:
    """Every source finds something unless told otherwise."""
    def __init__(self, **no): self.no = no; self.asked = []
    def picture(self, unit, kind):
        self.asked.append(('picture', unit['title']))
        if 'picture' in self.no: return None, ['wikipedia: no usable picture', 'gbif: refused (CC BY / BY-SA with no author)']
        return {'entry': dict(CREDIT, wiki=unit['title']), 'small': b'small-' + unit['sid'].encode(), 'copies': {'medium': b'm-' + unit['sid'].encode(), 'large': b'l-' + unit['sid'].encode()} if kind != 'resource' else {'medium': b'm-' + unit['sid'].encode()}, 'source': 'wikipedia', 'copy_note': ''}, ['wikipedia: found']
    def taxonomy(self, cand):
        self.asked.append(('taxonomy', cand['wiki']))
        return (None, 'no exact match') if 'taxonomy' in self.no else ({'kingdom': 'Animalia', 'rank': 'SPECIES', 'key': 77, 'match': 'exact', 'gname': 'x', 'src': 'gbif', 'at': '2026-11-22'}, '')
    def summary(self, title):
        self.asked.append(('summary', title))
        return (None, '', 'the page has no text') if 'summary' in self.no else (FAKE_TEXT, FAKE_TEXT + ' Second.', '')
    def conservation(self, latin):
        self.asked.append(('conservation', latin))
        return (None, 'no status on Wikidata') if 'conservation' in self.no else ({'c': 'LC', 'q': 'Q1'}, '')

def tree():
    d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data', 'species', 'rows')); return d

def files(d): return sorted(os.path.relpath(os.path.join(b, f), d) for b, _, fs in os.walk(d) for f in fs)

TAXON = {'wiki': 'Eastern coyote', 'kind': 'taxon', 'latin': 'Canis latrans var', 'tl': 4, 'ic': 'coyote'}

class Job(unittest.TestCase):
    def test_a_taxon_is_added_with_all_its_files_and_the_row(self):
        d = tree(); res, stopped = A.run([TAXON], Fake(), d, dry=False, now=DAY, log=lambda *a: None)
        sid = res[0]['id']; self.assertEqual((res[0]['status'], stopped), ('added', None)); self.assertRegex(sid, r'^[bcdfghjkmnpqrstvwxz2-9]{8}$')   # a minted uid (#1706)
        self.assertTrue(os.path.exists(os.path.join(d, 'data', 'species', 'rows', sid[:2], sid + '.json')))
        self.assertFalse(os.path.exists(os.path.join(d, 'data', 'species', 'taxonomy.json')))   # the match is in the row (#1802)
        self.assertFalse(os.path.exists(os.path.join(d, 'data', 'species', 'conservation.json')))   # the status is in the row (#1802 stage 3)
        self.assertFalse(os.path.exists(os.path.join(d, 'data', 'species', 'about.json')))   # the sentence is in the row (#1968)
        w = species_photos.SpeciesPhotos(d); self.assertTrue(w.has(sid) and w.has_medium(sid) and w.has_large(sid)); self.assertEqual(w.check(), [])
        row = json.load(open(os.path.join(d, 'data', 'species', 'rows', sid[:2], sid + '.json')))
        self.assertEqual((row['sk'], row['tl'], row['ic'], row['src'], row['at'], row['about'][:9]), ('taxon', 4, 'coyote', 'addspecies', '2026-11-22', 'The easte'))
        self.assertEqual((row['cons']['c'], row['cons']['q']), ('LC', row['cons']['q']))   # the status is in the row (#1802 stage 3)
        self.assertEqual((row['tax']['key'], row['tax']['match']), (77, 'exact'))   # the match is in the species' own record (#1802)
        try:
            import jsonschema
            for kind, rec in (('species-row', row), ('taxonomy', {sid: row['tax']}), ('ledger', {})):
                jsonschema.validate(rec, json.load(open(os.path.join(ROOT, 'build', 'schemas', kind + '.schema.json'))))   # what the job writes is what the schemas accept
        except ImportError: pass
        self.assertEqual(sr.SpeciesRows(d).identify('Eastern coyote', 'taxon', 'Canis latrans var')['status'], 'exists')   # a second run finds it

    def test_a_row_with_no_stored_sentence_records_the_role_rule(self):   # #2120
        cand = {'kind': 'taxon', 'latin': 'Quercus alba', 'name': 'White oak', 'wiki': 'Quercus alba', 'tl': 1}
        r = A.build_row(cand, 'x1', {'text': 'A tree.'}, now=datetime.datetime(2026, 12, 22))
        self.assertEqual((r['descFrom'] or {}).get('rule'), 'role-v1')
        self.assertEqual(A.build_row(dict(cand, desc='A tree.'), 'x1', {'text': 'A tree.'})['descFrom']['rule'], 'addspecies')
        self.assertNotIn('descFrom', A.build_row({'kind': 'group', 'latin': '', 'name': 'Oaks', 'wiki': 'Oaks', 'tl': 1}, 'g1', {'text': 'Oaks.'}))

    def test_a_passed_in_name_is_not_written_without_a_record(self):   # #2483
        d = tree(); res, _ = A.run([dict(TAXON, name='Some common name')], Fake(), d, dry=False, now=DAY, log=lambda *a: None)
        self.assertEqual(res[0]['status'], 'added')
        import species
        row = species.table(d)[res[0]['id']]
        self.assertNotEqual(row['name'], 'Some common name'); self.assertTrue(row.get('nameFrom'))

    def test_a_missing_picture_refuses_runs_every_step_and_writes_only_the_ledger(self):
        d = tree(); f = Fake(picture=1, taxonomy=1)
        res, _ = A.run([TAXON], f, d, dry=False, now=DAY, log=lambda *a: None)
        self.assertEqual((res[0]['status'], res[0]['reason']), ('refused', 'picture'))
        self.assertEqual([s for s, _ in f.asked], ['picture', 'taxonomy', 'summary', 'conservation'])   # every step ran
        self.assertEqual(len(files(d)), 1); self.assertTrue(files(d)[0].startswith('data/ledger/species/'))   # one file for the refused candidate (#2030)
        rec = cl.Ledger('species', d).get('Eastern coyote')
        self.assertEqual({k: v['result'] for k, v in rec['steps'].items()}, {'identity': 'found', 'picture': 'missing', 'taxonomy': 'missing', 'summary': 'found', 'trophic': 'found', 'conservation': 'found'})
        self.assertIn('gbif: refused', rec['steps']['picture']['detail'])   # the ledger says which source refused and why: the priority list for the next source

    def test_a_source_that_could_not_be_asked_is_not_recorded_as_no_picture(self):   # #2421
        class Limited(Fake):
            def picture(self, unit, kind): return None, ['wikipedia: no usable picture', 'openverse: ' + A.NOT_SEARCHED + 'rate limit']
        d = tree(); res, _ = A.run([TAXON], Limited(), d, dry=False, now=DAY, log=lambda *a: None)
        self.assertEqual((res[0]['status'], res[0]['reason']), ('refused', 'picture not searched'))
        self.assertEqual(files(d), [])
        d = tree(); res, _ = A.run([TAXON], Limited(taxonomy=1), d, dry=False, now=DAY, log=lambda *a: None)   # another step really failed: that one is recorded
        self.assertEqual(res[0]['reason'], 'taxonomy')
        self.assertNotIn('retry', cl.Ledger('species', d).get('Eastern coyote')['steps']['picture'])

    def test_a_pilot_species_is_added_without_a_picture_and_marked_pilot(self):   # owner 12 Dec (#1443)
        d = tree(); f = Fake(picture=1)
        res, _ = A.run([dict(TAXON, pilot=True)], f, d, dry=False, now=DAY, log=lambda *a: None)
        sid = res[0]['id']; self.assertEqual(res[0]['status'], 'added')
        row = json.load(open(os.path.join(d, 'data', 'species', 'rows', sid[:2], sid + '.json')))
        self.assertEqual(row['stage'], 'pilot'); self.assertFalse(species_photos.SpeciesPhotos(d).has(sid))
        self.assertEqual(A.run([TAXON], Fake(picture=1), tree(), dry=False, now=DAY, log=lambda *a: None)[0][0]['reason'], 'picture')   # not a pilot candidate: still refused

    def test_no_summary_refuses_and_no_conservation_does_not(self):
        d = tree(); self.assertEqual(A.run([TAXON], Fake(summary=1), d, dry=False, now=DAY, log=lambda *a: None)[0][0]['reason'], 'summary')
        d = tree(); res = A.run([TAXON], Fake(conservation=1), d, dry=False, now=DAY, log=lambda *a: None)[0][0]; self.assertEqual(res['status'], 'added')
        row = json.load(open(os.path.join(d, 'data', 'species', 'rows', res['id'][:2], res['id'] + '.json'))); self.assertEqual(row['cons'], {'none': True, 'at': '2026-11-22'})   # asked, no status: the row says so (#1802 stage 3)

    def test_dry_run_writes_nothing(self):
        d = tree(); before = files(d); res, _ = A.run([TAXON, dict(TAXON, wiki='Other', latin='Other one')], Fake(), d, dry=True, now=DAY, log=lambda *a: None)
        self.assertEqual([r['status'] for r in res], ['added', 'added']); self.assertEqual(files(d), before)

    def test_a_resource_row_gets_a_node_picture_and_no_taxonomy(self):
        d = tree(); f = Fake(); c = {'wiki': 'Rain', 'kind': 'resource', 'cat': 'abiotic', 'ic': 'rain'}
        res, _ = A.run([c], f, d, dry=False, now=DAY, log=lambda *a: None)
        sid = res[0]['id']; self.assertEqual(res[0]['status'], 'added')
        self.assertNotIn(('taxonomy', 'Rain'), f.asked); self.assertNotIn(('conservation', ''), f.asked)
        self.assertTrue(os.path.exists(os.path.join(d, 'data', 'nodes', 'rows', sid[:2], sid + '.json')))
        n = node_photos.NodePhotos(d); self.assertTrue(n.has('rain'))   # the node picture is keyed by the node id (the slug of the page), not the row id; self.assertEqual(n.check(), [])
        self.assertFalse(os.path.exists(os.path.join(d, 'data', 'species', 'taxonomy.json')))

    def test_a_known_species_is_not_looked_up_again(self):
        d = tree(); A.run([TAXON], Fake(), d, dry=False, now=DAY, log=lambda *a: None); f = Fake()
        res, _ = A.run([TAXON], f, d, dry=False, now=DAY, log=lambda *a: None)
        self.assertEqual((res[0]['status'], f.asked), ('exists', []))

    def test_a_stopped_source_ends_the_run_and_writes_nothing(self):
        class Boom(Fake):
            def picture(self, unit, kind): raise A.Stopped('wikipedia: too many throttles')
        d = tree(); res, stopped = A.run([TAXON, dict(TAXON, wiki='B', latin='B b')], Boom(), d, dry=False, now=DAY, log=lambda *a: None)
        self.assertEqual((res, bool(stopped), files(d)), ([], True, []))

    def test_one_bad_candidate_does_not_block_the_others_and_limit_counts_candidates(self):
        d = tree(); res, _ = A.run([{'wiki': 'x', 'kind': 'thing'}, {'wiki': 'y', 'kind': 'taxon', 'tl': 9}, TAXON], Fake(), d, dry=True, now=DAY, log=lambda *a: None)
        self.assertEqual([r['status'] for r in res], ['refused', 'refused', 'added']); self.assertIn('kind must be', res[0]['reason']); self.assertIn('trophic level', res[1]['reason'])
        self.assertEqual(len(A.run([TAXON, dict(TAXON, wiki='B', latin='B b')], Fake(), tree(), dry=True, limit=1, log=lambda *a: None)[0]), 1)

    def test_the_summary_rules_are_the_ones_species_about_applies(self):
        self.assertEqual(A.summary_of('The coyote (Canis latrans) is a species of canine native to North America and far beyond.')[2], '')
        self.assertIn('not about', A.summary_of('Coyote may refer to: the animal, a film and a town in many places.')[2])
        self.assertIn('too short', A.summary_of('A small one.')[2]); self.assertIn('no text', A.summary_of('')[2])

    def test_a_latin_name_only_in_brackets_still_names_the_species(self):   # cleaning drops the brackets
        class Bracket(Fake):
            def summary(self, title): return A.summary_of('The eastern coyote (Canis latrans var) is a canine that lives across much of North America.')
        self.assertEqual(A.run([TAXON], Bracket(), tree(), dry=False, now=DAY, log=lambda *a: None)[0][0]['status'], 'added')

class Report(unittest.TestCase):
    def test_report_lists_added_refused_and_known(self):
        d = tree(); A.run([TAXON], Fake(), d, dry=False, now=DAY, log=lambda *a: None)
        res, stopped = A.run([TAXON, dict(TAXON, wiki='Nopic', latin='No pic'), dict(TAXON, wiki='New one', latin='New one')], Fake(picture=1), d, dry=True, now=DAY, log=lambda *a: None)
        md = A.report(res, True, 'x')
        for part in ('(dry run: nothing written)', 'would add 0, already there 1, refused 2', '**a source stopped the run:** x', '**Already there:** Eastern coyote', 'Nopic: **picture**', 'Refusals by reason: picture 2'): self.assertIn(part, md)
        res, _ = A.run([dict(TAXON, wiki='Fine', latin='Fine one')], Fake(), d, dry=True, now=DAY, log=lambda *a: None)
        self.assertIn('wikipedia (CC BY 4.0, Jane Doe) | taxonomy found | summary found | conservation found', A.report(res, True))

    def test_main_writes_the_report_and_the_result_file(self):
        d = tree(); out = os.path.join(d, 'r.json'); rep = os.path.join(d, 'r.md')
        rc = A.main(['--titles', 'Canis one|Canis two', '--kind', 'taxon', '--tl', '4', '--dry', '--out', out, '--report', rep], root=d, src=Fake())
        self.assertEqual(rc, 0); self.assertEqual(len(json.load(open(out))), 2); self.assertIn('would add 2', open(rep).read())

class Sourced(unittest.TestCase):
    """A new sentence records the revision it was read from, and a new conservation entry the day it was read (#1662, #1791)."""
    class WithRevision(Fake):
        def revision(self, title): return 4242
    class NoRevision(Fake):
        def revision(self, title): return None

    def test_a_new_row_records_its_revision_and_the_conservation_date(self):
        d = tree(); A.run([TAXON], self.WithRevision(), d, dry=False, now=DAY, log=lambda *a: None); sp = os.path.join(d, 'data', 'species')
        row = [json.load(open(os.path.join(sp, 'rows', x, f))) for x in os.listdir(os.path.join(sp, 'rows')) for f in os.listdir(os.path.join(sp, 'rows', x))][0]; self.assertEqual(row['cons']['at'], DAY.isoformat()); self.assertEqual(row['stage'], 'pilot')   # no place uses a new row yet (R10)
        self.assertEqual(row['aboutFrom'], {'title': 'Eastern coyote', 'rev': 4242, 'at': DAY.isoformat()}); self.assertTrue(row['about'])   # the sentence and its source are on the row (#1968)
        self.assertFalse(os.path.exists(os.path.join(sp, 'about_source.json')))

    def test_no_revision_answered_records_nothing_and_the_row_is_still_added(self):
        d = tree(); res, stopped = A.run([TAXON], self.NoRevision(), d, dry=False, now=DAY, log=lambda *a: None)
        sp = os.path.join(d, 'data', 'species'); row = [json.load(open(os.path.join(sp, 'rows', x, f))) for x in os.listdir(os.path.join(sp, 'rows')) for f in os.listdir(os.path.join(sp, 'rows', x))][0]
        self.assertNotIn('aboutFrom', row); self.assertTrue(row['about'])   # no revision answered: no source recorded, the data check counts the row

class RealSourcesWithFakes(unittest.TestCase):
    """Sources.picture with fake source functions: the first accepted picture wins; a refusal is in the trail; an organism-only source skips a resource."""
    def make(self, sources, vet=None):
        s = A.Sources.__new__(A.Sources); s.get = None; s.sources = sources
        v = vet or (lambda e: (e, ''))
        class Spp:
            small = staticmethod(lambda raw: b'small'); make_copies = staticmethod(lambda e, need, get: ({k: b'x' for k in need}, ''))
        Spp.vet = staticmethod(v)
        s.spp = Spp; return s

    def test_first_accepted_wins_and_the_trail_lists_the_refusals(self):
        unit = {'sid': 'a', 'title': 'A', 'abiotic': False}
        found = lambda todo: [(todo[0], Res('found', dict(CREDIT), b'raw'))]
        miss = lambda todo: [(todo[0], Res('miss', why='no picture on the page', status='nophoto'))]
        s = self.make([('wikipedia', miss, lambda w, u: True, None), ('gbif', found, lambda w, u: True, None), ('openverse', found, lambda w, u: True, None)])
        got, trail = s.picture(unit, 'taxon')
        self.assertEqual((got['source'], sorted(got['copies']), trail), ('gbif', ['large', 'medium'], ['wikipedia: no picture on the page', 'gbif: found']))
        self.assertEqual(s.picture(dict(unit), 'resource')[0]['copies'].keys(), {'medium'})

    def test_an_author_refusal_goes_on_to_the_next_source(self):
        unit = {'sid': 'a', 'title': 'A', 'abiotic': False}; found = lambda todo: [(todo[0], Res('found', dict(CREDIT), b'raw'))]
        calls = []
        def vet(e): calls.append(1); return (None, 'CC BY / BY-SA with no author') if len(calls) == 1 else (e, '')
        s = self.make([('wikipedia', found, lambda w, u: True, None), ('commons', found, lambda w, u: True, None)], vet)
        got, trail = s.picture(unit, 'taxon'); self.assertEqual((got['source'], trail[0]), ('commons', 'wikipedia: refused (CC BY / BY-SA with no author)'))

    def test_nothing_found_returns_none_with_every_source_in_the_trail(self):
        miss = lambda todo: [(todo[0], Res('retry', why='the batch request failed'))]
        got, trail = self.make([('wikipedia', miss, lambda w, u: True, None), ('openverse', miss, lambda w, u: False, None)]).picture({'sid': 'a', 'title': 'A'}, 'taxon')
        self.assertEqual((got, trail), (None, ['wikipedia: ' + A.NOT_SEARCHED + 'the batch request failed', 'openverse: not for this kind']))

    def test_a_source_that_stops_raises_stopped(self):
        def boom(todo): raise RuntimeError('too many throttles')
        with self.assertRaises(A.Stopped): self.make([('wikipedia', boom, lambda w, u: True, None)]).picture({'sid': 'a', 'title': 'A'}, 'taxon')

class LatinFake(Fake):
    def __init__(self, names, **no): Fake.__init__(self, **no); self.names = names
    def latin(self, title): return self.names.get(title, '')

class LatinFromPage(unittest.TestCase):
    NOLATIN = {'wiki': 'Eastern coyote', 'kind': 'taxon', 'tl': 4, 'ic': 'coyote'}

    def test_a_common_name_title_gets_the_latin_name_of_its_page(self):
        f = LatinFake({'Eastern coyote': 'Canis latrans'})
        res, _ = A.run([self.NOLATIN], f, tree(), dry=True, now=DAY, log=lambda *a: None)
        self.assertNotEqual(res[0]['status'], 'refused'); self.assertIn(('conservation', 'Canis latrans'), f.asked)

    def test_no_taxon_name_on_the_page_is_refused_not_guessed_from_the_title(self):
        f = LatinFake({})
        res, _ = A.run([self.NOLATIN], f, tree(), dry=True, now=DAY, log=lambda *a: None)
        self.assertEqual(res[0]['status'], 'refused'); self.assertIn('latin', res[0]['reason']); self.assertEqual(f.asked, [])

    def test_a_given_latin_name_is_kept(self):
        f = LatinFake({'Eastern coyote': 'Wrong name'})
        A.run([dict(self.NOLATIN, latin='Canis latrans var')], f, tree(), dry=True, now=DAY, log=lambda *a: None)
        self.assertIn(('conservation', 'Canis latrans var'), f.asked)

    def test_a_species_title_whose_page_is_about_another_taxon_is_refused_not_added(self):   # 13 Dec: Festuca pseudovina redirected to Festuca pulchra, Sempervivum montanum to the genus
        for page in ('Festuca pulchra', 'Sempervivum'):
            f = LatinFake({'Festuca pseudovina': page})
            res, _ = A.run([{'wiki': 'Festuca pseudovina', 'kind': 'taxon', 'latin': 'Festuca pseudovina', 'pilot': True}], f, tree(), dry=True, now=DAY, log=lambda *a: None)
            self.assertEqual(res[0]['status'], 'refused'); self.assertIn('page:', res[0]['reason']); self.assertIn(page, res[0]['reason']); self.assertEqual(f.asked, [])

    def test_a_page_about_the_same_taxon_or_with_no_taxon_name_is_not_refused_for_its_page(self):
        for names in ({'Festuca pseudovina': 'festuca pseudovina'}, {}):
            f = LatinFake(names)
            res, _ = A.run([{'wiki': 'Festuca pseudovina', 'kind': 'taxon', 'latin': 'Festuca pseudovina', 'pilot': True}], f, tree(), dry=True, now=DAY, log=lambda *a: None)
            self.assertFalse(str(res[0].get('reason') or '').startswith('page:'))

    def test_a_species_title_that_redirects_to_a_genus_makes_the_genus_row_on_the_genus_page(self):   # #1142
        f = LatinFake({'Achyrachaena mollis': 'Achyrachaena'})
        res, _ = A.run([{'wiki': 'Achyrachaena mollis', 'kind': 'taxon', 'tl': 1, 'ic': 'aspen'}], f, tree(), dry=True, now=DAY, log=lambda *a: None)
        self.assertEqual(res[0]['wiki'], 'Achyrachaena'); self.assertIn(('conservation', 'Achyrachaena'), f.asked)

    def test_a_species_page_keeps_its_title(self):
        f = LatinFake({'Eastern coyote': 'Canis latrans'})
        res, _ = A.run([self.NOLATIN], f, tree(), dry=True, now=DAY, log=lambda *a: None)
        self.assertEqual(res[0]['wiki'], 'Eastern coyote')

    def test_a_summary_that_never_names_the_species_is_refused_not_added(self):   # 13 Dec: carex-glacialis got the genus page's text, sempervivum-montanum too
        class Genus(LatinFake):
            def summary(self, title): return ('Carex is a genus of plants in the sedge family.', 'Carex is a genus of plants in the sedge family.', '')
        f = Genus({})
        res, _ = A.run([{'wiki': 'Carex glacialis', 'kind': 'taxon', 'latin': 'Carex glacialis', 'tl': 1, 'pilot': True}], f, tree(), dry=True, now=DAY, log=lambda *a: None)
        self.assertEqual(res[0]['status'], 'refused'); self.assertIn('never names the species', res[0]['reason'] + str(res[0]['steps']))

    def test_a_summary_naming_the_species_passes_and_a_genus_row_is_not_checked(self):
        self.assertTrue(A.names_species('Carex glacialis is a sedge.', 'Carex glacialis')); self.assertFalse(A.names_species('Carex is a genus.', 'Carex glacialis'))
        self.assertTrue(A.names_species('Carex is a genus.', 'Carex')); self.assertTrue(A.names_species('anything', ''))



class Trophic(unittest.TestCase):
    """A taxon with no level gets one from its page and order (lib/trophic.py), or is refused with the step 'trophic'."""
    def test_a_butterfly_with_no_level_is_added_at_2_and_a_bird_page_that_says_nothing_is_refused(self):
        class Bf(Fake):
            def taxonomy(self, cand): return ({'kingdom': 'Animalia', 'rank': 'SPECIES', 'key': 5, 'match': 'exact', 'gname': 'x', 'src': 'gbif', 'at': '2026-11-22', 'order': 'Lepidoptera'}, '')
            def summary(self, title): return ('A butterfly (damo) in the family Lycaenidae.', 'A butterfly (damo) in the family Lycaenidae.', '')
        d = tree(); c = {'wiki': 'Pseudolycaena damo', 'kind': 'taxon', 'latin': 'Pseudolycaena damo'}
        res, _ = A.run([c], Bf(), d, dry=False, now=DAY, log=lambda *a: None)
        self.assertEqual(res[0]['status'], 'added'); self.assertEqual(res[0]['steps']['trophic']['result'], 'found')
        import species as _sp; row = next(r for r in _sp.table(d).values() if r.get('latin') == 'Pseudolycaena damo'); self.assertEqual(row['tlFrom'], {'rule': 'order-default', 'at': '2026-11-22'})   # the rule that set the level is recorded (#1662)
        class Bird(Bf):
            def taxonomy(self, cand): return ({'kingdom': 'Animalia', 'rank': 'SPECIES', 'key': 6, 'match': 'exact', 'gname': 'x', 'src': 'gbif', 'at': '2026-11-22', 'order': 'Passeriformes'}, '')
            def summary(self, title): return ('A small bird x.', 'A small bird x in a long enough sentence.', '')
        d = tree(); res, _ = A.run([{'wiki': 'Some tit', 'kind': 'taxon', 'latin': 'Parus minor x'}], Bird(), d, dry=False, now=DAY, log=lambda *a: None)
        self.assertEqual((res[0]['status'], res[0]['reason']), ('refused', 'trophic'))


class NameAtAdd(unittest.TestCase):   # #1061: a new row's name is checked when it is made, not at the next weekly run
    def add(self, answer, cand, tree_=None):
        class Named(Fake):
            def name_of(self, row): return answer
        d = tree_ or tree(); os.makedirs(os.path.join(d, 'data', 'audit'), exist_ok=True)
        path = os.path.join(d, 'data', 'audit', 'rowtitles.json')
        if not os.path.exists(path): json.dump({'asOf': '2026-12-01', 'rows': {}}, open(path, 'w'))
        res, _ = A.run([cand], Named(), d, dry=False, now=DAY, log=lambda *a: None)
        sid = res[0]['id']
        row = json.load(open(os.path.join(d, 'data', 'species', 'rows', sid[:2], sid + '.json')))
        return row['name'], json.load(open(path))['rows'][sid]

    def test_a_scientific_title_takes_the_common_name_and_is_recorded(self):
        got = self.add(('change', 'Coyote', 'Wikidata label of Q1'), dict(TAXON, wiki='Canis latrans var'))
        self.assertEqual(got, ('Coyote', ['same', 'Coyote', '']))

    def test_a_given_name_has_no_source_so_the_checked_name_is_used(self):   # #2483 over #1061: every name needs a record (#1802)
        got = self.add(('change', 'Coyote', 'Wikidata label of Q1'), dict(TAXON, name='Prairie wolf'))
        self.assertEqual(got, ('Coyote', ['same', 'Coyote', '']))

    def test_a_name_another_row_holds_is_not_taken(self):
        d = tree(); self.add(('change', 'Coyote', 'label'), dict(TAXON, wiki='Canis latrans var'), d)
        name, rec = self.add(('change', 'Coyote', 'label'), {'wiki': 'Canis latrans minor', 'kind': 'taxon', 'latin': 'Canis latrans minor', 'tl': 4}, d)
        self.assertEqual((name, rec[0]), ('Canis latrans minor', 'change'))


class SummaryFetch(unittest.TestCase):   # 17 Dec, #1600: Eleocharis macrostachya answers an empty extract to a sentence count and a real one to a length
    def src(self, answers):
        class Wm:
            calls = []
            def get(self, url):
                Wm.calls.append(url); key = 'exchars' if 'exchars' in url else 'exsentences'
                return {'query': {'pages': {'1': {'pageid': 1, 'title': 'T', 'extract': answers.get(key, '')}}}}
        o = object.__new__(A.Sources); o.wm = Wm(); return o, Wm

    def test_an_empty_sentence_extract_is_asked_again_by_length(self):
        o, Wm = self.src({'exchars': 'Eleocharis macrostachya is a species of spikesedge known by the common name pale spikerush.'})
        text, raw, why = o.summary('Eleocharis macrostachya'); self.assertTrue(text and not why, (text, why)); self.assertEqual(len(Wm.calls), 2)

    def test_a_page_the_extracts_service_leaves_empty_is_read_from_the_page_summary_service(self):
        class Wm:
            calls = []
            def get(self, url):
                Wm.calls.append(url)
                if 'rest_v1' in url: return {'type': 'standard', 'extract': 'Eleocharis macrostachya is a species of spikesedge known by the common name pale spikerush. It is widely distributed in North America.'}
                return {'query': {'pages': {'1': {'pageid': 1, 'title': 'T', 'extract': ''}}}}
        o = object.__new__(A.Sources); o.wm = Wm()
        text, raw, why = o.summary('Eleocharis macrostachya'); self.assertTrue(text and not why, (text, why)); self.assertEqual(len(Wm.calls), 3); self.assertIn('Eleocharis_macrostachya', Wm.calls[-1])
        class Wm2(Wm):
            def get(self, url): return {'type': 'disambiguation', 'extract': 'X may refer to'} if 'rest_v1' in url else {'query': {'pages': {'1': {'extract': ''}}}}
        o.wm = Wm2(); self.assertEqual(o.summary('X')[2], 'the page has no text')   # only a standard page counts

    def test_a_first_answer_that_has_text_is_used_and_a_page_empty_both_ways_still_has_no_text(self):
        o, Wm = self.src({'exsentences': 'Abies alba is a fir native to the mountains of Europe.'})
        self.assertTrue(o.summary('Abies alba')[0]); self.assertEqual(len(Wm.calls), 1)
        o, Wm = self.src({}); self.assertEqual(o.summary('Empty')[2], 'the page has no text')


if __name__ == '__main__': unittest.main()
