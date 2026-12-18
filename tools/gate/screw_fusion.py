"""Fusion side of the screw gate: read the facts screw_core.judge() works on. Runs through fusion_rpc; read-only.

JOB = {"doc", "all_parts": [{"name", "component" | "path", "body"}] (every printed part: any of them can carry a head),
"names": the asked parts or None, "rules": the merged rules}

A screw is every body whose name matches rules["screw_name"] (M3x10 ISO 7380 ...), drawn as one body or as two (a "head"
body and the "shank" body on its axis). Its seat, axis and head come from its cylinders, the head's size from the rules
table when the table has that screw. The rest is felt with pointContainment in world coordinates, on a ring of angles:
which body is under the head (a washer is looked through), how much of the printed part is under the seat, how high that
part stands round the head, and whether plastic stands inside the head's room. World mm throughout."""
import adsk.core, adsk.fusion, math, re, time

CM = 10.0


def _walk(root):
    out, stack = [], list(root.occurrences)
    while stack:
        o = stack.pop(); out.append(o); stack.extend(o.childOccurrences)
    return out


def _find(des, spec, by_comp):
    if spec.get('path'):
        occs, occ = des.rootComponent.occurrences, None
        for p in spec['path']:
            occ = next((o for o in occs if o.name == p), None)
            if occ is None:
                raise KeyError('no occurrence %r' % p)
            occs = occ.childOccurrences
        bodies = list(occ.bRepBodies)
    elif spec.get('component'):
        occs = by_comp.get(spec['component'], [])
        if len(occs) != 1:
            raise KeyError('component %r has %d occurrences' % (spec['component'], len(occs)))
        bodies = list(occs[0].bRepBodies)
    else:
        bodies = list(des.rootComponent.bRepBodies)
    if spec.get('body'):
        bodies = [b for b in bodies if b.name == spec['body']]
    if len(bodies) != 1:
        raise KeyError('%d bodies match %r' % (len(bodies), spec.get('body')))
    return bodies[0]


def _box(b):
    k = b.boundingBox
    return [k.minPoint.x * CM, k.minPoint.y * CM, k.minPoint.z * CM, k.maxPoint.x * CM, k.maxPoint.y * CM, k.maxPoint.z * CM]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cyls(body):
    """[(radius, origin, axis, t0, t1)] of the cylindrical faces, t along the face's axis."""
    out = []
    for f in body.faces:
        g = f.geometry
        if g.objectType != adsk.core.Cylinder.classType():
            continue
        o = [g.origin.x * CM, g.origin.y * CM, g.origin.z * CM]; a = [g.axis.x, g.axis.y, g.axis.z]
        n = math.sqrt(_dot(a, a)); a = [x / n for x in a]; ts = []
        for e in f.edges:
            ok, p0, p1 = e.evaluator.getParameterExtents()
            ok, pts = e.evaluator.getStrokes(p0, p1, 0.01)
            ts += [_dot([q.x * CM - o[0], q.y * CM - o[1], q.z * CM - o[2]], a) for q in pts]
        if ts:
            out.append((g.radius * CM, o, a, min(ts), max(ts)))
    return out


def _span(c, base, a):
    """(t0, t1) of a cylinder along the line base + t a."""
    k = 1 if _dot(c[2], a) > 0 else -1
    s = _dot([c[1][i] - base[i] for i in range(3)], a)
    return tuple(sorted((s + k * c[3], s + k * c[4])))


def _screws(items, rules):
    """Screws of the document: {"name", "path", "seat": point, "out": axis from the seat to the head top, "head_d", "head_h"}."""
    pat = re.compile(rules['screw_name']); heads, shanks, out, odd = [], [], [], []
    for name, path, b in items:
        if not pat.search(name):
            continue
        (shanks if 'shank' in name else heads).append((name, path, b, _cyls(b)))
    for name, path, b, cs in heads:
        if not cs:
            odd.append(path); continue
        big = max(cs, key=lambda c: c[0])
        base, a = big[1], big[2]
        same = [c for c in cs if abs(_dot(c[2], a)) > 0.999]
        h0, h1 = _span(big, base, a)
        small = [c for c in same if c[0] < big[0] - 0.4]
        bx = _box(b); corners = [[bx[i], bx[j], bx[k]] for i in (0, 3) for j in (1, 4) for k in (2, 5)]
        if 'head' in name:                                       # its shank: the body of the same occurrence on the same axis
            best = None
            for n2, p2, b2, c2 in shanks:
                if p2.rsplit('/', 1)[0] != path.rsplit('/', 1)[0]:
                    continue
                for c in c2:
                    w = [c[1][i] - base[i] for i in range(3)]; t = _dot(w, a)
                    if abs(_dot(c[2], a)) < 0.999 or math.sqrt(max(0, _dot(w, w) - t * t)) > 0.2:
                        continue
                    s = _span(c, base, a); gap = max(h0 - s[1], s[0] - h1)
                    if gap < 1.0 and (best is None or gap < best[0]):
                        best = (gap, s)
            if best is None:
                odd.append(path); continue
            s = best[1]
            ts = [_dot([c[i] - base[i] for i in range(3)], a) for c in corners]
            # a box corner lies off the axis: good only for an axis parallel to x, y or z; else the cylinder's own ends
            lo, hi = (min(ts), max(ts)) if max(abs(x) for x in a) > 0.9999 else (h0, h1)
        elif small:
            s = (min(_span(c, base, a)[0] for c in small), max(_span(c, base, a)[1] for c in small)); lo, hi = h0, h1
        else:
            odd.append(path); continue
        up = 1 if (lo + hi) / 2 > (s[0] + s[1]) / 2 else -1      # +1: the head is on the +a side of the shank
        t = lo if up > 0 else hi
        m = pat.search(name); size, std = 'M' + m.group('m'), m.group('std')
        tab = (rules['heads'].get(std) or {}).get(size)
        out.append({'name': name, 'path': path, 'size': size, 'std': std, 'seat': [base[i] + a[i] * t for i in range(3)],
                    'out': [x * up for x in a], 'model_d': round(2 * big[0], 3), 'model_h': round(hi - lo, 3),
                    'head_d': tab['d'] if tab else round(2 * big[0], 3), 'head_h': tab['k'] if tab else round(hi - lo, 3),
                    'shank_d': float(m.group('m')), 'length': float(m.group('len'))})
    return out, odd


def job(JOB):
    t_start = time.time(); rules = JOB['rules']; probe = rules['probe']
    app = adsk.core.Application.get()
    docs = [x for x in app.documents if x.name == JOB['doc']] if JOB.get('doc') else [app.activeDocument]
    if not docs:
        raise KeyError('document %r is not open' % JOB.get('doc'))
    d = docs[0]; des = adsk.fusion.Design.cast(d.products.itemByProductType('DesignProductType'))
    occs = _walk(des.rootComponent); by_comp = {}
    for o in occs:
        by_comp.setdefault(o.component.name, []).append(o)
    items = [(b.name, b.name, b) for b in des.rootComponent.bRepBodies]
    for o in occs:
        items += [(b.name, o.fullPathName + '/' + b.name, b) for b in o.bRepBodies]
    parts, errors = [], []
    for spec in JOB['all_parts']:
        try:
            parts.append((spec['name'], _find(des, spec, by_comp)))
        except Exception as e:
            errors.append({'part': spec['name'], 'error': '%s: %s' % (type(e).__name__, e)})
    boxes = {n: _box(b) for n, b in parts}; printed = {b.entityToken for n, b in parts}
    screws, odd = _screws(items, rules)
    names = set(JOB.get('names') or boxes)                       # only screws whose seat lies in the box of an asked part

    def in_box(bx, q, m=0.0):
        return all(bx[i] - m <= q[i] <= bx[i + 3] + m for i in range(3))

    screws = [s for s in screws if JOB.get('names') is None or any(n in boxes and in_box(boxes[n], s['seat'], 4.0) for n in names)]
    other = [(n, b, _box(b)) for n, p, b in items if not re.search(rules['screw_name'], n) and b.entityToken not in printed]
    washers = [w for w in other if re.search(rules['washer_name'], w[0])]
    IN = adsk.fusion.PointContainment.PointInsidePointContainment

    def has(b, bx, q):
        return in_box(bx, q) and b.pointContainment(adsk.core.Point3D.create(q[0] / CM, q[1] / CM, q[2] / CM)) == IN

    N, half, step = probe['angles'], probe['angles'] * probe['half'], probe['step']
    for s in screws:
        a = s['out']; u = [1.0, 0, 0] if abs(a[0]) < 0.9 else [0, 1.0, 0]
        e1 = [a[1] * u[2] - a[2] * u[1], a[2] * u[0] - a[0] * u[2], a[0] * u[1] - a[1] * u[0]]
        n = math.sqrt(_dot(e1, e1)); e1 = [x / n for x in e1]
        e2 = [a[1] * e1[2] - a[2] * e1[1], a[2] * e1[0] - a[0] * e1[2], a[0] * e1[1] - a[1] * e1[0]]
        dirs = [[math.cos(2 * math.pi * k / N) * e1[i] + math.sin(2 * math.pi * k / N) * e2[i] for i in range(3)] for k in range(N)]

        def ring(b, bx, t, r):
            """How many of the N points on the circle of radius r, t above the drawn seat, lie in the body."""
            return sum(has(b, bx, [s['seat'][i] + a[i] * t + dirs[k][i] * r for i in range(3)]) for k in range(N))

        def edge(test, lo, hi):
            """Where test turns from true (at lo) to false (at hi), to 0.01 mm."""
            while abs(hi - lo) > 0.01:
                m = (lo + hi) / 2
                lo, hi = (m, hi) if test(m) else (lo, m)
            return (lo + hi) / 2

        rm = (s['shank_d'] / 2 + 0.3 + s['head_d'] / 2) / 2; drawn = 0.0; wide = s['head_d']; s['washers'] = []
        for _ in range(4):                                       # look through the washers under the head
            w = next((w for w in washers if w[0] not in s['washers'] and ring(w[1], w[2], drawn - 0.1, rm) >= half), None)
            cw = _cyls(w[1]) if w else None
            if not cw:
                break
            c = max(cw, key=lambda c: c[0]); s['washers'].append(w[0]); drawn = _span(c, s['seat'], a)[0]; wide = max(wide, 2 * c[0])
        near = [(n_, b_, boxes[n_]) for n_, b_ in parts if in_box(boxes[n_], s['seat'], 4.0)]
        s['wide'] = round(wide, 2); s['host'] = None
        rs = rm if not s['washers'] else (s['shank_d'] / 2 + 0.3 + wide / 2) / 2
        on = [(ring(b_, x_, drawn - 0.1, rs), n_) for n_, b_, x_ in other if in_box(x_, s['seat'], wide + 4.0)]
        s['on'] = sorted((n_ for c_, n_ in on if c_), key=str)
        if any(c_ >= half for c_, n_ in on):
            continue                                             # it sits on a bought part or a copy that is no printed part here
        # the host: the printed part with the most plastic in the first millimetre under the seat
        best = max([(max(ring(b_, x_, drawn - dz, rs) for dz in (0.1, 0.4, 0.75)), n_, b_, x_) for n_, b_, x_ in near] or [(0, None, None, None)], key=lambda q: q[0])
        if best[0] < half:
            s['touches'] = best[1] if best[0] else None
            continue
        s['host'], b, bx = best[1], best[2], best[3]
        # the real seat: the first plastic the head meets on its way in (a seat with bridge steps carries it on a part of the ring)
        meets = lambda t: ring(b, bx, t, rs) >= N * probe['seat_share']
        t = next((x for x in [probe['seat_look'] - 0.1 * k for k in range(int(20 * probe['seat_look']) + 1)] if meets(drawn + x)), None)
        if t is None:
            s['seat_off'] = None; seat = drawn
        elif t >= probe['seat_look']:
            s['seat_off'] = round(t, 2); seat = drawn            # plastic stands in front of the whole head
        else:
            seat = edge(meets, drawn + t, drawn + t + 0.1); s['seat_off'] = round(seat - drawn, 2) + 0.0
        solid = lambda r, k: ring(b, bx, seat + k, r) >= half
        t, gap, under = step / 2, 0.0, 0.0
        while t < probe['under_max'] + step:
            if solid(rs, -t):
                under, gap = t, 0.0
            else:
                gap += step
                if gap > (probe['bridge_steps'] if under < probe['bridge_steps'] else 0):
                    break
            t += step
        s['under'] = round(edge(lambda q: solid(rs, -q), under, under + step), 2) if 0 < under < probe['under_max'] else round(under, 2)
        # the part's face reaches past the head (else the head sits on the end of a sleeve and no counterbore is possible)
        s['rim'] = round(ring(b, bx, seat - 0.1, wide / 2 + probe['rim_out']) / N, 2)
        rw, t, wall = wide / 2 + probe['wall_out'], step / 2, 0.0
        while t < probe['wall_max'] and solid(rw, t):
            wall = t; t += step
        if wall < probe['wall_max'] - step:
            wall = edge(lambda q: solid(rw, q), wall, wall + step) if wall or solid(rw, 0.02) else 0.0
        s['wall'] = round(wall, 2); s['top'] = round(s['head_h'] - drawn, 2)       # the washers' thickness + the head
        s['hits'] = [[n_, k_] for n_, b_, x_ in near for k_ in
                     [sum(ring(b_, x_, seat - drawn + s['head_h'] * f, s['head_d'] / 2 + probe['radial_clearance']) for f in (0.15, 0.5, 0.9))] if k_]
    for s in screws:
        for k in ('seat', 'out'):
            s[k] = [round(x, 3) + 0.0 for x in s[k]]
    return {'doc': d.name, 'version': d.dataFile.versionNumber if d.dataFile else 0, 'modified': d.isModified, 'screws': screws, 'odd': odd,
            'errors': errors, 'bodies': {n: {'faces': b.faces.count, 'volume_mm3': round(b.volume * 1000, 2), 'area_mm2': round(b.area * 100, 2)} for n, b in parts},
            'fusion_s': round(time.time() - t_start, 2)}
