"""The screw judge on hand-made facts: one screw per way it can fail, and the look-alikes that must pass.

    python3 -m unittest tests.test_screw_core -v"""
import json, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'gate'))
import screw_core as C  # noqa: E402

with open(os.path.join(ROOT, 'rules', 'screw.json'), encoding='utf-8') as _f:
    RULES = json.load(_f)


def screw(**kw):
    s = {'name': 'M4x16 ISO 7380 head #1', 'size': 'M4', 'std': 'ISO 7380', 'seat': [0, 0, 10], 'out': [0, 0, 1], 'head_d': 7.6, 'head_h': 2.2,
         'washers': [], 'on': [], 'host': 'disc', 'seat_off': 0.0, 'under': 5.0, 'wall': 2.7, 'top': 2.2, 'rim': 1.0, 'hits': []}
    s.update(kw)
    return s


def codes(*ss, accept=()):
    return [f['code'] for f in C.judge(list(ss), RULES, accept)['findings']]


class Screws(unittest.TestCase):
    def test_good(self):
        self.assertEqual(codes(screw()), [])
        self.assertEqual(codes(screw(wall=4.2)), [])              # 2.0 below the surface: the deep end

    def test_flat_face(self):                                     # the J4 clamp disc of 2026-12-18
        r = C.judge([screw(wall=0.0)], RULES)
        self.assertEqual([f['code'] for f in r['findings']], ['no_recess'])
        self.assertEqual(r['findings'][0]['value_mm'], -2.2)
        self.assertIn('2.70 deep', r['findings'][0]['fix'])

    def test_recess_sizes(self):
        self.assertEqual(codes(screw(wall=1.5)), ['head_proud'])
        self.assertEqual(codes(screw(wall=2.2)), ['recess_short'])
        self.assertEqual(codes(screw(wall=15.0)), ['recess_deep'])

    def test_thin_under(self):
        self.assertEqual(codes(screw(under=4.0)), ['thin_under_head'])

    def test_washer_may_stand_proud_but_needs_plastic(self):
        self.assertEqual(codes(screw(washers=['washer M3x12x1.5'], wall=0.0, top=3.7)), [])
        self.assertEqual(codes(screw(washers=['washer M3x12x1.5'], wall=0.0, top=3.7, under=2.0)), ['thin_under_head'])

    def test_seat(self):
        self.assertEqual(codes(screw(seat_off=0.3)), ['seat_off'])
        self.assertEqual(codes(screw(seat_off=-0.3)), ['seat_off'])
        self.assertEqual(codes(screw(seat_off=1.0, wall=0.0)), ['head_in_plastic'])
        self.assertEqual(codes(screw(hits=[['disc', 4]])), ['head_clash'])

    def test_not_judged_but_named(self):
        for s in (screw(host=None, on=['Lid']), screw(host=None, touches='disc'), screw(host=None), screw(seat_off=-0.6), screw(seat_off=None), screw(rim=0.2)):
            r = C.judge([s], RULES)
            self.assertEqual((r['findings'], len(r['not_checked'])), ([], 1))

    def test_accept_is_one_place_and_one_code(self):
        a = [{'part': 'disc', 'near': [0, 0, 10], 'codes': ['no_recess'], 'why': 'owner'}]
        self.assertEqual(codes(screw(wall=0.0), accept=a), [])
        self.assertEqual(codes(screw(wall=0.0, under=3.0), accept=a), ['thin_under_head'])
        self.assertEqual(codes(screw(wall=0.0, seat=[0, 5, 10]), accept=a), ['no_recess'])


if __name__ == '__main__':
    unittest.main()
