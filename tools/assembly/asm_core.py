"""Assembly simulation: can a person really put the model together in the order of its instruction?

Works on a plan (bodies + ordered steps, see plan format in asm_gate.py) and answers by geometry only:
  parts   every step is taken apart again in reverse; a part that cannot leave without going through a built one is a finding
  screws  the way out of the hole, then a real tool on the head: a power driver first, thinner / bent tools as a downgrade
  order   parts never placed, screws in no step or in two, a screw put in before the parts it holds are there
  inserts the soldering iron reaches every heat-set insert of the bare part
  belts   a closed belt comes off its pulleys along their axis (belts are soft: only this is checked)

Why reverse: a built state is one known pose, and a way out is a way in. A straight way out is exact (depth maps along the
direction, no steps to fall between); a way with a turn is searched with solid intersections."""
import math
import numpy as np
import manifold3d as m3
import numba as nb
from scipy import ndimage
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

AX = [np.array(v, float) for v in ((0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))]


def unit(v):
    v = np.asarray(v, float); return v / (np.linalg.norm(v) or 1.0)


def frame(z):
    z = unit(z); h = np.array([0, 0, 1.0]) if abs(z[2]) < 0.9 else np.array([1.0, 0, 0])
    x = unit(np.cross(h, z)); return np.stack([x, np.cross(z, x), z])          # rows: world -> (x, y, along z)


def rot(axis, deg):
    k = unit(axis); t = math.radians(deg); K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


@nb.njit(cache=True)
def _raster(V, T, lo0, lo1, px, W, H, buf, who, idx, sign):
    """depth map: buf = max of sign*z of the triangles over every pixel centre; who = which body gave it"""
    for t in range(T.shape[0]):
        a, b, c = V[T[t, 0]], V[T[t, 1]], V[T[t, 2]]
        x0 = (min(a[0], b[0], c[0]) - lo0) / px; x1 = (max(a[0], b[0], c[0]) - lo0) / px
        y0 = (min(a[1], b[1], c[1]) - lo1) / px; y1 = (max(a[1], b[1], c[1]) - lo1) / px
        i0 = max(0, int(math.ceil(x0 - 0.5))); i1 = min(W - 1, int(math.floor(x1 - 0.5)))
        j0 = max(0, int(math.ceil(y0 - 0.5))); j1 = min(H - 1, int(math.floor(y1 - 0.5)))
        if i1 < i0 or j1 < j0: continue
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12: continue
        for i in range(i0, i1 + 1):
            x = lo0 + (i + 0.5) * px
            for j in range(j0, j1 + 1):
                y = lo1 + (j + 0.5) * px
                u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
                if u < -1e-9: continue
                v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
                if v < -1e-9 or u + v > 1 + 1e-9: continue
                z = sign * (u * a[2] + v * b[2] + (1 - u - v) * c[2])
                if z > buf[i, j]:
                    buf[i, j] = z; who[i, j] = idx


def _close(F):
    """triangles over the holes of a mesh: each boundary loop gets a fan"""
    F = np.asarray(F); E = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); have = {(a, b) for a, b in E.tolist()}; nxt = {}
    for a, b in have:
        if (b, a) not in have: nxt.setdefault(b, []).append(a)       # the missing side runs the other way
    new = []
    while nxt:
        s = next(iter(nxt)); loop = [s]; x = s
        while x in nxt:
            y = nxt[x].pop()
            if not nxt[x]: del nxt[x]
            if y == s: break
            if y in loop:                                            # a loop inside the loop: close it by itself
                i = loop.index(y); new += [(y, loop[j], loop[j + 1]) for j in range(i + 1, len(loop) - 1)]; loop = loop[:i + 1]
            else: loop.append(y)
            x = y
        new += [(s, loop[j], loop[j + 1]) for j in range(1, len(loop) - 1)]
    return np.vstack([F, np.array(new, F.dtype)]) if new else F


class Body:
    """one rigid piece: a part or a fastener, in its place in the finished model"""
    def __init__(self, rec, V, T):
        self.id = rec['id']; self.name = rec.get('name') or rec['id']; self.kind = rec.get('kind', 'part'); self.rec = rec
        self.V = np.asarray(V, float); self.T = np.asarray(T, np.int64)
        self.lo, self.hi = self.V.min(0), self.V.max(0); self._m = self._pts = self._tree = None; self.solid = True

    @property
    def manifold(self):
        if self._m is None:
            def make(V, T):
                try:
                    me = m3.Mesh(vert_properties=np.asarray(V, np.float32), tri_verts=np.asarray(T, np.uint32)); me.merge(); M = m3.Manifold(me)
                    return M if M.volume() > 0 else None
                except Exception:
                    return None
            M = make(self.V, self.T)
            if M is None:                                            # an open mesh: close it piece by piece, else its hull (said in the report)
                import trimesh
                out = []; want = 0.0
                for t in trimesh.Trimesh(self.V, self.T, process=True).split(only_watertight=False):
                    if abs(t.volume) < 0.5: continue                 # crumbs
                    want += abs(t.volume); best = None
                    for digits in (3, 2, 1):
                        q = t.copy(); q.merge_vertices(digits_vertex=digits); q.update_faces(q.nondegenerate_faces()); q.update_faces(q.unique_faces()); q.fix_normals(); k = make(q.vertices, _close(q.faces))
                        if k is not None and (best is None or abs(k.volume() - abs(t.volume)) < abs(best.volume() - abs(t.volume))): best = k
                        if best is not None and abs(best.volume() - abs(t.volume)) < 0.02 * abs(t.volume): break
                    if best is None or abs(best.volume() - abs(t.volume)) > 0.05 * abs(t.volume): self.solid = False
                    if best is not None: out.append(best)
                M = m3.Manifold.batch_boolean(out, m3.OpType.Add) if out else m3.Manifold.hull_points(self.V)
            self._m = M
        return self._m

    def points(self, gap=0.9):
        if self._pts is None:
            A, B, C = self.V[self.T[:, 0]], self.V[self.T[:, 1]], self.V[self.T[:, 2]]
            area = 0.5 * np.linalg.norm(np.cross(B - A, C - A), axis=1); per = gap * gap * 0.6
            if area.sum() / per > 400000: per = area.sum() / 400000
            n = np.maximum(1, np.ceil(area / per).astype(int)); t = np.repeat(np.arange(len(self.T)), n)
            r = np.random.default_rng(1).random((len(t), 2)); f = r.sum(1) > 1; r[f] = 1 - r[f]
            self._of = np.r_[np.full(len(self.V), -1), t]; self._pts = np.vstack([self.V, A[t] + (B[t] - A[t]) * r[:, :1] + (C[t] - A[t]) * r[:, 1:]])
        return self._pts

    def dist(self, P, k=6):
        """distance of points to the skin: exact on the triangles of the nearest samples (the samples alone are up to 0.6 off).
        Never too small; a larger k takes away what is too large where many small faces crowd round a big one"""
        d, n = self.tree.query(P, k=min(6, len(self.points()))); best = d[:, 0].copy(); of = self._of[n]
        for j in range(of.shape[1]):
            m = of[:, j] >= 0
            if m.any(): best[m] = np.minimum(best[m], _tri(P[m], *(self.V[self.T[of[m, j], i]] for i in range(3))))
        far = np.flatnonzero(best > 0.1)
        if k > 6 and len(far):                                       # once more, each triangle once a point
            of = np.sort(self._of[self.tree.query(P[far], k=min(k, len(self.points())))[1]], 1); new = of >= 0; new[:, 1:] &= of[:, 1:] != of[:, :-1]; r, q = np.nonzero(new)
            np.minimum.at(best, far[r], _tri(P[far[r]], *(self.V[self.T[of[r, q], i]] for i in range(3))))
        return best

    @property
    def tree(self):
        if self._tree is None: self._tree = cKDTree(self.points())
        return self._tree


@nb.njit(cache=True)
def _tri(P, A, B, C):
    """distance of each point to its triangle (closest point by region, Ericson)"""
    out = np.empty(len(P))
    for i in range(len(P)):
        p, a, b, c = P[i], A[i], B[i], C[i]; ab, ac, ap = b - a, c - a, p - a; d1, d2 = (ab * ap).sum(), (ac * ap).sum(); bp = p - b; d3, d4 = (ab * bp).sum(), (ac * bp).sum(); cp = p - c; d5, d6 = (ab * cp).sum(), (ac * cp).sum()
        vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4; s = va + vb + vc
        if d1 <= 0 and d2 <= 0: q = a
        elif d3 >= 0 and d4 <= d3: q = b
        elif d6 >= 0 and d5 <= d6: q = c
        elif vc <= 0 and d1 >= 0 and d3 <= 0: q = a + ab * (d1 / max(d1 - d3, 1e-30))
        elif vb <= 0 and d2 >= 0 and d6 <= 0: q = a + ac * (d2 / max(d2 - d6, 1e-30))
        elif va <= 0 and d4 - d3 >= 0 and d5 - d6 >= 0: q = b + (c - b) * ((d4 - d3) / max((d4 - d3) + (d5 - d6), 1e-30))
        elif s > 0: q = a + ab * (vb / s) + ac * (vc / s)
        else: q = a
        out[i] = np.sqrt(((p - q) ** 2).sum())
    return out


def thickest(mask, px):
    """(thickness in mm of the thickest place of a mask, that pixel)"""
    if not mask.any(): return 0.0, None
    a, b = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0)); m = mask[a[0]:a[-1] + 1, b[0]:b[-1] + 1]
    d = ndimage.distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]; k = np.unravel_index(np.argmax(d), d.shape)
    return max(0.0, (2 * d[k] - 1) * px), (k[0] + a[0], k[1] + b[0])


def ways_out(movers, statics, dirs, tol, shift=None, px=None, first=None):
    """straight ways out of `movers` (one rigid group) past `statics`: per direction (blocked thickness, blockers {id: mm}, point)
    exact for a move to infinity: over every pixel, static material ahead of the group's rearmost material is in the way
    first: a list = only yes or no is asked: stop at the first body in the way (it is kept in the list and tried first next time)"""
    out = []
    if isinstance(tol, dict):                                        # each moving body has its own fit: what snaps in may, the part it sits on may not
        cls = sorted({tol[b.id] for b in movers}); res = [ways_out([b for b in movers if tol[b.id] == t], statics, dirs, t, shift, px, first) for t in cls]
        for k in range(len(dirs)):
            t, w = max(zip(cls, (q[k] for q in res)), key=lambda x: (x[1][0] > x[0], x[1][0] - x[0])); out.append((w[0] / t, w[1], w[2]))
        return out
    for d in dirs:
        R = frame(d); mv = [(b.V + (0 if shift is None else shift)) @ R.T for b in movers]
        lo = np.min([v.min(0) for v in mv], 0); hi = np.max([v.max(0) for v in mv], 0)
        p = px or float(np.clip(max(hi[0] - lo[0], hi[1] - lo[1]) / 700, 0.12, 0.35)); W = int((hi[0] - lo[0]) / p) + 2; H = int((hi[1] - lo[1]) / p) + 2
        rear = np.full((W, H), -np.inf); who = np.zeros((W, H), np.int32)
        for b, v in zip(movers, mv): _raster(v, b.T, lo[0], lo[1], p, W, H, rear, who, 0, -1.0)
        rear = -rear; worst, blk, at = 0.0, {}, None
        front = np.full((W, H), -np.inf); fw = np.full((W, H), -1, np.int32); cand = []
        for k, s in enumerate(statics):
            c = np.array([[(s.lo, s.hi)[i][0], (s.lo, s.hi)[j][1], (s.lo, s.hi)[l][2]] for i in (0, 1) for j in (0, 1) for l in (0, 1)]) @ R.T
            if c[:, 2].max() <= lo[2] or np.any(c.max(0)[:2] < lo[:2]) or np.any(c.min(0)[:2] > hi[:2]): continue
            cand.append((k, s))
        if first: cand.sort(key=lambda ks: first.index(ks[1].id) if ks[1].id in first else 99)
        stop = 0.0
        for k, s in cand:
            v = s.V @ R.T
            one = np.full((W, H), -np.inf); w1 = np.full((W, H), -1, np.int32)
            _raster(v, s.T, lo[0], lo[1], p, W, H, one, w1, k, 1.0)
            hit = np.isfinite(rear) & (one > rear + 0.05)
            if hit.any():
                th, q = thickest(hit, p)
                if th > tol:
                    blk[s.id] = round(th, 2)
                    if first is not None:
                        if s.id in first: first.remove(s.id)
                        first.insert(0, s.id); del first[12:]; stop = th; break
                m = one > front; front[m] = one[m]; fw[m] = k
        if stop: out.append((stop, blk, None)); continue
        hit = np.isfinite(rear) & (front > rear + 0.05); worst, q = thickest(hit, p)
        if q is not None: at = (np.array([lo[0] + (q[0] + .5) * p, lo[1] + (q[1] + .5) * p, front[q]]) @ R).round(1).tolist()
        out.append((worst, blk, at))
    return out


def overlap(A, B):
    """solid intersection of two manifolds: list of (volume, mean thickness)"""
    I = A ^ B
    if I.is_empty(): return []
    return [(c.volume(), 2 * c.volume() / max(c.surface_area(), 1e-9)) for c in I.decompose() if c.volume() > 0.3]


_RND = np.random.default_rng(7).random((400, 3))


def _skin(me, corners=250, inside=350):
    """points all over the skin of a common solid. Its corners alone are not enough: a block pushed squarely into a wall has every corner of the common solid on
    both skins, so it measured 0 deep however far it stood in the wall (2026-12-30)"""
    V = np.asarray(me.vert_properties)[:, :3].astype(float); T = np.asarray(me.tri_verts).astype(np.int64); A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    s = np.cumsum(np.linalg.norm(np.cross(B - A, C - A), axis=1)); k = np.minimum(np.searchsorted(s, (np.arange(inside) + _RND[:inside, 2]) / inside * s[-1]), len(T) - 1); r = _RND[:inside, :2].copy(); f = r.sum(1) > 1; r[f] = 1 - r[f]
    if len(V) > corners: V = V[np.linspace(0, len(V) - 1, corners).astype(int)]
    big = np.argsort(np.diff(s, prepend=0))[-40:]                    # the middles of the largest faces: where the deepest place mostly is
    return np.vstack([V, A[k] + (B[k] - A[k]) * r[:, :1] + (C[k] - A[k]) * r[:, 1:], (A[big] + B[big] + C[big]) / 3])


def depth(I, near_a, near_b):
    """how deep two solids stand in each other: the smaller of (a's skin inside b, b's skin inside a), per separate place"""
    best = 0.0
    for c in I.decompose():
        if c.volume() < 0.3: continue
        P = _skin(c.to_mesh())
        da, db = near_a(P), near_b(P); on_a, on_b = da < 0.12, db < 0.12        # a corner of the common solid lies on one skin or on both
        best = max(best, min(db[on_a].max() if on_a.any() else 0.0, da[on_b].max() if on_b.any() else 0.0) if on_a.any() and on_b.any() else max(da.max(), db.max()))
    return best


class Mover:
    def __init__(self, bodies, statics, tol):
        self.b = bodies; self.s = statics; self.tol = tol; self.lo = np.min([b.lo for b in bodies], 0); self.hi = np.max([b.hi for b in bodies], 0)
        self.c = (self.lo + self.hi) / 2; self.base = {}; self.calls = 0; self.slo = np.array([s.lo for s in statics]) + 0.02; self.shi = np.array([s.hi for s in statics]) - 0.02; self.last = None
        for a in bodies:
            for s in statics:
                if np.all(a.lo < s.hi) and np.all(s.lo < a.hi):
                    I = a.manifold ^ s.manifold
                    if not I.is_empty(): self.base[a.id, s.id] = depth(I, lambda P: a.dist(P, 120), lambda P: s.dist(P, 120))

    def hit(self, t, R=None):
        """first static body the group runs into at this pose (thicker than its fit at rest), or None"""
        self.calls += 1; near = []
        for a in self.b:
            if R is None: M = a.manifold.translate(tuple(map(float, t))); lo, hi = a.lo + t, a.hi + t
            else:
                A = np.zeros((3, 4)); A[:, :3] = R; A[:, 3] = self.c - R @ self.c + t; M = a.manifold.transform(A); bb = M.bounding_box(); lo, hi = np.array(bb[:3]), np.array(bb[3:])
            near += [(a, M, self.s[k]) for k in np.flatnonzero((lo < self.shi).all(1) & (self.slo < hi).all(1))]
        if self.last: near.sort(key=lambda n: (n[0].id, n[2].id) != self.last)        # what was in the way a moment ago is asked first
        for a, M, s in near:
            I = M ^ s.manifold
            if I.is_empty() or I.volume() < 0.3: continue
            lim = max(self.tol[a.id] if isinstance(self.tol, dict) else self.tol, self.base.get((a.id, s.id), 0) + 0.15); home = (lambda P: P - t) if R is None else (lambda P: (P - self.c - t) @ R + self.c)
            d = depth(I, lambda P: a.dist(home(P)), s.dist)
            if lim < d < lim + 0.5: d = depth(I, lambda P: a.dist(home(P), 120), lambda P: s.dist(P, 120))      # a close call: exactly
            if d > lim: self.last = (a.id, s.id); return s.id
        return None


def find_way(movers, statics, dirs, tol, budget=900, reach=80.0, rng=0):
    """how the group leaves: dict(ok, path [[x, y, z, rx, ry, rz deg]...], blocked = best straight try) - straight first, then moves with turns"""
    if not statics: return dict(ok=True, path=[], how='free')
    dirs = [unit(d) for d in dirs]; res = ways_out(movers, statics, dirs, tol); fits = tol; tol = 1.0 if isinstance(tol, dict) else tol     # own fits: the answers come as shares of them
    best = min(range(len(dirs)), key=lambda k: (res[k][0] > tol, 0 if res[k][0] <= tol else res[k][0], k))
    if res[best][0] <= tol: return dict(ok=True, path=[dirs[best].tolist()], how='straight', dir=dirs[best].tolist())
    blocked = dict(dir=dirs[best].tolist(), by=res[best][1], thick=round(res[best][0], 2), at=res[best][2])
    if not budget: return dict(ok=False, how='none', blocked=blocked)
    hint = []; M = Mover(movers, statics, fits); seen = {}; q = [(np.zeros(3), np.eye(3), [])]; key = lambda t, R: tuple(np.round(np.r_[t / 2.0, R.reshape(-1) * 12]).astype(int))
    seen[key(*q[0][:2])] = 1
    near = [np.array(v, float) for v in np.ndindex(3, 3, 3)]; near = [unit(v - 1) for v in near if np.any(v - 1)]; axes = [d for d in dirs] + near
    uniq = []
    for a in axes:
        if not any(a @ b > 0.999 for b in uniq): uniq.append(a)
    r = np.random.default_rng(rng); turns = [(a, s) for a in AX[::2] for s in (6, -6)]
    # breadth first over free slides (stop at 2, 5, 10, 20, 40, reach), a straight exit tried from every stop; then random moves with small tilts
    n = 0
    while q and M.calls < budget:
        t, R, path = q.pop(0)
        for d in uniq:
            last, step = 0.0, 1.0
            for stop in (1.5, 4, 8, 14, 22, 34, 50, reach):
                free = True
                while last + step <= stop + 1e-9:
                    if M.hit(t + d * (last + step), None if np.allclose(R, np.eye(3)) else R): free = False; break
                    last += step
                    if last >= 12: step = 2.0
                if not free: break
                p = t + d * last; k = key(p, R)
                if k in seen: continue
                seen[k] = 1; q.append((p, R, path + [p.tolist()])); n += 1
                M.calls += len(dirs); mv = movers if np.allclose(R, np.eye(3)) else [_turned(b, R, M.c) for b in movers]        # a look out in every direction costs about as much as that many pose tests
                for e, (w, _, _) in zip(dirs, ways_out(mv, statics, dirs, fits, shift=p, px=0.3, first=hint)):
                    if w <= tol: return dict(ok=True, path=path + [p.tolist(), e.tolist()], how='turn', dir=e.tolist(), stops=len(path) + 1, blocked=blocked)
            if M.calls >= budget: break
        q.sort(key=lambda x: len(x[2]))
    # tilts: rapidly-exploring moves from rest
    nodes = [(np.zeros(3), np.eye(3), [])]; tries = 0
    while M.calls < 2 * budget and tries < budget:
        tries += 1
        t0, R0, path = nodes[r.integers(len(nodes)) if r.random() < .5 else -1]
        a, s = turns[r.integers(len(turns))]; R = rot(a, s) @ R0 if r.random() < .5 else R0; t = t0 + unit(r.normal(size=3)) * r.choice([0.5, 1.5, 3.0, 6.0])
        turn = Rotation.from_matrix(R @ R0.T).as_rotvec(); n = max(1, int(np.ceil(max(np.linalg.norm(t - t0) / 0.8, np.degrees(np.linalg.norm(turn)) / 2.0))))
        if any(M.hit(t0 + (t - t0) * k / n, Rotation.from_rotvec(turn * k / n).as_matrix() @ R0) for k in range(n, 0, -1)): continue      # the way there, not only the stop
        nodes.append((t, R, path + [np.r_[t, R.reshape(-1)].tolist()]))
        if len(nodes) % 4 == 0:
            M.calls += len(dirs); mv = [_turned(b, R, M.c) for b in movers]
            for e, (w, _, _) in zip(dirs, ways_out(mv, statics, dirs, fits, shift=t, px=0.35, first=hint)):
                if w <= tol: return dict(ok=True, path=path + [e.tolist()], how='tilt', c=M.c.round(2).tolist(), dir=e.tolist(), stops=len(path) + 1, blocked=blocked)
    return dict(ok=False, how='none', blocked=blocked)


def _turned(b, R, c):
    n = object.__new__(Body); n.__dict__.update(b.__dict__); n.V = (b.V - c) @ R.T + c; return n


# ---------- tools ----------
class Scene:
    """what stands around: distance from any point to every built body"""
    def __init__(self, bodies): self.b = bodies

    def cylinders(self, p, segs, skip=()):
        """bodies inside any of the cylinders [(dir, from, to, r)] standing on p: {id: how deep}"""
        out = {}
        for b in self.b:
            if b.id in skip: continue
            t = max(_cyl(b, p, *s) for s in segs)
            if t > 0.05: out[b.id] = t
        return out

    def blockers(self, P, r, skip=()):
        """bodies whose surface is nearer than r (per point) to the points P: {id: how deep}"""
        P = np.atleast_2d(P); r = np.broadcast_to(np.asarray(r, float), (len(P),)); R = r.max(); lo, hi = P.min(0) - R, P.max(0) + R; out = {}
        for b in self.b:
            if b.id in skip or np.any(b.hi < lo) or np.any(b.lo > hi): continue
            d, _ = b.tree.query(P, distance_upper_bound=R + 0.01); deep = np.max(r - d)
            if deep > 0: out[b.id] = float(deep)
        return out


def _cyl(b, p, d, a, e, r):
    """how deep the surface of a body reaches into the cylinder p + d*[a, e], radius r (0 = not)"""
    m = p + d * (a + e) / 2; R = math.hypot((e - a) / 2, r)
    if np.any(b.hi < m - R) or np.any(b.lo > m + R): return 0.0
    Q = b.points() if R > 40 else b.tree.data[b.tree.query_ball_point(m, R)]
    if not len(Q): return 0.0
    q = Q - p; z = q @ d; k = (z > a) & (z < e)
    if not k.any(): return 0.0
    q = q[k]; z = z[k]; return max(0.0, r - math.sqrt(max(0.0, np.min((q * q).sum(1) - z * z))))


def line(p, d, a, b, step=0.6):
    n = max(2, int((b - a) / step) + 1); return p + np.outer(np.linspace(a, b, n), d)


def try_tool(tool, seat, out, scene, skip, top):
    """can this tool stand on the head and turn? (ok, blockers, note). seat = head seat point, out = away from the hole, top = head height"""
    z = unit(out); X, Y = frame(z)[:2]; p = seat + z * top; best = None
    if tool['form'] == 'straight':
        for tilt in ([0] if not tool.get('tilt') else [0] + list(range(5, int(tool['tilt']) + 1, 5))):
            for az in ([0] if tilt == 0 else range(0, 360, 20)):
                a = math.radians(az); d = unit(z * math.cos(math.radians(tilt)) + (X * math.cos(a) + Y * math.sin(a)) * math.sin(math.radians(tilt)))
                segs, at = [], 0.4 if tilt == 0 else 1.0
                for seg_r, seg_len in tool['segments']: segs.append((d, at, at + seg_len, seg_r)); at += seg_len
                b = scene.cylinders(p, segs, skip)
                if not b: return True, {}, dict(tilt=tilt, dir=d.round(4).tolist())
                if best is None or sum(b.values()) < sum(best.values()): best = b
        return False, best, None
    # L key: one arm in the socket, the other swings; it needs `swing` degrees free in one piece
    up, arm, r, fr = tool['up'], tool['arm'], tool['r'], tool.get('finger_r', 0)
    stem = scene.blockers(line(p, z, 0.6, up), r, skip)
    if stem: return False, stem, None
    free, hits = [], {}
    for az in range(0, 360, 10):
        a = math.radians(az); d = X * math.cos(a) + Y * math.sin(a); P = []; rr = []
        for lift in (0.0, tool.get('socket', 1.5)):
            L = line(p + z * (up + lift - r), d, 0, arm); P.append(L); rr.append(np.where(np.linspace(0, arm, len(L)) > arm * 0.55, max(r, fr), r))
        b = scene.blockers(np.vstack(P), np.concatenate(rr), skip); free.append(not b)
        for k, v in b.items(): hits[k] = hits.get(k, 0) + 1
    run = m = 0
    for f in free * 2:
        run = run + 1 if f else 0; m = max(m, run)
    m = min(m, 36); have = 360 if m == 36 else max(0, (m - 1) * 10)
    return (True, {}, dict(swing=have, dir=z.round(4).tolist())) if have >= tool['swing'] else (False, hits, dict(swing=have))
