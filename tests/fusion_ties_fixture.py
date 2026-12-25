"""Fusion side of tests/test_ties_fusion.py: a new, unsaved document with a 200 x 20 x 30 block (in an occurrence moved
off the origin) and one tie slot per case, plus a board near one mouth. JOB = {}. Returns {"doc", "cases": {case: where,
world mm}}. The test closes the document without saving."""
import adsk.core, adsk.fusion, math

OFFSET = (30.0, -20.0, 7.0)


def job(JOB):
    app = adsk.core.Application.get()
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    des = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
    tb = adsk.fusion.TemporaryBRepManager.get(); BT = adsk.fusion.BooleanTypes; V = adsk.core.Vector3D.create

    def bar(c, u, v, a, b, w):
        return tb.createBox(adsk.core.OrientedBoundingBox3D.create(adsk.core.Point3D.create(*[x / 10 for x in c]), V(*u), V(*v), a / 10, b / 10, w / 10))

    X, Y = (1, 0, 0), (0, 1, 0); s = math.sqrt(.5); cases = {}
    block = bar((100, 10, 15), X, Y, 200, 20, 30)

    def cut(case, at, *bars):
        for b in bars:
            tb.booleanOperation(block, b, BT.DifferenceBooleanType)
        cases[case] = [at[i] + OFFSET[i] for i in range(3)]

    cut('upright', (10, 5, 15), bar((10, 5, 15), X, Y, 3, 5, 40))                                        # along z: no ceiling
    cut('small', (25, 5, 15), bar((25, 5, 15), X, Y, 2.2, 4.5, 40))
    cut('corner', (45, 3.182, 26.818), bar((45, 3.182, 26.818), X, (0, s, s), 5, 30, 3))                 # 45 deg through an edge
    cut('u', (70, 4, 15), bar((65, 2, 15), X, Y, 3, 8, 5), bar((75, 2, 15), X, Y, 3, 8, 5), bar((70, 4.5, 15), X, Y, 13, 3, 5))
    cut('flat', (100, 10, 6), bar((100, 10, 6), X, Y, 5, 40, 3))                                          # along y, the 5 lies flat
    cut('board', (130, 10, 6), bar((130, 10, 6), X, Y, 3, 40, 5))                                         # a board 3 mm behind one mouth
    cut('thin', (160, 10, 27.2), bar((160, 10, 27.2), X, Y, 3, 40, 3.6), bar((160, 10, 26.5), X, Y, 3, 40, 5))   # 1.0 left over the wide side: not a strap
    cut('weak', (195.5, 10, 6), bar((196.5, 10, 6), X, Y, 3, 40, 5))                                      # 2.0 to the end face
    m = adsk.core.Matrix3D.create(); m.translation = V(*[v / 10 for v in OFFSET])
    for name, b in (('Block', block), ('ref board', bar((130, 24, 6), X, Y, 40, 2, 20))):
        c = des.rootComponent.occurrences.addNewComponent(m).component; c.name = name
        bf = c.features.baseFeatures.add(); bf.startEdit(); c.bRepBodies.add(b, bf); bf.finishEdit(); c.bRepBodies.item(0).name = name
    return {'doc': doc.name, 'cases': cases}
