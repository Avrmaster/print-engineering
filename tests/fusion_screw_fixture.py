"""Fusion side of tests/test_screw_fusion.py: a new, unsaved document with a 160 x 30 x 12 block (in an occurrence moved
off the origin) and one screw per case, heads up. JOB = {}. Returns {"doc", "cases": {case: seat, world mm}}.
The test closes the document without saving."""
import adsk.core, adsk.fusion

OFFSET = (30.0, -20.0, 7.0)


def job(JOB):
    app = adsk.core.Application.get()
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    des = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
    tb = adsk.fusion.TemporaryBRepManager.get(); BT = adsk.fusion.BooleanTypes

    def cyl(x, z0, z1, d):
        return tb.createCylinderOrCone(adsk.core.Point3D.create(x / 10, 1.5, z0 / 10), d / 20, adsk.core.Point3D.create(x / 10, 1.5, z1 / 10), d / 20)

    block = tb.createBox(adsk.core.OrientedBoundingBox3D.create(adsk.core.Point3D.create(8, 1.5, 0.6), adsk.core.Vector3D.create(1, 0, 0),
                                                              adsk.core.Vector3D.create(0, 1, 0), 16, 3, 1.2))
    bodies, cases = [], {}

    def cut(t):
        tb.booleanOperation(block, t, BT.DifferenceBooleanType)

    def put(case, x, seat, size='M4', std='ISO 7380', pocket=True, drawn=0.0, washer=0.0, one=False):
        d, k, m, cb, hole = {('M4', 'ISO 7380'): (7.6, 2.2, 4, 8.6, 4.5), ('M3', 'DIN 912'): (5.5, 3.0, 3, 6.5, 3.4)}[(size, std)]
        cut(cyl(x, -1, 13, hole))
        if pocket:
            cut(cyl(x, seat, 13, cb))
        z = seat + washer + drawn; n = len(bodies)
        if washer:
            w = cyl(x, seat, seat + washer, 12); tb.booleanOperation(w, cyl(x, seat - 1, seat + washer + 1, 3.2), BT.DifferenceBooleanType)
            bodies.append(('washer M3x12x1.5 #%d' % n, w))
        head, shank = cyl(x, z, z + k, d), cyl(x, z - 10, z, m)
        if one:
            tb.booleanOperation(head, shank, BT.UnionBooleanType); bodies.append(('%sx10 %s %s' % (size, std, case), head))
        else:
            bodies.append(('%sx10 %s head (%s) #%d' % (size, std, case, n), head)); bodies.append(('%sx10 %s shank (%s) #%d' % (size, std, case, n + 1), shank))
        cases[case] = [x + OFFSET[0], 15 + OFFSET[1], z + OFFSET[2]]

    put('good', 10, 9.3)
    put('good_one_body', 25, 8.5, 'M3', 'DIN 912', one=True)
    put('flat_face', 40, 12.0, pocket=False)
    put('flat_one_body', 55, 12.0, 'M3', 'DIN 912', pocket=False, one=True)
    put('proud', 70, 11.0)
    put('thin', 85, 4.0)                                          # 4.0 under the head, sunk 5.8
    put('in_plastic', 100, 8.0, pocket=False)
    put('floats', 115, 9.0, drawn=0.2)
    put('washer', 130, 12.0, 'M3', 'DIN 912', pocket=False, washer=1.5)
    # the good counterbore with two bridge steps: the head rests on the ring beside a 4.5 slot
    put('bridge_steps', 145, 9.3)
    cut(tb.createBox(adsk.core.OrientedBoundingBox3D.create(adsk.core.Point3D.create(14.5, 1.5, 0.915), adsk.core.Vector3D.create(1, 0, 0),
                                                            adsk.core.Vector3D.create(0, 1, 0), 0.45, 0.8, 0.03)))
    m = adsk.core.Matrix3D.create(); m.translation = adsk.core.Vector3D.create(*[v / 10 for v in OFFSET])
    for name, bs in (('Block', [('Block', block)]), ('ref hardware', bodies)):
        c = des.rootComponent.occurrences.addNewComponent(m).component; c.name = name
        bf = c.features.baseFeatures.add(); bf.startEdit()
        for n, b in bs:
            c.bRepBodies.add(b, bf)
        bf.finishEdit()
        for i, (n, b) in enumerate(bs):
            c.bRepBodies.item(i).name = n
    return {'doc': doc.name, 'cases': cases}
