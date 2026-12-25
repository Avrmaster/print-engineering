"""Fusion side of the tie-slot gate: read-only. ties_gate.py pastes ties_core.py in front.

JOB = {"doc", "parts": [{"name", "component" | "path", "body", "down"}], "rules"}

Per printed part: its planar faces (outline points, straight edge directions), the slots ties_core finds in them, and for
each slot the straight tie bar tried against the part and against every other body of the document in the pose it stands
in, the plastic beside it and the flat ceiling as it prints. World mm throughout."""
import adsk.core, adsk.fusion, re, time

_CM = 10.0


def _walk(root):
    out, stack = [], list(root.occurrences)
    while stack:
        o = stack.pop(); out.append(o); stack.extend(o.childOccurrences)
    return out


def _body(des, spec, by_comp):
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


def _mm(p):
    return [p.x * _CM, p.y * _CM, p.z * _CM]


def _box(b):
    k = b.boundingBox; return _mm(k.minPoint) + _mm(k.maxPoint)


def _faces(body, rules):
    """The planar faces that look at another one across a slot's width; reading edges is slow, so only theirs are read."""
    S = rules['slot']; bands = [(S['thin'][0] - .05, S['thin'][1] + .05), (S['wide'][0] - .05, S['wide'][1] + .05)]; fs, by, keep, out = [], {}, set(), []
    for f in body.faces:
        g = f.geometry
        if g.objectType != adsk.core.Plane.classType():
            continue
        q = f.pointOnFace; ok, n = f.evaluator.getNormalAtPoint(q); n = [n.x, n.y, n.z]
        by.setdefault(tuple(round(x, 1) + 0.0 for x in n), []).append(len(fs)); fs.append((f, n, t_dot(n, _mm(q)), _box(f)))      # noqa: F821
    for key, ids in by.items():
        opp = [j for k, js in by.items() if all(abs(k[i] + key[i]) < .15 for i in range(3)) for j in js]
        for i in ids:
            n, bi = fs[i][1], fs[i][3]
            for j in opp:
                gap = -fs[j][2] - fs[i][2]
                if any(a <= gap <= b for a, b in bands) and all(bi[k] - 8 <= fs[j][3][k + 3] and fs[j][3][k] - 8 <= bi[k + 3] for k in range(3)) \
                        and t_dot(n, fs[j][1]) < -.9999:                                                                          # noqa: F821
                    keep.add(i); keep.add(j)
    for i in sorted(keep):
        f, n = fs[i][:2]; pts, dirs = [], []
        for e in f.edges:
            ev = e.evaluator; ok, a, b = ev.getParameterExtents()
            if e.geometry.objectType == adsk.core.Line3D.classType():
                ok, p = ev.getPointAtParameter(a); ok, q = ev.getPointAtParameter(b); p, q = _mm(p), _mm(q); pts += [p, q]
                v = [q[i] - p[i] for i in range(3)]
                if t_dot(v, v) > 0.01:                                             # noqa: F821  ties_core
                    dirs.append(t_unit(v))                                         # noqa: F821
            else:
                ok, s = ev.getStrokes(a, b, 0.01); pts += [_mm(q) for q in s]
        if pts:
            out.append({'n': n, 'pts': pts, 'dirs': dirs})
    return out


def job(JOB):
    t_start = time.time(); rules = JOB['rules']; app = adsk.core.Application.get()
    docs = [x for x in app.documents if x.name == JOB['doc']] if JOB.get('doc') else [app.activeDocument]
    if not docs:
        raise KeyError('document %r is not open' % JOB.get('doc'))
    d = docs[0]; des = adsk.fusion.Design.cast(d.products.itemByProductType('DesignProductType'))
    occs = _walk(des.rootComponent); by_comp = {}; IN = adsk.fusion.PointContainment.PointInsidePointContainment
    for o in occs:
        by_comp.setdefault(o.component.name, []).append(o)
    skip = re.compile(rules['ignore_neighbours']); around, unseen = [], []
    for own, bs in [('', des.rootComponent.bRepBodies)] + [(o.component.name, o.bRepBodies) for o in occs]:
        for b in bs:                                              # hidden bodies are variants or forgotten: named, not judged
            if not skip.search(b.name) and not skip.search(own):
                (around if b.isVisible else unseen).append((b.name if own in ('', b.name) else '%s / %s' % (own, b.name), b, _box(b)))

    solids = []                                                   # mesh bodies (a bought part from an STL): their box counts as solid, for `backed` only
    for own, ms in [('', des.rootComponent.meshBodies)] + [(o.component.name, o.component.meshBodies) for o in occs]:
        for m in ms:
            if not m.isVisible:
                continue
            for o in ([None] if not own else [o for o in occs if o.component.name == own]):
                q = m.createForAssemblyContext(o) if o else m; x = _box(q)
                if x not in solids:
                    solids.append(x)

    def tester(b, bx):
        lo, hi = [v - 0.01 for v in bx[:3]], [v + 0.01 for v in bx[3:]]
        P, has = adsk.core.Point3D.create, b.pointContainment
        def inside(q):
            return lo[0] <= q[0] <= hi[0] and lo[1] <= q[1] <= hi[1] and lo[2] <= q[2] <= hi[2] and has(P(q[0] / _CM, q[1] / _CM, q[2] / _CM)) == IN
        return inside

    t_a = time.time() - t_start; slots, errors, bodies, times = [], [], {}, {'around': round(t_a, 1)}
    for spec in JOB['parts']:
        try:
            b = _body(des, spec, by_comp)
        except Exception as e:
            errors.append({'part': spec['name'], 'error': '%s: %s' % (type(e).__name__, e)}); continue
        t0 = time.time(); bodies[spec['name']] = {'faces': b.faces.count, 'volume_mm3': round(b.volume * 1000, 2), 'area_mm2': round(b.area * 100, 2)}
        inside = tester(b, _box(b)); me = b.entityToken
        fs = _faces(b, rules); t1 = time.time(); found = find_slots(fs, inside, rules); times[spec['name']] = [round(t1 - t0, 1), round(time.time() - t1, 1), len(fs)]   # noqa: F821
        for s in found:
            t2 = time.time()
            r = rules['tie']['free'] + max(s['hi'], -s['lo']) + 3
            near = [(n, tester(q, x)) for n, q, x in around if all(x[i] - r <= s['c'][i] <= x[i + 3] + r for i in range(3)) and q.entityToken != me]

            def others(pts):
                got = {}
                for n, t in near:
                    k = next((k for k, p in enumerate(pts) if t(p)), None)
                    if k is not None:
                        got[n] = k
                return got

            def behind(pts):
                return bool(others(pts)) or any(all(x[i] - 0.5 <= p[i] <= x[i + 3] + 0.5 for i in range(3)) for x in solids for p in pts)

            probe(s, inside, others, rules, behind)                                        # noqa: F821
            pts = [p for sd in (1, -1) for _, p in bar(s, rules, sd, 0.0, 0.0)]                                                      # noqa: F821
            dark = sorted(n for n, q, x in unseen if q.entityToken != me and all(x[i] - r <= s['c'][i] <= x[i + 3] + r for i in range(3)) and any(map(tester(q, x), pts)))
            times['probes'] = times.get('probes', 0) + time.time() - t2
            slots.append({'hidden': dark, 'part': spec['name'], 'at': [round(x, 2) for x in s['c']], 'axis': [round(x, 4) + 0.0 for x in s['a']],
                          'thin': [round(x, 4) + 0.0 for x in s['thin']], 'wide': [round(x, 4) + 0.0 for x in s['wide']], 't': s['t'], 'w': s['w'],
                          'ends': [round(s['lo'], 2), round(s['hi'], 2)], 'strap': s['strap'], 'ceiling': ceiling(s, inside, spec.get('down')),   # noqa: F821
                          'self': s['self'] and {str(k): v for k, v in s['self'].items()}, 'blocked': s['blocked'], 'straps': s['straps']})
    return {'doc': d.name, 'version': d.dataFile.versionNumber if d.dataFile else 0, 'modified': d.isModified, 'slots': slots,
            'errors': errors, 'bodies': bodies, 'times': times, 'fusion_s': round(time.time() - t_start, 2)}
