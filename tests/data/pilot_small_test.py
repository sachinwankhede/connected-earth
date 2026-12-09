"""A pilot place may be a small food web (owner 9 Dec: missing data is allowed in pilot); a main place may not, and a pilot place still needs a plant and an animal."""
import copy, glob, json, os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build')); sys.path.insert(0, os.path.join(ROOT, 'lib'))
import validate, species


def small(stage):
    """A real pilot place cut down to one plant, one animal that eats it, an abiotic and a decomposer node; None when none can be cut."""
    for f in sorted(glob.glob(os.path.join(ROOT, 'data', 'places', '*.json'))):
        try: e = json.load(open(f, encoding='utf-8'))
        except ValueError: continue
        if not isinstance(e, dict) or e.get('stage') != 'pilot' or not e.get('nodes'): continue
        J = species.load(f); by = {n['id']: n for n in J['nodes']}
        pair = next(((by[r[0]], by[r[1]]) for r in J['raw'] if len(r) == 2 and r[0] in by and r[1] in by and by[r[0]].get('tl') == 1 and (by[r[1]].get('tl') or 0) >= 2 and not by[r[0]].get('cat') and not by[r[1]].get('cat')), None)
        ab = next((n for n in J['nodes'] if n.get('cat') == 'abiotic'), None); dc = next((n for n in J['nodes'] if n.get('cat') == 'decomp'), None)
        if not (pair and ab and dc): continue
        keep = {pair[0]['id'], pair[1]['id'], ab['id'], dc['id']}
        d = copy.deepcopy(e); d['nodes'] = [n for n in e['nodes'] if n['id'] in keep]; d['raw'] = [r for r in e['raw'] if r[0] in keep and r[1] in keep]
        d['ev'] = {k: v for k, v in (e.get('ev') or {}).items() if set(k.split('>')) <= keep}
        if stage == 'main': d.pop('stage', None)
        return d
    return None


class PilotSmall(unittest.TestCase):
    def run_check(self, d):
        p = os.path.join(tempfile.mkdtemp(), 'x.json'); json.dump(d, open(p, 'w')); return validate.check(p)[0]

    def test_a_small_pilot_place_has_no_species_count_error_but_a_main_place_has(self):
        pilot, main = small('pilot'), small('main')
        if not pilot: self.skipTest('no pilot place to cut down')
        self.assertFalse([e for e in self.run_check(pilot) if 'species count' in e or 'plant and one animal' in e], self.run_check(pilot))
        self.assertTrue([e for e in self.run_check(main) if 'species count 2 outside 10-34' in e])

    def test_a_pilot_place_with_no_animal_is_refused(self):
        d = small('pilot')
        if not d: self.skipTest('no pilot place to cut down')
        by = {n['id']: n for n in d['nodes']}; animal = next(n for n in d['nodes'] if not n.get('cat') and by[n['id']].get('sp') and n['id'] in {r[1] for r in d['raw'] if len(r) == 2})
        d['nodes'] = [n for n in d['nodes'] if n['id'] != animal['id']]; d['raw'] = [r for r in d['raw'] if animal['id'] not in r[:2]]
        self.assertTrue([e for e in self.run_check(d) if 'species count' in e or 'plant and one animal' in e])


if __name__ == '__main__': unittest.main()
