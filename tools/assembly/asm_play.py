"""What a book shows of a step, as one motion that is checked before anybody sees it.

The gate takes a step apart (asm_sim); this turns that record round into the moves of the picture, one thing at a time, in the
gate's own order: heat-set inserts into the bare parts, parts along the ways the gate found, small hardware, screws with their tool.
Every pose of it is then tried for solids standing in each other: the moving thing against all that is drawn, also what still waits.
A thing that waits in the way waits farther out, or stays unseen until its turn; what is left is the finding `play_overlap`.
viewer.html draws exactly these moves (same pose formulas), nothing of its own.

play = { moves: [{ids, p: [[x, y, z] | [x, y, z, 9 of the turn]], c, s: straight on from the last point, h: unseen before its turn}],   in the order they come in
         hw:    {id: {v: how far it waits out, ride: [moves it goes along with], h}},
         seq:   [{k: 'i' | 'h', ids} | {k: 'p', m} | {k: 's', id, g: seated before, tool, at, dir, turn: [joint, deg], far, hop}] }
Pose of a body: joint * (moves it is in, last one outermost, each at its own share of the way) * its own v."""
import math
import numpy as np
from scipy.spatial.transform import Rotation, Slerp
import asm_core as c

FAR = (90.0, 60.0, 35.0, 18.0, 8.0)
SOFT = ('belt', 'soft')


def way(m):
    """points of a move, home first: [(at, t, R)], length"""
    pts = [(np.zeros(3), np.eye(3))] + [(np.asarray(a[:3], float), np.asarray(a[3:], float).reshape(3, 3) if len(a) > 3 else np.eye(3)) for a in m['p']]
    pts.append((pts[-1][0] + np.asarray(m['s'], float), pts[-1][1])); at = 0.0; out = []
    for i, (t, R) in enumerate(pts):
        if i: at += max(float(np.linalg.norm(t - pts[i - 1][0])), 6.0)
        out.append((at, t, R))
    return out, at


def along(m, u):
    """4x4 of a move at share u of its way out (0 = home)"""
    pts, L = way(m); x = u * L; i = 1
    while i < len(pts) - 1 and pts[i][0] < x: i += 1
    (a0, t0, R0), (a1, t1, R1) = pts[i - 1], pts[i]; k = min(1.0, max(0.0, (x - a0) / (a1 - a0)))
    R = R0 if np.allclose(R0, R1) else Slerp([0, 1], Rotation.from_matrix([R0, R1]))(k).as_matrix()
    M = np.eye(4); M[:3, :3] = R; C = np.asarray(m.get('c') or [0, 0, 0], float); M[:3, 3] = C + t0 + (t1 - t0) * k - R @ C; return M


def turned(j, deg):
    M = np.eye(4); R = c.rot(j['axis'], deg); o = np.asarray(j['at'], float); M[:3, :3] = R; M[:3, 3] = o - R @ o; return M


class Play:
    def __init__(self, sim, job, rec, into=None):
        self.s = sim; self.B = sim.B; st = sim.p['steps'][job['step']]; B = self.B
        self.ins = job.get('inserts', []); self.J = {j['name']: j for j in sim.p.get('joints', [])}; self.base = {}; self.memo = {}
        self.drawn = [i for i in dict.fromkeys(st['old'] + st['new'] + st['hw'] + self.ins)]
        self.moves, self.seq = [], []; ks = {q['id']: q for q in rec['screws']}
        for k, x in reversed(rec['seq']):
            if k == 'p':
                p = rec['parts'][x]; ids = set(p['ids']); vis = [b for b in ids if b in self.drawn] or list(ids)
                d = c.unit(p.get('dir') or (-np.asarray(into, float) if into else [0, 0, 1])); V = np.vstack([B[b].V for b in vis]) @ d; e = float(np.ptp(V)) + 10; size = float(np.max(np.ptp(np.vstack([B[b].V for b in vis]), 0)))
                self.moves.append(dict(ids=sorted(ids), p=[a for a in (p.get('path') or [])[:-1]], c=p.get('c'), d=d, L=min(e, max(25.0, 0.8 * size)), n=0, h=0)); self.seq.append(dict(k='p', m=len(self.moves) - 1))
            elif k == 'h':
                if self.seq and self.seq[-1]['k'] == 'h': self.seq[-1]['ids'].append(x)
                else: self.seq.append(dict(k='h', ids=[x]))
            elif ks[x].get('tool'): self.seq.append(self.screw(ks[x]))
        ag = [self.screw(q) for q in rec['screws'] if q.get('again') and q.get('tool')]; ag.sort(key=lambda e: e['turn'][0] if e.get('turn') else '')
        self.seq += ag
        if self.ins: self.seq.insert(0, dict(k='i', ids=list(self.ins)))
        self.hw = {}
        for n, e in enumerate(self.seq):
            for h in e.get('ids', []) + ([e['id']] if e['k'] == 's' else []): self.hw[h] = self.own(h, n, e)
        self.still = [i for i in st['new'] if not any(i in m['ids'] for m in self.moves)]
        for m in self.moves: self.set(m)

    @staticmethod
    def set(m): m['s'] = [round(float(x) * m['L'] * 1.45 ** m['n'], 2) for x in m['d']]

    def screw(self, q):
        n = q.get('note') or {}; e = dict(k='s', id=q['id'], tool=q['tool'], at=q['at'], dir=n.get('dir') or (-c.unit(self.B[q['id']].rec['axis'])).round(4).tolist())
        if q.get('again'): e['g'] = 1
        if n.get('turn'): e['turn'] = [n['turn'][0], (n['turn'][1] + 180) % 360 - 180]
        return e

    def own(self, h, n, e):
        """where a fastener can wait: the ways to show it, best first"""
        b = self.B[h]; a = c.unit(b.rec['axis']); L = float(b.rec.get('len') or 0)
        if b.kind == 'insert':
            host = b.rec.get('host') or (b.rec.get('touch') or [None])[0]; w = c.ways_out([b], [self.B[host]], [-a, a], 0.8) if host in self.B else [(0,), (1,)]
            out = -a if w[0][0] <= w[1][0] else a; hold = {host}; ex = [12.0, 7.0]
        else:
            out = -a; ex = [L + 14, L + 6, L + 2] if b.kind == 'screw' else [L + 8, L + 3] if b.kind == 'dowel' else [8.0, 5.0]
            sc = h if b.kind == 'screw' else next((x['id'] for x in self.seq if x['k'] == 's' and np.linalg.norm(np.cross(self.B[x['id']].V.mean(0) - b.V.mean(0), a)) < 1.0 and abs((self.B[x['id']].V.mean(0) - b.V.mean(0)) @ a) < 40), None)
            hold = self.s.holds(sc) if sc else {x for m in self.moves for x in m['ids'] if x != h and self.s.touch(h, x)}
        idx = {id(x): k for k, x in enumerate(self.seq)}; when = {x['m']: k for k, x in enumerate(self.seq) if x['k'] == 'p'}
        mine = [m for m, v in enumerate(self.moves) if h in v['ids'] or hold & set(v['ids'])]; me = idx[id(e)]
        must = [m for m in mine if when[m] > me]; may = [m for m in mine if when[m] < me][-1:]
        if e.get('g'): return dict(n=0, opts=[(0.0, must + may, 0)], out=out)
        o = [(x, may + must, 0) for x in ex] + ([(x, must, 0) for x in ex] if may else []) + [(x, must + may, 1) for x in ex + [3.0, 0.0]]
        return dict(n=0, opts=o, out=out)

    # ---- one pose of everything ----
    def pose(self, i, mu, hu, ang):
        M = np.eye(4); h = self.hw.get(i); ride = h['opts'][h['n']][1] if h else None
        for k in range(len(self.moves) - 1, -1, -1):
            if (k in ride) if h else (i in self.sets[k]):
                if mu[k]: M = M @ self.at(k, mu[k])
        if h and hu.get(i): T = np.eye(4); T[:3, 3] = h['out'] * h['opts'][h['n']][0] * hu[i]; M = M @ T
        for n, a in ang.items():
            if a and i in self.jset[n]: M = turned(self.J[n], a) @ M
        return M

    def at(self, k, u):
        q = (k, round(u, 4), self.moves[k]['n'])
        if q not in self.memo: self.memo[q] = along(self.moves[k], u)
        return self.memo[q]

    def deep(self, a, b, R):
        """how deep a (moved by R against b) stands in b, over what it does at rest"""
        A, S = self.B[a], self.B[b]; q = (a, b, tuple(R[:3].round(2).ravel()))
        if q in self.memo: return self.memo[q]
        lo, hi = A.lo, A.hi; C = np.array([[(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)]) @ R[:3, :3].T + R[:3, 3]; d = 0.0
        if np.all(C.min(0) < S.hi - 0.02) and np.all(S.lo + 0.02 < C.max(0)):
            I = A.manifold.transform(R[:3]) ^ S.manifold
            if not I.is_empty() and I.volume() > 0.3:
                for k in (6, 120):                                   # the quick answer is never too small: only a bad one is asked again, exactly
                    d = c.depth(I, lambda P: A.dist((P - R[:3, 3]) @ R[:3, :3], k), lambda P: S.dist(P, k))
                    if d <= 0.5: break
        self.memo[q] = d; return d

    def limit(self, a, b):
        k = (a, b)
        if k not in self.base:
            hw = self.B[a].kind not in ('part',) or self.B[b].kind not in ('part',); t = self.s.tol([a, b])[0]
            self.base[k] = max(t + 0.1, 0.8 if hw else 0.0, self.deep(a, b, np.eye(4)) + 0.2)
        return self.base[k]

    def states(self):
        """every pose the picture goes through: (event, moves' shares, hardware's shares, joint angles, the ids that move, their share)"""
        mu = [1.0] * len(self.moves); hu = {h: 1.0 for h in self.hw}; ang = {}; yield -1, list(mu), dict(hu), {}, None, 1.0
        for n, e in enumerate(self.seq):
            if e['k'] == 'p':
                k = e['m']; L = way(self.moves[k])[1]; N = max(4, math.ceil(L / 3.0))
                for i in range(N + 1): mu[k] = 1 - i / N; yield n, list(mu), dict(hu), dict(ang), 'm', mu[k]
            else:
                if e['k'] == 's':
                    to = {e['turn'][0]: e['turn'][1]} if e.get('turn') else {}; full = {j: 0.0 for j in {**ang, **to}}; full.update(to); was = {j: ang.get(j, 0.0) for j in full}
                    N = math.ceil(max([abs(full[j] - was[j]) for j in full] or [0]) / 3.0)
                    for i in range(1, N + 1): ang = {j: was[j] + (full[j] - was[j]) * i / N for j in full}; yield n, list(mu), dict(hu), dict(ang), 'j', i / N
                ids = e.get('ids') or [e['id']]; ex = max(self.hw[h]['opts'][self.hw[h]['n']][0] for h in ids); N = max(1, math.ceil(ex / 2.5))
                for i in range(N + 1):
                    for h in ids: hu[h] = 1 - i / N
                    yield n, list(mu), dict(hu), dict(ang), 'h', 1 - i / N
        if any(ang.values()):
            N = math.ceil(max(map(abs, ang.values())) / 3.0); was = dict(ang)
            for i in range(1, N + 1): yield len(self.seq), list(mu), dict(hu), {j: a * (1 - i / N) for j, a in was.items()}, 'j', i / N

    def prepare(self):
        self.sets = [set(m['ids']) for m in self.moves]; self.jset = {n: set(j['moves']) for n, j in self.J.items()}; self.when = {}
        for n, e in enumerate(self.seq):
            if e['k'] == 'p':
                if self.moves[e['m']]['h']:
                    for i in self.moves[e['m']]['ids']: self.when[i] = max(n, self.when.get(i, 0)) if i in self.when else n
            else:
                for h in e.get('ids') or [e['id']]:
                    if self.hw[h]['opts'][self.hw[h]['n']][2]: self.when[h] = n
        for h, v in self.hw.items():                                # it cannot be seen before the part it waits on
            for m in v['opts'][v['n']][1]:
                if self.moves[m]['h'] and h not in self.when: self.when[h] = next(n for n, e in enumerate(self.seq) if e['k'] == 'p' and e['m'] == m)

    def overlaps(self, first=False):
        """[(event, a, b, mm)]: every pair of drawn solids that stand in each other somewhere on the way"""
        self.prepare(); solid = [i for i in self.drawn if self.B[i].kind not in SOFT]; out = {}; last = {}; tools = []
        for n, mu, hu, ang, what, u in self.states():
            P = {i: self.pose(i, mu, hu, ang) for i in solid}; seen = [i for i in solid if self.when.get(i, -1) <= n]
            mv = [i for i in seen if i not in last or not np.allclose(last[i], P[i], atol=1e-4)] if n >= 0 else [i for i in seen if not np.allclose(P[i], np.eye(4))]
            fresh = [i for i in seen if self.when.get(i) == n and i not in mv]; mv += fresh; ms = set(mv)
            lo = {}; hi = {}
            for i in seen:
                b = self.B[i]; m = (b.lo + b.hi) / 2; h = (b.hi - b.lo) / 2; q = P[i][:3, :3] @ m + P[i][:3, 3]; r = np.abs(P[i][:3, :3]) @ h; lo[i], hi[i] = q - r, q + r
            if mv:
                LO = np.array([lo[i] for i in seen]); HI = np.array([hi[i] for i in seen])
                for a in mv:
                    for k in np.flatnonzero((LO < hi[a] - .02).all(1) & (lo[a] + .02 < HI).all(1)):
                        b = seen[k]
                        if a == b or (b in ms and b < a): continue
                        R = np.linalg.inv(P[b]) @ P[a]
                        if np.allclose(R, np.eye(4), atol=1e-3): continue
                        d = self.deep(a, b, R)
                        if d > self.limit(a, b) and d > out.get((n, a, b), 0): out[n, a, b] = d
            last = P
            if what == 'h' and n < len(self.seq) and self.seq[n]['k'] == 's' and u in (0.0, 1.0): tools.append((n, P, seen, u))
        for n, P, seen, u in tools:
            for b, d in self.tool(n, P, seen, 0.0).items():
                if u or not self.seq[n].get('g'): out[n, 'tool', b] = max(d, out.get((n, 'tool', b), 0))
        self.tools = {n: (P, seen) for n, P, seen, u in tools if u == 0.0}
        return sorted((n, a, b, round(d, 2)) for (n, a, b), d in out.items())

    def tool(self, n, P, seen, lift, at=None):
        """what the tool of screw n stands in, `lift` mm off the head along itself: {id: mm}"""
        e = self.seq[n]; T = dict(self.s.tools(self.B[e['id']])).get(e['tool'])
        if not T or T['form'] != 'straight': return {}
        M = P[e['id']]; p = (M[:3, :3] @ np.asarray(e['at'], float) + M[:3, 3]) if at is None else at; d = M[:3, :3] @ c.unit(e['dir'])
        out = {}; z = lift + (0.4 if abs(d @ (M[:3, :3] @ -c.unit(self.B[e['id']].rec['axis']))) > .9999 else 1.0); segs = []
        for r, L in self.s.slim(T, self.s.r['tools']['slack'])['segments']: segs.append((z, z + L, r)); z += L
        for b in seen:
            if b == e['id'] or self.B[b].kind in SOFT: continue
            Q = np.linalg.inv(P[b]); q = Q[:3, :3] @ p + Q[:3, 3]; f = Q[:3, :3] @ d; t = max(c._cyl(self.B[b], q, f, *s) for s in segs)
            if t > 0.3: out[b] = t
        return out

    def solve(self):
        """let what waits in the way wait elsewhere; the overlaps that stay are real"""
        who = {}
        for n, e in enumerate(self.seq):
            for h in e.get('ids') or ([e['id']] if e['k'] == 's' else []): who[h] = n
        bad = []
        for turn in range(24):
            bad = self.overlaps(); moved = set()
            for n, a, b, d in bad:
                for x in (a, b) if a != 'tool' else (b, self.seq[n]['id']):
                    if x in moved: break
                    v = self.hw.get(x)
                    if v and who[x] >= n and v['n'] + 1 < len(v['opts']): v['n'] += 1; moved.add(x); break
                    k = [e['m'] for i, e in enumerate(self.seq) if e['k'] == 'p' and x in self.sets[e['m']] and i > n]       # its moves still to come: they decide where it waits
                    k = [m for m in k if not self.moves[m]['h']] if not v else []
                    if k:
                        m = self.moves[k[0]]
                        if m['n'] < 3: m['n'] += 1
                        else: m['h'], m['n'] = 1, 0
                        self.set(m); moved.add(x); break
            if not moved: break
        return bad

    def tools_in(self):
        """how far each tool comes in from, and whether it can hop over from the head before"""
        for n, e in enumerate(self.seq):
            if e['k'] != 's' or n not in self.tools: continue
            P, seen = self.tools[n]; e['far'] = next((f for f in FAR if not any(self.tool(n, P, seen, x) for x in np.linspace(f / 4, f, 4))), 0.0)
            q = self.seq[n - 1] if n else {}
            if q.get('k') == 's' and q['tool'] == e['tool'] and not e.get('turn') and not q.get('turn') and c.unit(q['dir']) @ c.unit(e['dir']) > .999:
                v = self.hw[e['id']]; M = P[e['id']]; h0 = P[q['id']][:3] @ np.r_[q['at'], 1]; h1 = M[:3] @ np.r_[np.asarray(e['at']) + v['out'] * v['opts'][v['n']][0], 1]
                if not any(self.tool(n, P, [s for s in seen if s != q['id'] or k > .3], 26 * math.sin(math.pi * k), h0 + (h1 - h0) * k) for k in (.15, .3, .45, .6, .75, .9)): e['hop'] = 1

    def V0(self, h): return np.asarray(self.B[h].rec['pos'], float)

    def data(self):
        o = lambda h: self.hw[h]['opts'][self.hw[h]['n']]
        return dict(moves=[dict(ids=[i for i in m['ids'] if i in self.drawn], p=[[round(float(x), 3) for x in q] for q in m['p']], s=m['s'], **({'c': m['c']} if m.get('c') else {}), **({'h': 1} if m['h'] else {})) for m in self.moves],
                    hw={h: dict(v=(v['out'] * o(h)[0]).round(2).tolist(), ride=sorted(o(h)[1]), k=self.B[h].kind, o=(self.V0(h)).round(3).tolist(), a=c.unit(self.B[h].rec['axis']).round(5).tolist(), **({'h': 1} if o(h)[2] else {})) for h, v in self.hw.items()}, seq=self.seq)


def make(sim, job, rec, into=None):
    """(play, overlaps left)"""
    p = Play(sim, job, rec, into); bad = p.solve(); p.tools_in(); return p.data(), bad
