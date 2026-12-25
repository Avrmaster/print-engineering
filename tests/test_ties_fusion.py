"""The tie-slot gate end to end in a running Fusion, on tests/fusion_ties_fixture.py: each case gives exactly its
findings. Skipped when Fusion does not answer. The document is closed without saving.

    python3 -m unittest tests.test_ties_fusion -v"""
import contextlib, io, json, math, os, shutil, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'gate')); sys.path.insert(0, os.path.join(ROOT, 'tools', 'fusion')); sys.path.insert(0, ROOT)
import fusion_rpc  # noqa: E402
import gate  # noqa: E402
import ties_gate  # noqa: E402
from tests.test_thinwall_fusion import CLOSE, fusion_up, text  # noqa: E402

EXPECTED = {'upright': set(), 'small': {'slot_small'}, 'corner': set(), 'u': {'not_straight'}, 'flat': {'flat_ceiling'}, 'board': {'mouth_blocked'},
            'thin': set(), 'weak': {'thin_strap'}}


@unittest.skipUnless(fusion_up(), 'Fusion does not answer')
class TiesInFusion(unittest.TestCase):
    def test_each_case(self):
        fx = fusion_rpc.run_job(text(os.path.join(ROOT, 'tests', 'fusion_ties_fixture.py')), {}, write=True, timeout=120, name='fixture')
        root = tempfile.mkdtemp(prefix='ties_fixture_')
        try:
            os.makedirs(os.path.join(root, 'fusion'))
            with open(os.path.join(root, 'fusion', 'parts.json'), 'w') as f:
                json.dump({'doc': fx['doc'], 'parts': {'block': {'component': 'Block', 'body': 'Block', '3mf': [{'file': 'x.3mf', 'object': 'Block', 'face': '-z'}]}}}, f)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = ties_gate.check(root, [], gate)
            self.assertEqual(code, 1, buf.getvalue())
            rec = json.loads(text(os.path.join(root, 'gate', 'results', 'ties', 'block.json')))
        finally:
            fusion_rpc.run_job(CLOSE, {'doc': fx['doc']}, write=True, timeout=30, name='close')
            shutil.rmtree(root, ignore_errors=True)
        got = {c: {f['code'] for f in rec['findings'] if math.dist(f['at'], p) < 9} for c, p in fx['cases'].items()}
        self.assertEqual(got, EXPECTED, buf.getvalue())
        self.assertTrue(all(any(math.dist(s['at'], p) < 9 for s in rec['slots']) for p in fx['cases'].values()), buf.getvalue())


if __name__ == '__main__':
    unittest.main()
