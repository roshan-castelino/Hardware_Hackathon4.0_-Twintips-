"""Whole machine as one GLB for the web page's 3D viewer, built from the same part definitions as the Onshape model.
Needs: pip install trimesh manifold3d
python export_glb.py [out.glb]          the machine, plus out.glb.js
python export_glb.py --wrap x.glb       only write x.glb.js (e.g. for the KiCad board export)
The .glb.js copy lets the page show the model when it is opened from disk, where browsers block loading the .glb."""
import sys, base64


def wrap(path):
    b = base64.b64encode(open(path, 'rb').read()).decode()
    name = 'assets/' + path.replace('\\', '/').split('/')[-1]
    open(path + '.js', 'w').write(f'window.GLB&&GLB("{name}","{b}");\n')


if __name__ == '__main__' and sys.argv[1:2] == ['--wrap']:
    wrap(sys.argv[2])
    sys.exit()

import math, numpy as np, trimesh
from manifold3d import CrossSection, Manifold
from model import P, place

SKIP = ('switch', 'striker', 'Striker')          # limit switches are not fitted on the built machine


def loop2d(L):
    if L[0] == 'c':
        _, x, y, r = L
        n = max(24, int(r * 8))
        return [(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    return [tuple(p) for p in L]


def area(loops):                                  # every loop filled on its own, then joined (as check.py's raster does)
    cs = CrossSection()
    for L in loops:
        cs = cs + CrossSection.even_odd([loop2d(L)])
    return cs


def solid(ops):
    out = None
    for kind, plane, outer, holes, a, b, _ in ops:
        m = Manifold.extrude(area(outer) - area(holes), b - a).translate((0, 0, a))
        if plane == 'X':                          # sketch (u, v) = (y, z), extruded along x
            m = m.transform([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0]])
        out = m if out is None else (out + m if kind == 'add' else out - m)
    return out


def colour(name):                                 # same scheme as render.py
    C = {'Base plate': (120, 126, 134), 'Turntable': (196, 58, 66), 'Lift tower': (150, 156, 164), 'Lift column': (226, 146, 52),
         'Arm plate': (44, 104, 178), 'Arm centre strip': (44, 104, 178), 'Arm side strip': (44, 104, 178), 'Arm cover': (120, 170, 220),
         'Rack': (226, 146, 52), 'Test PCB': (34, 130, 76), 'Probe cap': (225, 90, 60)}
    n = name.lower()
    if 'motor' in n or 'servo' in n:
        return (60, 64, 72)
    for k, v in C.items():
        if name.startswith(k):
            return v
    return (236, 184, 60) if 'gear' in n else (40, 160, 170) if 'clamp' in n else (175, 179, 186)


def linear(c):                                    # glTF colours are linear, render.py's are sRGB
    return [round(255 * (v / 255) ** 2.2) for v in c] + [255]


def main():
    cache, scene = {}, trimesh.Scene()
    Y_UP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]]) * np.array([1e-3] * 3 + [1])[:, None]   # mm, z-up -> m, y-up
    Y_UP[3, 3] = 1
    for name, (part, M) in place(swing=0, lift=5, r1=112, r2=84).items():
        if any(s in name for s in SKIP):
            continue
        if part not in cache:
            g = solid(P[part]['ops']).to_mesh()
            cache[part] = (np.asarray(g.vert_properties)[:, :3], np.asarray(g.tri_verts))
        v, f = cache[part]
        mesh = trimesh.Trimesh(v, f, process=False)
        mesh.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(baseColorFactor=linear(colour(name)), metallicFactor=0.0, roughnessFactor=0.55))
        scene.add_geometry(mesh, node_name=name, geom_name=part, transform=Y_UP @ M)
    out = sys.argv[1] if len(sys.argv) > 1 else 'twintips.glb'
    scene.export(out)
    wrap(out)
    print(out, len(scene.geometry), 'parts')


if __name__ == '__main__':
    main()
