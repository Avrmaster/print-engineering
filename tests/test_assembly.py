"""The assembly gate on a machine of boxes: a build that goes together, and the ways an instruction can be wrong.

    python3 -m unittest tests.test_assembly -v        (needs uv, or numba + manifold3d + trimesh + scipy; skipped without)"""
import json, os, shutil, subprocess, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'tools', 'assembly'))
NEED = 'trimesh,scipy,networkx,numpy,numba,manifold3d'
try:
    import numba, manifold3d, trimesh  # noqa: F401
    HERE = True
except ImportError:
    HERE = False


class Outside(unittest.TestCase):
    @unittest.skipIf(HERE, 'the engine is here: the tests below run themselves')
    @unittest.skipUnless(shutil.which('uv'), 'no uv')
    def test_with_uv(self):
        r = subprocess.run(['uv', 'run', '-q', '--no-project', '--python', '3.12', '--with', NEED, 'python', '-W', 'ignore', '-m', 'unittest', 'tests.test_assembly'], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])


if HERE:
    import numpy as np
    import asm_core, asm_gate, asm_plan, asm_play, asm_sim, asm_view
    RULES = json.load(open(os.path.join(ROOT, 'rules', 'assembly.json'), encoding='utf-8'))
    T3 = trimesh.creation

    def box(lo, hi): return T3.box(bounds=[lo, hi])
    def cyl(r, z0, z1, at=(0, 0)): return T3.cylinder(r, z1 - z0, sections=40).apply_translation([at[0], at[1], (z0 + z1) / 2])
    def cut(a, *b): return trimesh.boolean.difference([a, *b], engine='manifold')

    class World:
        """a base plate z 0..10 with an insert hole, a lid on it z 10..14, one M3x10 from above, seat z 14"""
        def __init__(self): self.b, self.V, self.I, self.n, self.i = [], [], [], 0, 0

        def add(self, id, mesh, kind='part', **kw):
            v, f = np.asarray(mesh.vertices, float), np.asarray(mesh.faces); self.b.append(dict(id=id, name=id, kind=kind, printed=kind == 'part', v0=self.n, vn=len(v), i0=self.i, **{'in': f.size}, **kw))
            self.V.append(v); self.I.append(f.reshape(-1)); self.n += len(v); self.i += f.size; return self

        def screw(self, id, at, seat=14.0, L=10.0, r=1.5):
            m = trimesh.util.concatenate([cyl(r, seat - L, seat, at), cyl(2.75, seat, seat + 3, at)]); return self.add(id, m, 'screw', pos=[at[0], at[1], seat], axis=[0, 0, -1], len=L, size='M3', head='socket')

        def base(self):
            self.add('base', cut(box([-30, -20, 0], [30, 20, 10]), cyl(1.6, 2, 11))); self.add('lid', cut(box([-30, -20, 10], [30, 20, 14]), cyl(1.7, 9, 15))); return self.screw('M3x10', (0, 0))

        def run(self, steps, only=None, **kw):
            return asm_sim.run(dict(bodies=self.b, steps=steps, **kw), np.vstack(self.V), np.concatenate(self.I), RULES, only, pool=False)

    def step(name, old, new, hw=(), **kw): return dict(name=name, old=old, new=new, hw=list(hw), **kw)
    def codes(res): return sorted({f['code'] for s in res[1] for f in s['finds']} | {f['code'] for f in res[2]})

    class Build(unittest.TestCase):
        def test_screw_length(self):
            class B: pass
            def length(name, L):
                b = B(); b.name = name; b.rec = dict(axis=[0, 0, -1]); b.V = np.array([[0, 0, 0], [0, 0, L]], float); return asm_sim.wrong_length(b)
            self.assertIsNone(length('M3x25 ISO 7380 #1', 26.65)); self.assertIsNone(length('M3x12 DIN 912', 15)); self.assertIsNone(length('M3x8 ISO 10642', 8)); self.assertIsNone(length('wood screw 4x30', 12))
            self.assertIn('26.65', length('M3x25 ISO 7380 + nut, idler axle #1', 25.0))

        def test_goes_together(self):
            r = World().base().run([step('a', ['base'], ['lid'], ['M3x10'])]); self.assertEqual(codes(r), []); s = r[1][-1]
            self.assertEqual(s['screws'][0]['tool'], 'power'); self.assertEqual(s['parts'][0]['how'], 'straight')

        def test_wrong_order_part(self):                             # the incident: two cheeks screwed on, then a part between them that is wider than the way in
            w = World(); w.add('base', cut(box([-40, -20, 0], [40, 20, 10]), cyl(1.6, 2, 11, (0, 0))))
            w.add('cage', cut(box([-40, -20, 10], [40, 20, 60]), box([-30, -15, 9], [30, 15, 50]))); w.add('core', box([-28, -13, 10], [28, 13, 40]))
            self.assertIn('part_blocked', codes(w.run([step('a', ['base'], ['cage']), step('b', ['base', 'cage'], ['core'])])))
            self.assertEqual(codes(w.run([step('a', ['base'], ['core']), step('b', ['base', 'core'], ['cage'])])), [])

        def test_screw_behind_a_wall(self):
            w = World().base(); w.add('roof', box([-30, -20, 30], [30, 20, 34])); w.add('post', box([-30, -20, 14], [-26, 20, 30]))
            r = w.run([step('a', ['base'], ['lid']), step('b', ['base', 'lid'], ['post', 'roof']), step('c', ['base', 'lid', 'post', 'roof'], [], ['M3x10'])])
            self.assertTrue({'tool_none', 'screw_blocked'} & set(codes(r)), codes(r))

        def test_narrow_hole_takes_the_hand_driver(self):            # D6.5 and 30 deep: a 1/4 inch bit shank does not enter
            w = World(); w.add('base', cut(box([-30, -20, 0], [30, 20, 10]), cyl(1.6, 2, 11))); w.add('block', cut(box([-30, -20, 10], [30, 20, 44]), cyl(1.7, 9, 15), cyl(3.25, 14, 45))); w.screw('M3x10', (0, 0))
            r = w.run([step('a', ['base'], ['block'], ['M3x10'])]); self.assertEqual(codes(r), []); self.assertEqual(r[1][-1]['screws'][0]['tool'], 'hand')

        def test_way_with_a_turn(self):                              # out sideways first, then up: a lip over half of the pocket
            w = World(); w.add('base', cut(box([-40, -20, 0], [40, 20, 30]), box([-30, -10, 5], [30, 10, 31]))); w.add('lip', box([-40, -20, 30], [0, 20, 34])); w.add('key', box([-28, -8, 5], [-6, 8, 25]))
            r = w.run([step('a', ['base'], ['lip']), step('b', ['base', 'lip'], ['key'])]); p = [p for s in r[1] for p in s.get('parts', []) if p['ids'] == ['key']][0]
            self.assertTrue(p['ok']); self.assertEqual(p['how'], 'turn')

        def rings(self):                                             # a wheel with a lip under its bore, two bearings from above
            w = World(); w.add('wheel', cut(box([-30, -30, 0], [30, 30, 14]), cyl(12.1, 4, 15), cyl(9, -1, 5)))
            for n, z in (('ring 1', 4), ('ring 2', 9)): w.add(n, cut(cyl(12, z, z + 5), cyl(7.5, z - 1, z + 6)))
            return w

        def test_picture_is_the_checked_motion(self):
            r = self.rings().run([step('a', ['wheel'], ['ring 1', 'ring 2'])]); self.assertEqual(codes(r), []); m = r[1][-1]['play']['moves']
            self.assertEqual({x for q in m for x in q['ids']}, {'ring 1', 'ring 2'}); self.assertTrue(all(q['s'][2] > 0 for q in m if 'ring 2' in q['ids']), m)

        def test_picture_through_a_wall_fails(self):                 # the incident (2026-12-30): the gate had put two bearings in together, the picture pushed one straight through the wheel
            keep = asm_play.Play.solve
            def through(self):
                for m in self.moves:
                    if 'ring 1' in m['ids']: m['d'] = -np.asarray(m['d'], float); self.set(m)
                return self.overlaps()
            asm_play.Play.solve = through
            try: r = self.rings().run([step('a', ['wheel'], ['ring 1', 'ring 2'])])
            finally: asm_play.Play.solve = keep
            self.assertEqual(codes(r), ['play_overlap'])

        def test_seated_screw_stays_seated(self):                    # a later step only tightens it
            r = World().base().run([step('a', ['base'], ['lid'], ['M3x10']), step('b', ['base', 'lid'], [], ['M3x10'])]); self.assertEqual(codes(r), []); p = r[1][-1]['play']
            self.assertEqual([e.get('g') for e in p['seq'] if e['k'] == 's'], [1]); self.assertEqual(max(map(abs, p['hw']['M3x10']['v'])), 0)

        def test_inserts_are_shown_where_the_part_comes_first(self):
            w = World(); w.add('base', cut(box([-30, -20, 0], [30, 20, 10]), cyl(2.1, 4, 11))); w.add('ins', cut(cyl(2.1, 5, 10), cyl(1.6, 4, 11)), 'insert', pos=[0, 0, 10], axis=[0, 0, -1], len=5, size=3, host='base')
            w.add('lid', cut(box([-30, -20, 10], [30, 20, 14]), cyl(1.7, 9, 15))); w.screw('M3x10', (0, 0))
            r = w.run([step('a', [], ['base']), step('b', ['base'], ['lid'], ['M3x10'])]); p = [s['play'] for s in r[1] if s.get('play')]
            self.assertEqual([[i for e in q['seq'] if e['k'] == 'i' for i in e['ids']] for q in p], [['ins'], []]); self.assertGreater(p[0]['hw']['ins']['v'][2], 0)

        def test_square_push_into_a_wall_is_deep(self):              # every corner of the common solid lies on both skins: corners alone say 0
            A, B = [asm_core.Body(dict(id=n, name=n, kind='part'), np.asarray(m.vertices, float), np.asarray(m.faces)) for n, m in (('a', box([-10, -10, -30], [10, 10, 3])), ('b', box([-40, -40, 0], [40, 40, 10])))]
            self.assertAlmostEqual(asm_core.depth(A.manifold ^ B.manifold, A.dist, B.dist), 3, delta=0.15)

        def test_a_torn_mesh_keeps_its_pocket(self):                 # a hole in the skin must not fill the part
            m = cut(box([-20, -20, 0], [20, 20, 20]), box([-15, -15, 5], [15, 15, 21])); v = m.volume; k = np.ones(len(m.faces), bool); k[[1, 7]] = False
            b = asm_core.Body(dict(id='x', name='x', kind='part'), np.asarray(m.vertices, float), np.asarray(m.faces)[k]); self.assertAlmostEqual(b.manifold.volume() / v, 1, delta=0.03)

        def test_forgotten(self):
            self.assertEqual(codes(World().base().run([step('a', ['base'], ['lid'])])), ['hardware_in_no_step'])

        def test_iron(self):
            w = World().base(); w.add('insert', cyl(2.5, 6, 10, (20, 0)), 'insert', pos=[20, 0, 8], axis=[0, 0, -1], host='base')
            self.assertEqual(codes(w.run([step('a', ['base'], ['lid'], ['M3x10'])])), [])        # from the open top of the bare part
            w = World().base(); w.add('cup', cut(box([-30, 30, 0], [30, 70, 60]), cyl(3.2, 10, 40, (0, 50)), box([-20, 40, 40], [20, 60, 50]))); w.add('insert', cyl(2.5, 20, 24, (0, 50)), 'insert', pos=[0, 50, 22], axis=[0, 0, -1], host='cup')
            self.assertIn('iron_blocked', codes(w.run([step('a', ['base'], ['lid'], ['M3x10']), step('b', ['base'], ['cup'])])))

        def test_cache_gives_the_same(self):
            w = World().base(); st = [step('a', ['base'], ['lid'], ['M3x10'])]; a = asm_sim.run(dict(bodies=w.b, steps=st), np.vstack(w.V), np.concatenate(w.I), RULES, None, None, {}, 'x', False)
            b = asm_sim.run(dict(bodies=w.b, steps=st), np.vstack(w.V), np.concatenate(w.I), RULES, None, None, {s['key']: s for s in a[1]}, 'x', False); self.assertEqual(b[3], 0); self.assertEqual(a[1], b[1])

    class Project(unittest.TestCase):
        """steps.json and a model on disk -> plan -> gate -> book, and the book that refuses"""
        def setUp(self):
            self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d); os.makedirs(self.d + '/assembly'); w = World().base(); V = np.vstack(w.V).astype('<f4'); I = np.concatenate(w.I).astype('<u4'); out = []
            with open(self.d + '/assembly/model.bin', 'wb') as f: V.tofile(f); I.tofile(f)
            for b in w.b:
                r = dict(id=b['id'] + ':1/' + b['id'], name=b['id'], comp='', kind=b['kind'], groups=[[b['v0'], b['vn'], b['i0'], b['in']]])
                if b['kind'] == 'screw': r.update(name='M3x10 DIN 912', ax=[0, 0, 1], on=[0, 0, 0])
                out.append(r)
            json.dump(dict(doc='T', version=1, pos_bytes=V.nbytes, bodies=out), open(self.d + '/assembly/model.json', 'w')); self.steps([dict(name='a', title='Lid', on=['base'], add=['lid'], **{'with': ['M3x10*']})])

        def steps(self, s): json.dump(dict(doc='T', title='Box', steps=s), open(self.d + '/assembly/steps.json', 'w'))

        def gate(self, *a): return subprocess.run([sys.executable, '-W', 'ignore', os.path.join(ROOT, 'tools', 'gate', 'gate.py'), *a, '--project', self.d], capture_output=True, text=True)

        def test_all(self):
            r = self.gate('assembly-book'); self.assertEqual(r.returncode, 4, r.stdout)          # no plan yet
            r = self.gate('assembly'); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn('PASS', r.stdout)
            b = [b for b in json.load(open(self.d + '/assembly/plan.json'))['bodies'] if b['kind'] == 'screw'][0]; self.assertEqual((b['axis'], b['head'], b['pos'][2], b['len']), ([0, 0, -1], 'socket', 14.0, 10.0))
            r = self.gate('assembly-book'); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); t = open(self.d + '/assembly/book.html', encoding='utf-8').read(); self.assertIn('data-step="a"', t); self.assertIn('power driver, 50 mm bit × 1', t)
            self.steps([dict(name='a', title='Lid', on=['base'], add=['lid'])]); r = self.gate('assembly'); self.assertEqual(r.returncode, 1); self.assertIn('hardware_in_no_step', r.stdout)
            r = self.gate('assembly-book'); self.assertEqual(r.returncode, 1); self.assertIn('NO BOOK', r.stdout)

        def test_glob_that_finds_nothing(self):
            self.steps([dict(name='a', title='Lid', on=['base'], add=['lidd'])]); r = self.gate('assembly'); self.assertNotEqual(r.returncode, 0); self.assertIn('"lidd" matches no body', r.stdout + r.stderr)

        def test_built_and_accepted_are_told_not_failed(self):
            os.makedirs(self.d + '/gate'); json.dump({'assembly': {'accept': [{'steps': ['-'], 'codes': ['hardware_in_no_step'], 'why': 'test'}]}}, open(self.d + '/gate/settings.json', 'w'))
            self.steps([dict(name='a', title='Lid', on=['base'], add=['lid'])]); r = self.gate('assembly'); self.assertEqual(r.returncode, 0, r.stdout); self.assertIn('accepted -  hardware_in_no_step', r.stdout)


if __name__ == '__main__': unittest.main()
