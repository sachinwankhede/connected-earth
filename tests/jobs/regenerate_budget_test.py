import os, sys, unittest
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(H))
for d in ('lib', 'jobs', 'build'): sys.path.insert(0, os.path.join(R, d))
import regenerate, runbudget

class Clock:
    def __init__(self): self.t = 0
    def __call__(self): self.t += 600; return self.t   # each look at the clock is ten minutes later

class BudgetTest(unittest.TestCase):
    def test_stops_at_a_place_boundary_and_lists_the_rest(self):
        left = []
        b = runbudget.Budget(25, clock=Clock())
        out = regenerate.run(R, ['nope1', 'nope2', 'nope3', 'nope4', 'nope5'], dry=True, budget=b, left=left, cd_pairs={})
        self.assertTrue(len(out) >= 1)                      # at least one place is always tried
        self.assertEqual([r['id'] for r in out] + left, ['nope1', 'nope2', 'nope3', 'nope4', 'nope5'])
        self.assertTrue(left)                               # time ran out before the end

    def test_no_budget_runs_everything(self):
        left = []
        out = regenerate.run(R, ['nope1', 'nope2', 'nope3'], dry=True, left=left, cd_pairs={})
        self.assertEqual(len(out), 3); self.assertEqual(left, [])

class CapTest(unittest.TestCase):
    def test_a_place_never_goes_past_34_species(self):
        place = {'nodes': [{'id': 'p%d' % i, 'sp': 'sp%d' % i, 'xh': 1} for i in range(33)], 'raw': [], 'ev': {}}
        rows = {'a%d' % i: 'new%d' % i for i in range(4)}; rows['p0'] = 'sp0'
        gen = {'nodes': [{'id': 'p0', 'name': 'p0', 'latin': 'p0', 'xh': 1}] + [{'id': 'a%d' % i, 'name': 'a%d' % i, 'latin': 'a%d' % i, 'xh': 1} for i in range(4)],
               'raw': [['p0', 'a%d' % i] for i in range(4)], 'ev': {'p0>a%d' % i: ['g'] for i in range(4)}}
        nodes, raw, ev, added = regenerate.merge(place, gen, rows)
        self.assertEqual(len(nodes), 34); self.assertEqual(len(added), 1)


if __name__ == '__main__':
    unittest.main()
