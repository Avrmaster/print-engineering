# Runs inside Fusion (fusion_rpc.run_job): every visible body of the document as a mesh in its place in the assembly, read-only.
# Hardware is told by its body name (JOB['hardware'] patterns); its axis is the axis of its largest cylinder / cone face.
import adsk.core, adsk.fusion, array, os, re


def job(J):
    app = adsk.core.Application.get(); doc = [d for d in app.documents if re.sub(r' v\d+$', '', d.name) == J['doc']]
    if not doc: raise RuntimeError('document %s is not open' % J['doc'])
    doc = doc[0]; des = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType')); root = des.rootComponent
    skip = [re.compile(p) for p in J.get('skip') or []]; hw = [(k, re.compile(p)) for k, p in J['hardware']]
    out, P, I, seen = [], array.array('f'), array.array('I'), {}
    items = [(None, b) for b in root.bRepBodies if b.isVisible]
    for o in root.allOccurrences:
        if o.isVisible: items += [(o, b) for b in o.bRepBodies if b.isVisible]
    for o, b in items:
        path = (o.fullPathName + '/' if o else '') + b.name
        if any(s.search(path) for s in skip): continue
        kind = next((k for k, p in hw if p.search(b.name)), 'part'); m = b.meshManager.displayMeshes.bestMesh
        if m is None or (kind == 'part' and b.faces.count <= 60):
            c = b.meshManager.createMeshCalculator(); c.surfaceTolerance = 0.005; m = c.calculate()
        co = m.nodeCoordinatesAsFloat; ix = m.nodeIndices; v0, i0 = len(P) // 3, len(I)
        P.extend(x * 10 for x in co); I.extend(ix)
        k = path; seen[k] = seen.get(k, 0) + 1
        rec = {'id': k if seen[k] == 1 else '%s (%d)' % (k, seen[k]), 'name': b.name, 'comp': o.component.name if o else '', 'kind': kind, 'groups': [[v0, len(co) // 3, i0, len(ix)]]}
        ap = b.appearance
        try:
            c = next(p.value for p in ap.appearanceProperties if p.name == 'Color' and p.value); rec['color'] = '#%02x%02x%02x' % (c.red, c.green, c.blue)
        except Exception: pass
        if kind != 'part':
            best = None
            for f in b.faces:
                g = f.geometry
                if g.surfaceType in (adsk.core.SurfaceTypes.CylinderSurfaceType, adsk.core.SurfaceTypes.ConeSurfaceType) and (best is None or f.area > best[0]): best = (f.area, g.axis, g.origin)
            if best: rec['ax'] = [best[1].x, best[1].y, best[1].z]; rec['on'] = [best[2].x * 10, best[2].y * 10, best[2].z * 10]
        out.append(rec)
    with open(J['bin'], 'wb') as f: P.tofile(f); I.tofile(f)
    return {'doc': J['doc'], 'version': doc.dataFile.versionNumber if doc.dataFile else 0, 'modified': doc.isModified, 'pos_bytes': len(P) * 4, 'bodies': out}
