"""The screw gate end to end in a running Fusion, on tests/fusion_screw_fixture.py: each case gives exactly its findings.
Skipped when Fusion does not answer. The document is closed without saving.

    python3 -m unittest tests.test_screw_fusion -v"""
import contextlib, io, json, os, shutil, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'gate')); sys.path.insert(0, os.path.join(ROOT, 'tools', 'fusion')); sys.path.insert(0, ROOT)
import fusion_rpc  # noqa: E402
import gate  # noqa: E402
import screw_gate  # noqa: E402
from tests.test_thinwall_fusion import CLOSE, fusion_up, text  # noqa: E402

EXPECTED = {'good': set(), 'good_one_body': set(), 'flat_face': {'no_recess'}, 'flat_one_body': {'no_recess'}, 'proud': {'head_proud'},
            'thin': {'thin_under_head', 'recess_deep'}, 'in_plastic': {'head_in_plastic'}, 'floats': {'seat_off'}, 'washer': set(), 'bridge_steps': set()}


@unittest.skipUnless(fusion_up(), 'Fusion does not answer')
class ScrewsInFusion(unittest.TestCase):
    def test_each_case(self):
        fx = fusion_rpc.run_job(text(os.path.join(ROOT, 'tests', 'fusion_screw_fixture.py')), {}, write=True, timeout=120, name='fixture')
        root = tempfile.mkdtemp(prefix='screw_fixture_')
        try:
            os.makedirs(os.path.join(root, 'fusion'))
            with open(os.path.join(root, 'fusion', 'parts.json'), 'w') as f:
                json.dump({'doc': fx['doc'], 'parts': {'block': {'component': 'Block', 'body': 'Block'}}}, f)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = screw_gate.check(root, [], gate)
            self.assertEqual(code, 1, buf.getvalue())
            rec = json.loads(text(os.path.join(root, 'gate', 'results', 'screw', 'block.json')))
        finally:
            fusion_rpc.run_job(CLOSE, {'doc': fx['doc']}, write=True, timeout=30, name='close')
            shutil.rmtree(root, ignore_errors=True)
        self.assertEqual(len(rec['screws']), len(EXPECTED), buf.getvalue())
        got = {c: {f['code'] for f in rec['findings'] if max(abs(f['at'][i] - p[i]) for i in range(3)) < 0.1} for c, p in fx['cases'].items()}
        self.assertEqual(got, EXPECTED, buf.getvalue())


if __name__ == '__main__':
    unittest.main()
