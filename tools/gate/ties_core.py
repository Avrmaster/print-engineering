"""The judge of the tie-slot gate: pure Python, no Fusion. Geometry comes in as planar faces and as point tests, so the
same code runs inside Fusion (ties_fusion.py pastes it in front) and in the unit tests.

A slot is a passage closed on four sides whose section is in rules["slot"]. It is found from pairs of planar faces that
look at each other across the passage; a tunnel that turns gives one slot per straight run. Then:
  straight  a tie-sized bar on the slot's line, free.. mm past both mouths, must miss the part itself (else the passage
            turns or is blind) and everything else of the assembly (else the mouth is blocked);
  size      at least 3.0 x 5.0;  strap  plastic beside the thin direction;  ceiling  the flat that prints as a bridge."""
import math, re


def t_dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def t_cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def t_at(p, *ks): return [p[i] + sum(v[i] * k for v, k in ks) for i in range(3)]


def t_unit(a):
    n = math.sqrt(t_dot(a, a)); return [x / n for x in a]


def _rng(pts, d):
    v = [t_dot(p, d) for p in pts]; return min(v), max(v)


def _reach(inside, p, d, far, step=0.1):
    """How far from p along d the air goes, up to far (None: no plastic within far)."""
    x = 0.0
    while x <= far + 1e-9:
        if inside(t_at(p, (d, x))):
            return x
        x += step
    return None


def find_slots(faces, inside, rules):
    """faces: [{"n": outward normal, "pts": points of its outline, "dirs": directions of its straight edges}] of the
    planar faces of one body; inside(point) -> bool. Returns the slots: centre, axis, thin and wide directions, section,
    length of the closed run."""
    S = rules['slot']; (t0, t1), (w0, w1) = S['thin'], S['wide']; e = 0.02; found = []
    fs = [dict(f, d=t_dot(f['n'], f['pts'][0])) for f in faces if len(f.get('pts') or []) >= 2]
    for i, A in enumerate(fs):
        n = A['n']
        for B in fs[i + 1:]:
            if t_dot(n, B['n']) > -0.9999:
                continue
            g = t_dot(n, B['pts'][0]) - A['d']                    # > 0: air between them, A's normal looks at B
            if not (t0 - e <= g <= t1 + e or w0 - e <= g <= w1 + e):
                continue
            dirs = []
            for q in A['dirs'] + B['dirs']:
                if abs(t_dot(q, n)) < 1e-3 and not any(abs(t_dot(q, r)) > 0.9999 for r in dirs):
                    dirs.append(q)
            for a in dirs:
                c = t_unit(t_cross(n, a))
                a0, a1 = [f([_rng(A['pts'], a)[k], _rng(B['pts'], a)[k]]) for k, f in ((0, max), (1, min))]
                c0, c1 = [f([_rng(A['pts'], c)[k], _rng(B['pts'], c)[k]]) for k, f in ((0, max), (1, min))]
                h = c1 - c0
                if a1 - a0 < S['min_len'] or h <= 0:
                    continue
                if t0 - e <= g <= t1 + e and w0 - e <= h <= w1 + e:
                    thin, wide, t, w = n, c, g, h
                elif w0 - e <= g <= w1 + e and t0 - e <= h <= t1 + e:
                    thin, wide, t, w = c, n, h, g
                else:
                    continue
                org = t_at([0, 0, 0], (n, A['d'] + g / 2), (c, (c0 + c1) / 2))

                def closed(s):
                    p = t_at(org, (a, s))
                    if inside(p):
                        return False
                    for d, k, roof in ((n, g / 2, 0.0), (c, h / 2, S['roof_max'])):
                        for sg in (1, -1):
                            q = [x * sg for x in d]
                            if not (inside(t_at(p, (q, k + 0.25))) or (roof and _reach(inside, t_at(p, (q, k)), q, roof) is not None)):
                                return False
                    return True

                if not any(closed(a0 + (a1 - a0) * f) for f in (0.5, 0.25, 0.75)):      # most pairs are not a passage: say so in a few point tests
                    continue
                run = [a0 + (a1 - a0) * k / 20 for k in range(1, 20)]
                ok = [s for s in run if closed(s)]
                if len(ok) * (a1 - a0) / 20 < S['min_len'] * 0.6:
                    continue
                # the walls of this pair may be narrower than the passage (cut corners): its real size at the middle, when that is a slot's too
                mid = t_at(org, (a, (ok[0] + ok[-1]) / 2)); up, lo_ = (_reach(inside, mid, [x * sg for x in c], h / 2 + S['roof_max'], 0.02) for sg in (1, -1))
                if up and lo_ and (t0 if thin is c else w0) - e <= up + lo_ <= (t1 + S['gable'] if thin is c else w1) + e:
                    org = t_at(org, (c, (up - lo_) / 2)); t, w = (up + lo_, w) if thin is c else (t, up + lo_)
                found.append({'c': t_at(org, (a, (ok[0] + ok[-1]) / 2)), 'a': a, 'thin': thin, 'wide': wide, 't': round(t, 2), 'w': round(w, 2),
                              'run': (ok[-1] - ok[0]) / 2, 'lo': a0 - (ok[0] + ok[-1]) / 2, 'hi': a1 - (ok[0] + ok[-1]) / 2})
    out = []
    for s in sorted(found, key=lambda s: -(s['hi'] - s['lo'])):      # each passage shows up once per pair of its walls
        same = False
        for o in out:
            v = [s['c'][k] - o['c'][k] for k in range(3)]; x = t_dot(v, o['a'])
            off = math.sqrt(max(0.0, t_dot(v, v) - x * x))
            if abs(t_dot(s['a'], o['a'])) > 0.999 and off < 1.3 and o['lo'] - 0.5 <= x <= o['hi'] + 0.5:
                same = True; break
        if not same:
            out.append(s)
    return out


def bar(slot, rules, side, dt, dw):
    """Sample points of the tie from the slot's centre to `free` past the mouth on one side: [(distance, point)]."""
    T = rules['tie']; end = (slot['hi'] if side > 0 else -slot['lo']) + T['free']; st = rules['probe']['step']; n = int(math.ceil(end / st)); out = []
    for k in range(n + 1):
        x = min(k * st, end)
        for u in (-0.5, 0.5):
            for v in (-0.5, 0.0, 0.5):
                out.append((x, t_at(slot['c'], (slot['a'], side * x), (slot['thin'], dt + u * T['thick']), (slot['wide'], dw + v * T['wide']))))
    return out


def probe(slot, inside, others, rules, backed_by=None):
    """The straight bar in up to nine places of the section. others(points) -> {name: first index}. Fills slot["self"]
    (None, or how far past the centre the part itself stops it, per side) and slot["blocked"] ({name: free length past
    the mouth}). The tie is pushed in at one mouth (`free` of straight room) and its tip bends away once it stands
    `free_exit` out of the other."""
    T = rules['tie']; rt, rw = max(0.0, (slot['t'] - T['thick']) / 2 - 0.1), max(0.0, (slot['w'] - T['wide']) / 2 - 0.1)
    best = None
    for dt in (0.0, rt, -rt) if rt else (0.0,):
        for dw in (0.0, rw, -rw) if rw else (0.0,):
            stop, names, room = {}, {}, {}
            for side in (1, -1):
                pts = bar(slot, rules, side, dt, dw)
                hit = next((x for x, p in pts if inside(p)), None)
                if hit is not None:
                    stop[side] = round(hit, 1)
                else:
                    end = slot['hi'] if side > 0 else -slot['lo']; pts = [q for k, q in enumerate(pts) if k // 6 % 2 == 0 or k >= len(pts) - 6]     # every 1 mm: a bought board's body answers slowly
                    room[side] = {nm: round(pts[k][0] - end, 1) for nm, k in others([p for _, p in pts]).items()}
            free = {sd: min([T['free']] + list(r.values())) for sd, r in room.items()}
            if len(free) == 2:                                    # the roomier mouth is the one the tie goes in at
                in_ = max(free, key=free.get)
                names = dict({nm: v for nm, v in room[in_].items()} if free[in_] < T['free'] - 1e-6 else {},
                             **({nm: v for nm, v in room[-in_].items() if v < T['free_exit'] - 1e-6}))
            score = (len(stop), len(names))
            if best is None or score < best[0]:
                best = (score, stop, names)
            if score == (0, 0):
                break
        if best[0] == (0, 0):
            break
    slot['self'] = best[1] or None; slot['blocked'] = best[2]
    # the plastic beside the thin direction: the gate does not know which side the tie pulls on, so both count, unless
    # another part stands right behind it (a clip's floor on the arm it is tied to cannot tear out)
    st, need = rules['probe']['strap_step'], rules['limits']['strap_min'] + 0.5; sides, backed = [], []
    for sg in (1, -1):
        d = [x * sg for x in slot['thin']]; top = 0.0
        for f in (0.0, -0.8, 0.8):            # where it is closed: beyond that there is no strap
            p = t_at(slot['c'], (slot['a'], slot['run'] * f))
            x0 = _reach(inside, t_at(p, (d, slot['t'] / 2 - 0.05)), d, rules['slot']['roof_max'], 0.05)
            if x0 is None:
                continue
            q = t_at(p, (d, slot['t'] / 2 - 0.05 + x0)); k = 0.0
            while k < need and inside(t_at(q, (d, k + st))):
                k += st
            if k < need:                                          # the last step to 0.01
                a, b = k, k + st
                while b - a > 0.01:
                    m = (a + b) / 2; a, b = (m, b) if inside(t_at(q, (d, m))) else (a, m)
                k = a
            top = max(top, k)
        behind = top < rules['limits']['strap_min'] and (backed_by or others)([t_at(slot['c'], (slot['wide'], w), (d, slot['t'] / 2 + top + g))
                                                                for g in (0.3, 0.6, 0.9) for w in (-1.0, 0.0, 1.0)])
        sides.append(round(top, 2)); backed.append(bool(behind))
    loose = [v for v, b in zip(sides, backed) if not b]
    slot['strap'], slot['straps'] = min(loose) if loose else None, sides


def ceiling(slot, inside, down):
    """The flat width over the slot as it prints (mm), None when nothing flat hangs over it."""
    if not down:
        return None
    up = [-x for x in down]
    if abs(t_dot(slot['a'], up)) > 0.2:                             # a passage that climbs: its walls carry themselves
        return None
    for d, k, c in ((slot['thin'], slot['t'] / 2, slot['wide']), (slot['wide'], slot['w'] / 2, slot['thin'])):
        s = t_dot(d, up)
        if abs(s) < 0.98:
            continue
        d = [x * (1 if s > 0 else -1) for x in d]
        z = _reach(inside, t_at(slot['c'], (d, k - 0.1)), d, 3.0, 0.02)
        if z is None:
            return None
        p = t_at(slot['c'], (d, k - 0.1 + z - 0.08))
        l, r = (_reach(inside, p, [x * sg for x in c], 8.0, 0.05) for sg in (1, -1))
        return round(min((l or 8.0) + (r or 8.0), slot['hi'] - slot['lo']), 2)
    return None


def judge(slots, rules, accept=(), not_a_slot=(), expect=None, parts=()):
    """Findings of the measured slots. accept / not_a_slot: named places of a named part, with a reason. expect:
    {part: number of slots}: a slot that disappears, or that the gate can no longer see, is a finding."""
    L = rules['limits']; tol = L['tolerance']; T = rules['tie']; findings, accepted, other, seen = [], [], [], {}

    def near(e, s):
        return e.get('part') == s['part'] and math.dist(e['near'], s['at']) <= e.get('within_mm', 1.0)

    for s in slots:
        x = next((e for e in not_a_slot if near(e, s)), None) or next(({'why': 'a screw stands in it: %s' % n} for n, v in (s.get('blocked') or {}).items()
                                                                       if v < -0.5 and re.search(rules['screw_name'], n)), None)
        if x:
            other.append(dict(s, why=x.get('why', ''))); continue
        seen[s['part']] = seen.get(s['part'], 0) + 1; out = []

        def add(code, value, measured, expected, fix):
            out.append({'part': s['part'], 'code': code, 'at': s['at'], 'out': s['axis'], 'value_mm': value, 'measured': measured, 'expected': expected, 'fix': fix})

        size = 'slot %.1f x %.1f' % (s['t'], s['w'])
        if s.get('self'):
            add('not_straight', min(s['self'].values()), '%s: a straight tie stops in the part itself %s mm from the middle of the slot' % (size, ' and '.join('%.1f' % v for v in s['self'].values())),
                'one straight passage, open at both ends for %.0f mm' % T['free'], 'cut it straight through (a wall, a lug, or 45 deg through an edge) and fill the old corner; a turning tunnel takes no tie')
        elif s.get('blocked'):
            add('mouth_blocked', min(s['blocked'].values()), '%s: a straight tie meets %s' % (size, ', '.join('%s %.1f mm from the mouth' % kv for kv in sorted(s['blocked'].items()))),
                '%.0f mm of straight room at the mouth the tie goes in, %.0f at the other, on the assembled machine' % (T['free'], T['free_exit']), 'move or turn the slot; where the tie really goes in before that part, the owner accepts this place')
        if s['t'] < L['thin_min'] - tol or s['w'] < L['wide_min'] - tol:
            add('slot_small', s['t'], size, '%.1f x %.1f (at least %.1f wide)' % (L['thin_min'], L['wide_design'], L['wide_min']), 'widen it, keeping %.1f of plastic over it' % L['strap_min'])
        if s['strap'] is not None and s['strap'] < L['strap_min'] - tol:
            add('thin_strap', s['strap'], '%.2f of plastic over the %s' % (s['strap'], size), 'at least %.1f' % L['strap_min'], 'thicken the strap or move the slot in')
        if s.get('ceiling') is not None and s['ceiling'] > L['ceiling_max'] + L['ceiling_tolerance']:
            add('flat_ceiling', s['ceiling'], '%s prints under a flat ceiling %.1f wide' % (size, s['ceiling']), 'at most %.1f flat' % L['ceiling_max'],
                'print the wide side upright, or give the ceiling 45 deg corners; the slicer puts support into the slot')
        for f in out:
            e = next((e for e in accept if near(e, s) and f['code'] in (e.get('codes') or [])), None)
            accepted.append(dict(f, accepted=e.get('why', ''))) if e else findings.append(f)
    for n, k in sorted((expect or {}).items()):
        if n in parts and seen.get(n, 0) != k:
            findings.append({'part': n, 'code': 'slot_count', 'at': [0, 0, 0], 'out': [0, 0, 0], 'value_mm': None, 'measured': '%d tie slot(s) found' % seen.get(n, 0),
                             'expected': '%d (gate/settings.json "ties"."expect")' % k, 'fix': 'a slot was lost, added or changed its shape: look at the part, then correct the slot or the number'})
    return {'findings': findings, 'accepted': accepted, 'not_a_slot': other, 'slots': seen}


def support_in(slots, tips, to_model, cell, margin=0.3, past=2.0):
    """The slicer's support tips that lie in a slot (or within `past` of its mouths): {slot index: mm2}. tips: {cell:
    z} in the print frame, to_model turns a print point into a model point."""
    out = {}
    for c, z in tips.items():
        q = to_model([(c[0] + 0.5) * cell, (c[1] + 0.5) * cell, z])
        for k, s in enumerate(slots):
            v = [q[i] - s['at'][i] for i in range(3)]; x = t_dot(v, s['axis'])
            if abs(t_dot(v, s['thin'])) <= s['t'] / 2 + margin and abs(t_dot(v, s['wide'])) <= s['w'] / 2 + margin and s['ends'][0] - past <= x <= s['ends'][1] + past:
                out[k] = round(out.get(k, 0.0) + cell * cell, 2); break
    return out
