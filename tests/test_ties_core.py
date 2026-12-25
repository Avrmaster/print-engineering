"""The tie-slot gate's judge on parts made of boxes: no Fusion. A part is a solid box minus boxes.

    python3 -m unittest tests.test_ties_core -v"""
import json, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'gate'))
import ties_core as tc  # noqa: E402

RULES = json.load(open(os.path.join(ROOT, 'rules', 'ties.json'), encoding='utf-8'))
DOWN = [0.0, 0.0, -1.0]


def in_box(b, q):
    return all(b[2 * i] < q[i] < b[2 * i + 1] for i in range(3))


def faces(b, sign, clip=None):
    """The six faces of a box; sign -1: the walls of a cut (their normals look into it)."""
    b = [max(b[k], clip[k]) if k % 2 == 0 else min(b[k], clip[k]) for k in range(6)] if clip else b
    out = []
    for i in range(3):
        j, k = (i + 1) % 3, (i + 2) % 3
        for s in (0, 1):
            n = [0.0] * 3; n[i] = (1.0 if s else -1.0) * sign; pts = []
            for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
                p = [0.0] * 3; p[i] = b[2 * i + s]; p[j] = b[2 * j + u]; p[k] = b[2 * k + v]; pts.append(p)
            e = [[1.0 if q == j else 0.0 for q in range(3)], [1.0 if q == k else 0.0 for q in range(3)]]
            out.append({'n': n, 'pts': pts, 'dirs': e})
    return out


class Part:
    def __init__(self, solid, *cuts):
        self.solid, self.cuts = solid, cuts

    def inside(self, q):
        return in_box(self.solid, q) and not any(in_box(c, q) for c in self.cuts)

    def slots(self, near=(), down=DOWN, name='p'):
        """near: {name: box} of the neighbours. Measured slots, as ties_fusion.job returns them."""
        fs = faces(self.solid, 1)
        for c in self.cuts:
            fs += faces(c, -1, self.solid)
        out = []
        for s in tc.find_slots(fs, self.inside, RULES):
            def others(pts):
                got = {}
                for n, b in dict(near).items():
                    k = next((k for k, p in enumerate(pts) if in_box(b, p)), None)
                    if k is not None:
                        got[n] = k
                return got
            tc.probe(s, self.inside, others, RULES)
            out.append({'part': name, 'at': s['c'], 'axis': s['a'], 'thin': s['thin'], 'wide': s['wide'], 't': s['t'], 'w': s['w'], 'ends': [s['lo'], s['hi']],
                        'strap': s['strap'], 'ceiling': tc.ceiling(s, self.inside, down), 'self': s['self'], 'blocked': s['blocked']})
        return out


class Gable(Part):
    """5.0 wide along x at y 10, floor z 10, walls 1.7, 45 deg roof to a point at z 14.2."""
    def __init__(self):
        super().__init__((0, 12, 0, 20, 0, 30))

    def inside(self, q):
        h = q[2] - 10
        return in_box(self.solid, q) and not (0 < h and abs(q[1] - 10) < 2.5 - max(0.0, h - 1.7))

    def slots(self, near=(), down=DOWN, name='p'):
        fs, x = faces(self.solid, 1), [1.0, 0.0, 0.0]
        for n, a, b in (([0.0, 1.0, 0.0], (7.5, 10), (7.5, 11.7)), ([0.0, -1.0, 0.0], (12.5, 10), (12.5, 11.7)), ([0.0, 0.0, 1.0], (7.5, 10), (12.5, 10))):
            fs.append({'n': n, 'pts': [[k, *q] for q in (a, b) for k in (0.0, 12.0)], 'dirs': [x]})
        out = []
        for s in tc.find_slots(fs, self.inside, RULES):
            tc.probe(s, self.inside, lambda pts: {}, RULES)
            out.append({'part': name, 'at': s['c'], 'axis': s['a'], 'thin': s['thin'], 'wide': s['wide'], 't': s['t'], 'w': s['w'], 'ends': [s['lo'], s['hi']],
                        'strap': s['strap'], 'ceiling': tc.ceiling(s, self.inside, down), 'self': s['self'], 'blocked': s['blocked']})
        return out


BLOCK = (0, 40, 0, 20, 0, 30)
GOOD = (-5, 45, 3, 6, 10, 15)            # 3 x 5 through the block along x, the 5 upright, 3.0 of plastic beside it


def codes(slots, **kw):
    return sorted(f['code'] for f in tc.judge(slots, RULES, **kw)['findings'])


class Ties(unittest.TestCase):
    def test_straight_slot_passes(self):
        s = Part(BLOCK, GOOD).slots()
        self.assertEqual(len(s), 1); self.assertEqual((s[0]['t'], s[0]['w']), (3, 5)); self.assertAlmostEqual(s[0]['strap'], 3.0, 1)
        self.assertAlmostEqual(s[0]['ceiling'], 3.0, 0); self.assertEqual(codes(s), [])

    def test_a_tunnel_that_turns_takes_no_tie(self):
        u = Part(BLOCK, (10, 13, -5, 6, 10, 15), (10, 25, 3, 6, 10, 15), (22, 25, -5, 6, 10, 15))      # two mouths on one face, joined inside
        self.assertTrue(u.slots()); self.assertIn('not_straight', codes(u.slots()))
        self.assertEqual({f['code'] for f in tc.judge(u.slots(), RULES)['findings']} & {'mouth_blocked'}, set())
        l = Part(BLOCK, (10, 13, -5, 6, 10, 15), (-5, 13, 3, 6, 10, 15))                              # a corner at an edge
        self.assertIn('not_straight', codes(l.slots()))
        self.assertIn('not_straight', codes(Part(BLOCK, (-5, 20, 3, 6, 10, 15)).slots()))               # blind

    def test_a_neighbour_in_the_way(self):
        p = Part(BLOCK, GOOD)
        self.assertEqual(codes(p.slots({'board': (43, 45, -50, 50, -50, 50)})), ['mouth_blocked'])       # 3 mm behind the exit
        self.assertEqual(codes(p.slots({'board': (46, 48, -50, 50, -50, 50)})), [])                     # the tip has 6 mm to bend away
        self.assertEqual(codes(p.slots({'a': (46, 48, -50, 50, -50, 50), 'b': (-8, -6, -50, 50, -50, 50)})), ['mouth_blocked'])   # no mouth to push it in at
        self.assertEqual(codes(p.slots({'low': (43, 45, -50, 50, -50, 11)})), [])                       # the tie passes over it

    def test_size_strap_ceiling(self):
        self.assertEqual(codes(Part(BLOCK, (-5, 45, 3, 5.2, 10, 14.5)).slots()), ['slot_small'])
        self.assertEqual(codes(Part(BLOCK, (-5, 45, 1.5, 4.5, 10, 15)).slots()), ['thin_strap'])
        self.assertEqual(codes(Part(BLOCK, (-5, 45, 6, 11, 10, 13)).slots()), ['flat_ceiling'])          # lying flat: 5 wide ceiling
        self.assertEqual(codes(Part(BLOCK, (-5, 45, 6, 11, 10, 13)).slots(down=[0, -1.0, 0])), [])       # the same part printed on its side
        self.assertEqual(codes(Part(BLOCK, (10, 13, 6, 11, -5, 35)).slots()), [])                        # upright passage: no ceiling

    def test_a_narrower_slot_the_tie_still_passes(self):
        self.assertEqual(codes(Part(BLOCK, (-5, 45, 3, 6, 10, 14.3)).slots()), [])          # 4.3: the tie and 0.35 a side
        self.assertEqual(codes(Part(BLOCK, (-5, 45, 3, 6, 10, 14.0)).slots()), ['slot_small'])

    def test_a_slot_with_a_pointed_roof(self):
        s = Gable().slots(); self.assertEqual((len(s), codes(s)), (1, [])); self.assertGreater(s[0]['t'], 3.9)

    def test_the_strap_counts_only_where_the_slot_is_closed(self):
        # a channel for the cable cuts the plastic beside one end of the slot away: there is no strap there to be thin
        self.assertEqual(codes(Part(BLOCK, (-5, 45, 3, 6, 10, 15), (30, 45, -1, 3.5, -1, 31)).slots()), [])

    def test_a_thin_floor_on_another_part_cannot_tear(self):
        p = Part(BLOCK, (-5, 45, 1.5, 4.5, 10, 15))
        self.assertEqual(codes(p.slots({'arm': (0, 40, -10, 0, 0, 30)})), [])

    def test_screw_slot_and_named_places(self):
        s = Part(BLOCK, (10, 13, 6, 11, -5, 35)).slots({'ref / M3x16 DIN 912 #1 shank': (10.1, 12.9, 6.5, 9.5, -8, 38)})
        r = tc.judge(s, RULES); self.assertEqual((r['findings'], len(r['not_a_slot'])), ([], 1))
        bad = Part(BLOCK, (-5, 45, 1.5, 4.5, 10, 15)).slots(); at = {'part': 'p', 'near': bad[0]['at'], 'why': 'owner'}
        self.assertEqual(codes(bad, not_a_slot=[at]), [])
        self.assertEqual(codes(bad, accept=[dict(at, codes=['thin_strap'])]), [])
        self.assertEqual(codes(bad, accept=[dict(at, codes=['slot_small'])]), ['thin_strap'])

    def test_a_lost_slot(self):
        s = Part(BLOCK, GOOD).slots()
        self.assertEqual(codes(s, expect={'p': 1}, parts=['p']), [])
        self.assertEqual(codes(s, expect={'p': 2}, parts=['p']), ['slot_count'])
        self.assertEqual(codes(s, expect={'q': 2}, parts=['p']), [])                                     # q was not in this run

    def test_wide_openings_are_no_slots(self):
        self.assertEqual(Part(BLOCK, (-5, 45, 3, 6, 5, 25)).slots(), [])
        self.assertEqual(Part(BLOCK, (-5, 45, -5, 6, 10, 15)).slots(), [])                               # an open channel

    def test_support_inside(self):
        s = Part(BLOCK, GOOD).slots(); same = lambda q: q
        self.assertEqual(tc.support_in(s, {(100, 22): 12.0}, same, 0.2), {0: 0.04})                      # x 20.1, y 4.5, z 12
        self.assertEqual(tc.support_in(s, {(100, 60): 12.0, (100, 22): 20.0}, same, 0.2), {})


if __name__ == '__main__':
    unittest.main()
