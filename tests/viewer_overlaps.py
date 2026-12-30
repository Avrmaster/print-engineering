"""The poses viewer.html really draws (viewer_poses.mjs), tried for overlaps on the plan's solids: the end-to-end check of asm_play.py + viewer.html.
uv run ... python viewer_overlaps.py <project> <plan.json> <poses.json>"""
import json, multiprocessing as mp, os, sys
import numpy as np
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R + '/tools/assembly', R + '/tools/gate']
import asm_gate, asm_play, asm_sim, gate
root, path, poses = sys.argv[1:4]
mine = (json.loads(gate.text(root + '/gate/settings.json')) or {}).get('assembly') or {}
plan, V, I = asm_gate.load(os.path.join(root, path)); S = asm_sim.Sim(plan, V, I, gate.merge(gate.load_rules('assembly'), mine.get('rules'))); P = json.load(open(poses)); ST = {s['name']: s for s in plan['steps']}
REC = {s['step']: s for s in json.load(open(root + '/gate/results/assembly/steps.json'))['steps']}


def unspun(b, m):
    """a screw turning about its own axis is round: only where it stands counts, not the facets of its mesh"""
    if b.kind != 'screw' or np.allclose(m[:3, :3], np.eye(3)): return m
    a = np.asarray(b.rec['axis'], float)
    if np.linalg.norm(m[:3, :3] @ a - a) > 1e-2: return m
    o = np.asarray(b.rec['pos'], float); q = np.eye(4); q[:3, 3] = m[:3, :3] @ o + m[:3, 3] - o; return q


def one(n):
    p = object.__new__(asm_play.Play); p.s, p.B, p.base, p.memo = S, S.B, {}, {}; s = ST[n]; out = {}; pairs = 0
    ids = [i for i in dict.fromkeys(s['old'] + s['new'] + list(REC[n]['play']['hw'])) if S.B[i].kind not in ('belt', 'soft')]; E = np.eye(4)
    for t, o in P[n]:
        M = {i: np.array(o[i]).reshape(4, 4).T if o.get(i) else E for i in ids if o.get(i, 1) != 0}; M = {i: unspun(S.B[i], m) for i, m in M.items()}; k = list(M); mv = {i for i in k if not np.allclose(M[i], E, atol=3e-3)}
        C = np.array([M[i][:3, :3] @ ((S.B[i].lo + S.B[i].hi) / 2) + M[i][:3, 3] for i in k]); H = np.array([np.abs(M[i][:3, :3]) @ ((S.B[i].hi - S.B[i].lo) / 2) for i in k])
        for a in mv:
            q = k.index(a)
            for j in np.flatnonzero((np.abs(C - C[q]) < H + H[q] - .02).all(1)):
                b = k[j]
                if a == b or (b in mv and b < a): continue
                Rr = np.linalg.inv(M[b]) @ M[a]
                if np.allclose(Rr, E, atol=3e-3): continue
                pairs += 1; d = p.deep(a, b, Rr)
                # a screw in its thread: the depth read off a large mesh scatters by 0.2
                if d > p.limit(a, b) + (0.25 if 'screw' in (S.B[a].kind, S.B[b].kind) else 0.05): out[a, b] = max(d, out.get((a, b), 0))
    return n, pairs, [(S.B[a].name, S.B[b].name, round(d, 2)) for (a, b), d in out.items()]


if __name__ == '__main__':
    with mp.get_context('fork').Pool(max(1, (os.cpu_count() or 2) - 2)) as pl: R = pl.map(one, list(P), chunksize=1)
    bad = [r for r in R if r[2]]
    for n, _, o in bad: print(n, o[:6])
    print('%d steps, %d poses, %d close pairs tried, %d step(s) with an overlap' % (len(R), sum(map(len, P.values())), sum(r[1] for r in R), len(bad))); sys.exit(bool(bad))
