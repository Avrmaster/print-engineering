"""Runs a plan through asm_core: who is in place at every step, what moves, what is screwed. See asm_gate.py for the plan format."""
import collections, fnmatch, hashlib, json, multiprocessing as mp, os, re, time
import numpy as np
import asm_core as c

G = {}


def match(name, pats): return any(fnmatch.fnmatchcase(name, p) or p == name for p in pats)


HEAD_H = [(r'ISO 7380', 0.55), (r'DIN 912|ISO 4762', 1.0), (r'ISO 10642|DIN 7991|DIN 91[346]', 0.0)]      # head height over the thread size


def wrong_length(b, tol=0.4):
    """The name says M3x25, the body is another length: every room, thread and clash is then judged on a screw that does not exist.
    Over all = the length in the name + the head (a countersunk head and a set screw are inside the length). None when it fits or the head is not known."""
    m = re.search(r'\bM(\d+(?:\.\d)?)x(\d+(?:\.\d)?)', b.name); h = next((k for p, k in HEAD_H if re.search(p, b.name)), None)
    if not m or h is None or b.rec.get('axis') is None: return None
    z = b.V @ np.array(b.rec['axis'], float); got = float(z.max() - z.min()); want = float(m.group(2)) + h * float(m.group(1))
    return None if abs(got - want) <= tol else 'drawn %.2f long over all, a real one is %.2f' % (got, want)


class Sim:
    def __init__(self, plan, V, I, rules):
        self.p = plan; self.r = rules; self.B = {}; self.near = {}
        for b in plan['bodies']:
            self.B[b['id']] = c.Body(b, V[b['v0']:b['v0'] + b['vn']], np.asarray(I[b['i0']:b['i0'] + b['in']]).reshape(-1, 3))
        self.fits = plan.get('fits', [])
        self.up = {b: b for b in self.B}; self.members = {b: {b} for b in self.B}
        for b in self.B.values():                                   # an insert goes into its part before anything else
            if b.kind == 'insert':
                h = b.rec.get('host') or (b.rec.get('touch') or [None])[0]
                if h in self.B: self.join([h, b.id])

        for u in plan.get('units', []): self.join([x for x in u if x in self.B])

    def root(self, x):
        while self.up[x] != x: x = self.up[x]
        return x

    def join(self, xs):
        xs = [self.root(x) for x in xs]; a = xs[0]
        for b in xs[1:]:
            b = self.root(b); a = self.root(a)
            if a != b:
                if len(self.members[a]) < len(self.members[b]): a, b = b, a
                self.up[b] = a; self.members[a] |= self.members.pop(b)

    def touch(self, a, b, gap=0.6):
        """do two bodies stand on each other (nearer than gap)?"""
        A, B = self.B[a], self.B[b]
        if np.any(A.lo > B.hi + gap) or np.any(B.lo > A.hi + gap): return False
        k = (min(a, b), max(a, b))
        if k not in self.near:
            if len(A.points()) > len(B.points()): A, B = B, A
            P = A.points(); P = P[np.all((P > B.lo - gap) & (P < B.hi + gap), axis=1)]
            self.near[k] = bool(len(P)) and bool(np.isfinite(B.tree.query(P, distance_upper_bound=gap)[0]).any())
        return self.near[k]

    def holds(self, h):
        """the bodies a screw runs through, from under its head to its tip"""
        if h not in self.near:
            b = self.B[h]; k = float(str(b.rec.get('size') or 'M3')[1:]) if str(b.rec.get('size') or '').startswith('M') else 4.0
            p = np.asarray(b.rec['pos'], float); d = c.unit(b.rec['axis']); L = float(b.rec.get('len') or 8)
            self.near[h] = {x.id for x in self.B.values() if x.id != h and c._cyl(x, p, d, 0.3, L, k / 2 + 0.7) > 0}
        return self.near[h]

    def join_touching(self, xs):
        """after a step: what stands on each other is one unit; two sliders built side by side on the bench stay two"""
        pcs = sorted({m for x in xs for m in self.members[self.root(x)]}); lo = np.array([self.B[p].lo for p in pcs]); hi = np.array([self.B[p].hi for p in pcs])
        for i, a in enumerate(pcs):
            for j in np.nonzero(np.all((lo <= hi[i] + .6) & (hi >= lo[i] - .6), axis=1))[0]:
                b = pcs[j]
                if j > i and self.root(a) != self.root(b) and self.touch(a, b): self.join([a, b])

    def snapshots(self):
        """who stands and who moves in every step; and the bookkeeping findings (missing, twice, too early)"""
        jobs, finds, seen, placed = [], [], {}, {}
        for n, s in enumerate(self.p['steps']):
            ins = [i for i in self.B if self.B[i].kind == 'insert' and (i in s['hw'] or (self.B[i].rec.get('host') in s['new'] and self.B[i].rec['host'] not in placed))]    # melted in before their part goes anywhere
            if s.get('aside'):                                       # an option shown on a machine that stands otherwise: judged, not counted as built
                own = lambda x: {x} | {i for i in self.B if self.B[i].kind == 'insert' and self.B[i].rec.get('host') == x}
                jobs.append(dict(step=n, static=sorted(set().union(*map(own, s['old']))), groups=[sorted(own(x)) for x in s['new']] if s['old'] else [], first=[h for h in s['hw'] if self.B[h].kind != 'insert'], again=[], inserts=ins)); continue
            old, new, hw = s['old'], s['new'], [h for h in s['hw'] if self.B[h].kind != 'insert']
            sroots = {self.root(x) for x in old}; static = set().union(*[self.members[r] for r in sroots]) if sroots else set()
            if len(sroots) > 1:
                big = max(sroots, key=lambda r: len(self.members[r]))
                for r in sroots - {big}:
                    x = next(x for x in old if self.root(x) == r); finds.append(dict(step=s['name'], code='not_joined_yet', part=x, what='counted as built here, but no step before joins it to ' + self.B[next(x for x in old if self.root(x) == big)].name))
            groups = []
            for x in new:
                r = self.root(x)
                if r in sroots or any(x in g for g in groups): continue
                groups.append(set(self.members[r]))
            if not static and not groups and hw: finds.append(dict(step=s['name'], code='floating_screws', part=None, what='screws without any part'))
            here = static.union(*groups) if groups else set(static)
            again = [h for h in hw if h in seen]; first = [h for h in hw if h not in seen]
            for h in first:
                if self.B[h].kind != 'screw' or self.B[h].rec.get('wood'): continue
                miss = [i for i in self.threads(h) if i not in here and i not in hw]
                if miss: finds.append(dict(step=s['name'], code='screw_early', part=h, what='its thread is not there yet: ' + ', '.join(self.B[(self.B[i].rec.get('host') or i)].name for i in miss)))
            for h in hw: seen.setdefault(h, s['name'])
            for x in old + new: placed.setdefault(x, s['name'])
            jobs.append(dict(step=n, static=sorted(static - set(again)), groups=[sorted(g) for g in groups], first=first, again=again, inserts=ins))
            if old or new or hw: self.join_touching(list(old) + list(new) + hw)
        for b in self.B.values():
            if b.kind in ('part', 'belt') and b.id not in placed and not match(b.name, self.p.get('ignore', [])): finds.append(dict(step=None, code='part_in_no_step', part=b.id, what='in the model, in no step'))
            short = wrong_length(b) if b.kind == 'screw' else None
            if short: finds.append(dict(step=None, code='screw_length', part=b.id, what=short))
            if b.kind in ('screw', 'nut', 'washer', 'dowel') and b.id not in seen: finds.append(dict(step=None, code='hardware_in_no_step', part=b.id, what='in the model, in no step'))
        last = collections.Counter(self.root(x) for x in placed)
        if len(last) > 1:
            big = last.most_common(1)[0][0]
            for r in last:
                if r != big: finds.append(dict(step=None, code='left_on_bench', part=sorted(m for m in self.members[r] if m in placed)[0], what='a unit that no step joins to the rest: ' + ', '.join(sorted(self.B[m].name for m in self.members[r] if m in placed))[:300]))
        return jobs, finds

    def threads(self, h):
        """the inserts / nuts a screw runs into: on its axis, along its shank"""
        b = self.B[h]; p = np.asarray(b.rec['pos'], float); d = c.unit(b.rec['axis']); out = []
        for i in self.B.values():
            if i.kind in ('insert', 'nut'):
                q = (i.lo + i.hi) / 2 - p; z = q @ d
                if 0 < z < float(b.rec.get('len') or 8) + 1 and np.linalg.norm(q - z * d) < 0.6: out.append(i.id)
        return out

    # ---- geometry of one step ----
    def tol(self, ids):
        t = self.r['limits']['part']; why = None
        for i in ids:
            for f in self.fits:
                if match(self.B[i].name, f['parts']) and f['tol'] > t: t, why = f['tol'], f['why']
        return t, why

    def tools(self, b):
        T = self.r['tools']; rec = b.rec; head = rec.get('head'); key = T['drive'].get('%s %s' % (head, rec.get('size')))
        out = []
        body, hh = T['power_body'], T['hand_handle']
        wood = b.rec.get('wood'); r = (float(key) / 2 * 1.155 if key else 1.6)
        if wood: r = 2.6
        for n in T['order']:
            if n in ('power', 'power_long'):
                L = 50.0 if n == 'power' else 100.0; tip = T['bit']['tip_len']
                out.append((n, dict(form='straight', segments=[[r, tip], [T['bit']['r_shank'], L - tip], [body['r'], body['len']]])))
            elif n in ('hand', 'hand_ball'):
                out.append((n, dict(form='straight', tilt=T['ball_tilt'] if n == 'hand_ball' else 0, segments=[[r, T['hand_blade_len']], [hh['r'], hh['len']]])))
            elif key and not wood:
                lo, sh = T['keys']['%g' % key]
                out.append((n, dict(form='L', up=lo if n == 'l_long' else sh, arm=sh if n == 'l_long' else lo, r=r, swing=T['key_swing'], finger_r=T['finger_r'] if n == 'l_short' else r)))
        return out

    def seat(self, b):
        rec = b.rec; k = float(str(rec.get('size') or 'M3')[1:] or 3) / 3 if str(rec.get('size') or '').startswith('M') else 1.0
        hr, hh = self.r['heads'].get(rec.get('head') or 'socket', [2.75, 3.0])
        out = -c.unit(rec['axis']); top = float(np.max((b.V - np.asarray(rec['pos'])) @ out))        # the drawn head decides its height
        q = b.V - np.asarray(rec['pos']); drawn = float(np.sqrt(np.max((q * q).sum(1) - (q @ out) ** 2)))
        return np.asarray(rec['pos'], float), out, min(hr * k, drawn), top

    def screw(self, h, around, tool_only=False):
        """(way ok, tool name or None, note, blockers)"""
        b = self.B[h]; p, out, hr, top = self.seat(b); sc = c.Scene([self.B[x] for x in around if x != h and self.B[x].kind not in ('soft',)])
        slack = self.r['tools']['slack']; skip = {h}
        L = float(b.rec.get('len') or 8) + 2
        way = {} if tool_only else {k: v for k, v in sc.cylinders(p, [(out, top + 0.1, top + L, hr - slack)], skip).items()}
        at = dict(at=(p + out * top).round(2).tolist(), seat=p.round(2).tolist()); res = []; first = None
        for n, t in self.tools(b):
            ok, blk, note = c.try_tool(self.slim(t, slack), p, out, sc, skip, top)
            if first is None: first = blk
            if ok: return dict(at, way=way, tool=n, note=note, blockers=first or {})
            for j in self.p.get('joints', []):                       # a joint may be turned by hand to clear the head
                mv = set(j['moves']); mine = h in mv
                if not any((x in mv) != mine for x in blk): continue
                near = [x for x in sc.b if x.id in blk]; stay = [x for x in near if (x.id in mv) == mine]
                if t['form'] == 'straight' and not t.get('tilt') and stay: continue       # what does not turn away blocks it at every angle
                for a in j['angles']:
                    s = a if not mine else -a
                    if not c.try_tool(self.slim(t, slack), p, out, Turned(near, mv, j, s, mine), skip, top)[0]: continue
                    ok, _, note = c.try_tool(self.slim(t, slack), p, out, Turned(sc.b, mv, j, s, mine), skip, top)
                    if ok and self.turns(j, mv, a, [x.id for x in sc.b]): return dict(at, way=way, tool=n, note=dict(note or {}, turn=[j['name'], a]), blockers=first or {})
            res.append(blk)
        return dict(at, way=way, tool=None, note=None, blockers=res[-1] if res else {}, first=first or {})

    def turns(self, j, mv, a, here):
        """can the joint stand at this angle with what is built now? (its parts must not run into the still ones)"""
        k = (j['name'], a, frozenset(here))
        if k not in self.near:
            soft = ('belt', 'soft', 'insert', 'screw', 'washer', 'nut', 'dowel'); on = [self.B[x] for x in here if x in mv and self.B[x].kind not in soft]; off = [self.B[x] for x in here if x not in mv and self.B[x].kind not in soft]
            R = c.rot(j['axis'], a); o = np.asarray(j['at'], float); A = np.zeros((3, 4)); A[:, :3] = R; A[:, 3] = o - R @ o; ok = bool(on and off)
            for b in on:
                if not ok: break
                M = b.manifold.transform(A); bb = M.bounding_box(); lo, hi = np.array(bb[:3]), np.array(bb[3:])
                for s in off:
                    if np.all(lo < s.hi) and np.all(s.lo < hi):
                        th = max([t for _, t in c.overlap(M, s.manifold)] or [0])
                        if th > 0.4 and th > max([t for _, t in c.overlap(b.manifold, s.manifold)] or [0]) + 0.2: ok = False; break
            self.near[k] = ok
        return self.near[k]

    @staticmethod
    def slim(t, s):
        t = dict(t)
        if t['form'] == 'straight': t['segments'] = [[max(r - s, .5), L] for r, L in t['segments']]
        else: t['r'] = max(t['r'] - s, .5)
        return t

    def step(self, job):
        s = self.p['steps'][job['step']]; B = self.B; st = set(job['static']); groups = {('g', i): set(g) for i, g in enumerate(job['groups'])}
        fast = [h for h in job['first'] if B[h].kind == 'screw']; small = [h for h in job['first'] if B[h].kind in ('washer', 'nut', 'dowel', 'bearing')]
        rec = dict(step=s['name'], parts=[], screws=[], finds=[], seq=[]); add = lambda **k: rec['finds'].append(dict(step=s['name'], **k))
        nm = lambda ids: {B[i].name: round(v, 2) for i, v in sorted(ids.items(), key=lambda kv: -kv[1])[:5]}
        everything = lambda: st.union(*groups.values(), fast, small) if groups or fast or small else set(st)
        for h in job['again']:
            r = self.screw(h, everything() | set(job['again']), tool_only=True); rec['screws'].append(dict(id=h, at=r['at'], seat=r['seat'], again=True, tool=r['tool'], note=r['note'], blockers=nm(r['blockers'])))
            if r['tool'] is None: add(code='tool_none', part=h, blockers=nm(r['blockers']), what='no tool reaches it when it has to be tightened here')
        st |= set(job['again'])
        dirs = [-c.unit(s['into'])] if s.get('into') else []
        dirs += c.AX + [d for h in job['first'] for d in (-c.unit(B[h].rec['axis']), c.unit(B[h].rec['axis']))]
        ud = []
        for d in dirs:
            if not any(d @ e > 0.9998 for e in ud): ud.append(np.asarray(d))
        self.memo = {}; order = []; removed = []; good = set(self.r['tools']['good']); low = False
        while True:                                                  # taken apart: the well-reached screws, then parts; a poor tool only when nothing else moves
            moved = False
            for h in list(fast):
                r = self.screw(h, everything())
                if r['tool'] and not r['way'] and (low or r['tool'] in good):
                    fast.remove(h); order.append(h); rec['seq'].append(('s', h)); moved = True
                    rec['screws'].append(dict(id=h, at=r['at'], seat=r['seat'], tool=r['tool'], note=r['note'], blockers=nm(r['blockers']), before=sorted(removed)))
            for h in list(small):                                    # washers, nuts, dowels: along their own axis, once their screw is out
                ax = c.unit(B[h].rec['axis']); near = [x for x in everything() if x != h and B[x].kind not in ('belt', 'soft')]
                if any(B[x].kind == 'screw' and np.linalg.norm(np.cross(B[x].V.mean(0) - B[h].V.mean(0), ax)) < 1.0 and abs((B[x].V.mean(0) - B[h].V.mean(0)) @ ax) < 40 for x in fast): continue
                w = c.find_way([B[h]], [B[x] for x in near], [-ax, ax] + ud, self.r['limits']['part'], budget=250)
                if w['ok']: small.remove(h); order.append(h); rec['seq'].append(('h', h)); moved = True
            if len(groups) + (1 if st else 0) > 1:
                def off(gs, r):
                    ids = set().union(*[groups[g] for g in gs]); rec['parts'].append(dict(ids=sorted(ids), name=self.label(ids), **{k: v for k, v in r.items() if k != 'blocked'}, blocked=self.named(r.get('blocked')))); rec['seq'].append(('p', len(rec['parts']) - 1))
                    order.extend(sorted(groups[g])[0] for g in gs); removed.extend(self.label(groups[g]) for g in gs)
                bysize = sorted(groups, key=lambda k: sum(np.prod(B[x].hi - B[x].lo) for x in groups[k])); one = None
                if st and len(groups) > 1:                           # everything the step brings as one unit, built beforehand on the bench
                    ids = set().union(*groups.values()); r = dict(ok=False) if any((k := self.holds(h)) & ids and k & st for h in fast) else self.part(ids, everything() - ids, ud, budget=0)
                    if r['ok']: off(list(groups), r); st = set(); one = True
                held = lambda ids: any((k := self.holds(h)) & ids and k & (everything() - ids) for h in fast)
                for bud in (() if one else (0, 900)):                # straight ways first, a way with turns only when nothing else moves
                    for g in bysize:
                        if not st and len(groups) == 1: break
                        if held(groups[g]): continue                 # a screw still holds it to something else
                        r = self.part(groups[g], everything() - groups[g], ud, budget=bud)
                        if r['ok']: off([g], r); del groups[g]; one = True; break
                    if one: break
                moved = moved or bool(one)
            if moved: low = False
            elif not low and fast: low = True
            else: break
        for h in fast:
            r = self.screw(h, everything())
            rec['screws'].append(dict(id=h, at=r['at'], seat=r['seat'], tool=r['tool'], way=nm(r['way']), blockers=nm(r['blockers'])))
            if r['way']: add(code='screw_blocked', part=h, blockers=nm(r['way']), what='the screw cannot come into its hole along its axis')
            if r['tool'] is None: add(code='tool_none', part=h, blockers=nm(r['blockers']), first=nm(r.get('first') or {}), what='no tool of the list reaches the head')
        for h in small: add(code='hardware_blocked', part=h, what='it cannot come into its place')
        if len(groups) + (1 if st else 0) > 1:
            for g, ids in groups.items():
                if not st and ids is max(groups.values(), key=len): continue
                r = self.part(ids, everything() - ids - set(fast), ud, budget=900)
                rec['parts'].append(dict(ids=sorted(ids), name=self.label(ids), **{k: v for k, v in r.items() if k != 'blocked'}, blocked=self.named(r.get('blocked'))))
                if not r['ok']: add(code='belt_blocked' if r.get('belt') else 'part_blocked', part=sorted(ids)[0], blockers=(self.named(r['blocked']) or {}).get('by'), at=(r['blocked'] or {}).get('at'), what='%s cannot get into its place' % self.label(ids))
        rec['order'] = order[::-1]
        for h in small + fast: rec['seq'].append(('s' if h in fast else 'h', h))                     # a finding already; drawn in its place all the same
        import asm_play
        rec['play'], bad = asm_play.make(self, job, rec, s.get('into')); del rec['seq']
        for n, a, b, d in bad: add(code='play_overlap', part=None if a == 'tool' else a, blockers={B[b].name: d}, what='in the picture %s goes through %s' % ('the tool' if a == 'tool' else B[a].name, B[b].name))
        return rec

    def named(self, b): return b and dict(b, by={self.B[k].name: v for k, v in sorted(b['by'].items(), key=lambda kv: -kv[1])[:5]})

    def label(self, ids):
        ps = [self.B[i] for i in ids if self.B[i].kind in ('part', 'belt', 'soft')] or [self.B[i] for i in ids]
        ps.sort(key=lambda b: (-round(float(np.prod(b.hi - b.lo)), 1), b.id)); return ps[0].name + (' + %d' % (len(ps) - 1) if len(ps) > 1 else '')

    def part(self, ids, rest, dirs, budget=900):
        B = self.B; mv = [B[i] for i in ids if B[i].kind not in ('belt', 'soft')]; tol, why = self.tol(ids); belt = False
        if not mv:                                                   # a belt alone: off its pulleys along their axis
            mv = [B[i] for i in ids if B[i].kind == 'belt']; belt = True; tol = self.r['limits']['belt']
            if not mv: return dict(ok=True, how='soft')
        sb = [B[i] for i in rest if B[i].kind not in ('belt', 'soft')]; fits = tol if belt or not why else {b.id: self.tol([b.id])[0] for b in mv}
        k = (frozenset(ids), frozenset(b.id for b in sb), bool(budget)); memo = getattr(self, 'memo', {}); w = memo.get(k)
        if w is None: w = memo[k] = c.find_way(mv, sb, dirs, fits, budget=0 if belt else budget)
        if belt: w['belt'] = True
        if why: w['fit'] = why
        w['tol'] = tol; return w

    def irons(self, part=0, of=1):
        """every insert against its bare part"""
        out = []
        seg = [[r, L] for r, L in self.r['iron']['segments']]
        for b in [b for b in self.B.values() if b.kind == 'insert'][part::of]:
            h = b.rec.get('host') or (b.rec.get('touch') or [None])[0]
            if h not in self.B or not self.B[h].rec.get('printed', True): continue
            mid = (b.lo + b.hi) / 2; best = None                    # from either end: a drawn insert does not say which end went in last
            for o in (-c.unit(b.rec['axis']), c.unit(b.rec['axis'])):
                top = float(np.max((b.V - mid) @ o)); ok, blk, _ = c.try_tool(dict(form='straight', segments=[[max(r - self.r['iron']['slack'], .5), L] for r, L in seg]), mid, o, c.Scene([self.B[h]]), {b.id}, top)
                if ok: break
                if best is None or sum(blk.values()) < sum(best.values()): best = blk
            if not ok: out.append(dict(step=None, code='iron_blocked', part=b.id, blockers={self.B[k].name: round(v, 2) for k, v in best.items()}, what='the soldering iron does not reach it straight, in ' + self.B[h].name))
        return out


class Turned(c.Scene):
    """the scene with one joint turned: the bodies on the other side of the joint than the screw stand elsewhere"""
    def __init__(self, bodies, moved, j, angle, mine):
        super().__init__(bodies); self.mv = moved; self.R = c.rot(j['axis'], -angle); self.o = np.asarray(j['at'], float); self.mine = mine

    def blockers(self, P, r, skip=()):
        P = np.atleast_2d(P); Q = (P - self.o) @ self.R.T + self.o
        a = c.Scene([b for b in self.b if (b.id in self.mv) == self.mine]).blockers(P, r, skip)
        a.update(c.Scene([b for b in self.b if (b.id in self.mv) != self.mine]).blockers(Q, r, skip)); return a

    def cylinders(self, p, segs, skip=()):
        a = c.Scene([b for b in self.b if (b.id in self.mv) == self.mine]).cylinders(p, segs, skip); q = (p - self.o) @ self.R.T + self.o
        a.update(c.Scene([b for b in self.b if (b.id in self.mv) != self.mine]).cylinders(q, [(self.R @ d, a0, a1, r) for d, a0, a1, r in segs], skip)); return a


def _go(i):
    s, jobs = G['s'], G['jobs']
    t0 = time.time(); r = _one(s, jobs, i); r['secs'] = round(time.time() - t0, 1); return r


def _one(s, jobs, i):
    return s.step(jobs[i]) if i >= 0 else dict(step=None, finds=s.irons(-i - 1, 8), parts=[], screws=[])


def run(plan, V, I, rules, only=None, say=None, cache=None, code='', pool=True):
    """(sim, steps, bookkeeping findings, how many steps were judged now); a step whose bodies, rules and code are the same comes from cache"""
    s = Sim(plan, V, I, rules); jobs, finds = s.snapshots(); G.update(s=s, jobs=jobs); dig = {}
    for b in s.B.values(): dig[b.id] = hashlib.sha256(np.round(b.V, 3).tobytes() + b.T.tobytes() + json.dumps({k: v for k, v in b.rec.items() if k not in ('v0', 'i0', 'color')}, sort_keys=True).encode()).hexdigest()
    base = hashlib.sha256((code + json.dumps([plan.get('fits'), plan.get('joints')], sort_keys=True)).encode()).hexdigest()
    def key(i):
        j = jobs[i] if i >= 0 else {'irons': i, 'static': [b for b in s.B if s.B[b].kind == 'insert' or s.B[b].rec.get('printed', True)], 'groups': [], 'first': [], 'again': []}
        ids = j['static'] + [x for g in j['groups'] for x in g] + j['first'] + j['again'] + j.get('inserts', [])
        st = plan['steps'][i] if i >= 0 else {}
        return hashlib.sha256(json.dumps([base, i if i < 0 else st['name'], st.get('into'), j['static'], j['groups'], j['first'], j['again'], j.get('inserts'), [dig[x] for x in ids]]).encode()).hexdigest()[:24]
    allk = {i: key(i) for i in list(range(len(jobs))) + list(range(-8, 0))}; s.keys = set(allk.values())
    todo = [i for i in range(len(jobs)) if not only or match(plan['steps'][i]['name'], only)]
    if not only: todo += range(-8, 0)
    out = {i: cache[allk[i]] for i in todo if cache and allk[i] in cache}; new = [i for i in todo if i not in out]
    if new:
        b0 = next(iter(s.B.values())); c.ways_out([b0], [b0], [c.AX[0]], 1.0)               # compile once, before the workers start
        big = sorted(new, key=lambda i: -len(jobs[i]['static']) if i >= 0 else 0)
        def take(rs):
            for i, r in zip(big, rs):
                out[i] = json.loads(json.dumps(dict(r, key=allk[i])))
                if say: say(r)
        if pool:                                                      # fork before anything here uses manifold3d: its threads do not survive a fork
            with mp.get_context('fork').Pool(max(1, min(len(new), (os.cpu_count() or 2) - 2))) as pl: take(pl.imap(_go, big, chunksize=1))
        else: take(map(_go, big))
    return s, [out[i] for i in sorted(out)], finds, len([i for i in new if i >= 0])
