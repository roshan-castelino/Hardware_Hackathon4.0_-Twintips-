"""Outline drawings of the laser-cut acrylic parts for the web page (clear acrylic barely shows in the photos).
Needs: pip install manifold3d
python export_shapes.py [out folder]"""
import sys, os
from manifold3d import CrossSection
from model import P
from export_glb import area

GROUPS = {                                          # photo list item -> parts drawn side by side
    'base-plate': ['Base plate'],
    'turntable': ['Turntable'],
    'racks-and-strips': ['Rack layer', 'Probe nose layer', 'Arm centre strip', 'Arm side strip'],
    'swing-gear-plate': ['Arm plate'],
    'motor-plate': ['Swing motor plate'],
    'small-parts': ['Probe cap', 'Cover spacer', 'Arm cover'],
}
GAP = 8                                             # mm between parts


def outline(part):
    cs = None
    for kind, plane, outer, holes, a, b, _ in P[part]['ops']:
        s = area(outer) - area(holes)
        cs = s if cs is None else (cs + s if kind == 'add' else cs - s)
    return cs.to_polygons()


def svg(parts):
    """Parts in a row, or stacked when that keeps the drawing closer to the inset's 3:2 shape (long strips)."""
    shapes = []
    for p in parts:
        loops = outline(p)
        xs = [v[0] for L in loops for v in L]; ys = [v[1] for L in loops for v in L]
        shapes.append(([[(x - min(xs), y - min(ys)) for x, y in L] for L in loops], max(xs) - min(xs), max(ys) - min(ys)))
    row = (sum(s[1] for s in shapes) + GAP * (len(shapes) - 1), max(s[2] for s in shapes))
    col = (max(s[1] for s in shapes), sum(s[2] for s in shapes) + GAP * (len(shapes) - 1))
    stack = abs(col[0] / col[1] - 1.5) < abs(row[0] / row[1] - 1.5) if len(shapes) > 1 else False
    W, H = col if stack else row
    path, at = '', 0.0
    for loops, w, h in shapes:                      # centred across the row/column; svg y points down, so flip
        ox, oy = ((W - w) / 2, at) if stack else (at, (H - h) / 2)
        for L in loops:
            path += 'M' + 'L'.join(f'{x + ox:.2f} {H - (y + oy):.2f}' for x, y in L) + 'Z'
        at += (h if stack else w) + GAP
    pad = max(W, H) * .03
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-pad:.1f} {-pad:.1f} {W + 2 * pad:.1f} {H + 2 * pad:.1f}">'
            f'<path d="{path}" fill="#1a6b5a" fill-opacity=".16" fill-rule="evenodd" stroke="#1a6b5a" stroke-width="{max(W, H) / 260:.2f}" '
            f'stroke-linejoin="round"/></svg>\n')


out = sys.argv[1] if len(sys.argv) > 1 else 'shapes'
os.makedirs(out, exist_ok=True)
for name, parts in GROUPS.items():
    open(os.path.join(out, name + '.svg'), 'w').write(svg(parts))
    print(name, parts)
