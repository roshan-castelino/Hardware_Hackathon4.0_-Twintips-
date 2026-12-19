"""Convert an STL mesh into a STEP file (AP214): one solid with a flat face for every triangle.

    python stl_to_step.py part.stl part.step "Part name"

The STL triangles are welded at shared corners. If every edge joins exactly two triangles the shell is closed and the file
holds a MANIFOLD_SOLID_BREP; otherwise it holds a surface model. Units are millimetres, as in the STL."""
import math, struct, sys


def read_stl(fn):
    data = open(fn, 'rb').read()
    n = struct.unpack('<I', data[80:84])[0] if len(data) >= 84 else 0
    if len(data) == 84 + 50 * n:                              # binary
        tris = []
        for i in range(n):
            v = struct.unpack('<12f', data[84 + 50 * i: 84 + 50 * i + 48])
            tris.append((v[3:6], v[6:9], v[9:12]))
        return tris
    tris, cur = [], []                                         # ASCII
    for line in data.decode('ascii', 'replace').splitlines():
        w = line.split()
        if w and w[0] == 'vertex':
            cur.append(tuple(map(float, w[1:4])))
            if len(cur) == 3: tris.append(tuple(cur)); cur = []
    return tris


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def unit(a):
    m = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
    return (a[0] / m, a[1] / m, a[2] / m) if m else None
def f(x):
    """STEP REAL: always has a decimal point, e.g. 1. or -0.25"""
    s = ('%.6f' % x).rstrip('0')
    return '0.' if s in ('-0.', '0.') else s
def p3(a): return '(%s,%s,%s)' % tuple(f(c) for c in a)


def convert(stl, step, name):
    tris = read_stl(stl)
    key = lambda p: (round(p[0], 5), round(p[1], 5), round(p[2], 5))
    vid, verts, faces = {}, [], []
    for t in tris:
        ids = []
        for p in t:
            k = key(p)
            if k not in vid: vid[k] = len(verts); verts.append(k)
            ids.append(vid[k])
        if len(set(ids)) < 3: continue                         # zero-area sliver
        nrm = unit(cross(sub(verts[ids[1]], verts[ids[0]]), sub(verts[ids[2]], verts[ids[0]])))
        if nrm is None: continue
        faces.append((ids, nrm))
    uses = {}
    for ids, _ in faces:
        for j in range(3):
            a, b = ids[j], ids[(j + 1) % 3]
            uses.setdefault((min(a, b), max(a, b)), []).append((a, b))
    closed = all(len(u) == 2 and u[0] != u[1] for u in uses.values())

    out, n = [], [0]
    def E(s):
        n[0] += 1; out.append('#%d=%s;' % (n[0], s)); return n[0]
    ctx_app = E("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
    E("APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#%d)" % ctx_app)
    pctx = E("PRODUCT_CONTEXT('',#%d,'mechanical')" % ctx_app)
    prod = E("PRODUCT('%s','%s','',(#%d))" % (name, name, pctx))
    E("PRODUCT_RELATED_PRODUCT_CATEGORY('part',$,(#%d))" % prod)
    pdf = E("PRODUCT_DEFINITION_FORMATION('','',#%d)" % prod)
    pdctx = E("PRODUCT_DEFINITION_CONTEXT('part definition',#%d,'design')" % ctx_app)
    pd = E("PRODUCT_DEFINITION('design','',#%d,#%d)" % (pdf, pdctx))
    pds = E("PRODUCT_DEFINITION_SHAPE('','',#%d)" % pd)
    lu = E("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))")
    au = E("(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))")
    su = E("(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())")
    unc = E("UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-05),#%d,'distance_accuracy_value','confusion accuracy')" % lu)
    gctx = E("(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#%d))GLOBAL_UNIT_ASSIGNED_CONTEXT((#%d,#%d,#%d))REPRESENTATION_CONTEXT('',''))" % (unc, lu, au, su))
    o = E("CARTESIAN_POINT('',(0.,0.,0.))"); zd = E("DIRECTION('',(0.,0.,1.))"); xd = E("DIRECTION('',(1.,0.,0.))")
    origin = E("AXIS2_PLACEMENT_3D('',#%d,#%d,#%d)" % (o, zd, xd))

    cp = [E("CARTESIAN_POINT('',%s)" % p3(v)) for v in verts]
    vp = [E("VERTEX_POINT('',#%d)" % c) for c in cp]
    edge = {}
    for (a, b), _ in uses.items():
        d = unit(sub(verts[b], verts[a])); L = math.dist(verts[a], verts[b])
        dr = E("DIRECTION('',%s)" % p3(d)); vec = E("VECTOR('',#%d,%s)" % (dr, f(L)))
        ln = E("LINE('',#%d,#%d)" % (cp[a], vec))
        edge[(a, b)] = E("EDGE_CURVE('',#%d,#%d,#%d,.T.)" % (vp[a], vp[b], ln))
    fids = []
    for ids, nrm in faces:
        oe = []
        for j in range(3):
            a, b = ids[j], ids[(j + 1) % 3]
            oe.append(E("ORIENTED_EDGE('',*,*,#%d,%s)" % (edge[(min(a, b), max(a, b))], '.T.' if a < b else '.F.')))
        loop = E("EDGE_LOOP('',(%s))" % ','.join('#%d' % x for x in oe))
        bound = E("FACE_OUTER_BOUND('',#%d,.T.)" % loop)
        xdir = unit(sub(verts[ids[1]], verts[ids[0]]))
        ax = E("AXIS2_PLACEMENT_3D('',#%d,#%d,#%d)" % (cp[ids[0]], E("DIRECTION('',%s)" % p3(nrm)), E("DIRECTION('',%s)" % p3(xdir))))
        pl = E("PLANE('',#%d)" % ax)
        fids.append(E("ADVANCED_FACE('',(#%d),#%d,.T.)" % (bound, pl)))
    flist = ','.join('#%d' % x for x in fids)
    if closed:
        shell = E("CLOSED_SHELL('',(%s))" % flist)
        body = E("MANIFOLD_SOLID_BREP('%s',#%d)" % (name, shell))
        rep = E("ADVANCED_BREP_SHAPE_REPRESENTATION('%s',(#%d,#%d),#%d)" % (name, origin, body, gctx))
    else:
        shell = E("OPEN_SHELL('',(%s))" % flist)
        body = E("SHELL_BASED_SURFACE_MODEL('%s',(#%d))" % (name, shell))
        rep = E("MANIFOLD_SURFACE_SHAPE_REPRESENTATION('%s',(#%d,#%d),#%d)" % (name, origin, body, gctx))
    E("SHAPE_DEFINITION_REPRESENTATION(#%d,#%d)" % (pds, rep))

    head = ["ISO-10303-21;", "HEADER;", "FILE_DESCRIPTION(('%s, converted from %s'),'2;1');" % (name, stl.replace('\\', '/').split('/')[-1]),
            "FILE_NAME('%s','2026-12-19T00:00:00',(''),(''),'stl_to_step.py','stl_to_step.py','');" % step.replace('\\', '/').split('/')[-1],
            "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));", "ENDSEC;", "DATA;"]
    open(step, 'w', newline='\n').write('\n'.join(head + out + ['ENDSEC;', 'END-ISO-10303-21;', '']))
    return len(tris), len(faces), len(verts), closed


if __name__ == '__main__':
    t, fc, v, closed = convert(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'part')
    print('%s: %d triangles -> %d faces, %d vertices, %s' % (sys.argv[2], t, fc, v, 'closed solid' if closed else 'OPEN surface'))
