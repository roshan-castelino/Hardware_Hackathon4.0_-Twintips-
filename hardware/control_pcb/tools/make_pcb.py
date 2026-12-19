"""Place parts, route with a two-layer grid A* router, pour ground, save. usage: make_pcb.py out.kicad_pcb"""
import sys, os, uuid, heapq, math, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew as K, numpy as np
from design import *
OUT = sys.argv[1]; FP = 'C:/Program Files/KiCad/10.0/share/kicad/footprints/'
uid = lambda s: str(uuid.uuid5(uuid.NAMESPACE_URL, 'ps10/' + s))
mm = K.FromMM; V = lambda x, y: K.VECTOR2I(mm(x), mm(y)); OX, OY = 50.0, 50.0      # board offset on the sheet
CLR, GRID, EDGE, VIA, DRILL = 0.31, 0.25, 0.5, 1.0, 0.5
KEEP = None
b = K.BOARD(); b.SetCopperLayerCount(2); nets = {}
for p in PARTS:
    for n in p['nets'].values():
        if n and n not in nets:
            nets[n] = K.NETINFO_ITEM(b, n); b.Add(nets[n])
import sexp
_c = {}
def sheet(full):
    lib, n = full.split(':')
    if lib not in _c: _c[lib] = {q[1]: q for q in sexp.kids(sexp.parse(open('C:/Program Files/KiCad/10.0/share/kicad/symbols/' + lib + '.kicad_sym', encoding='utf8').read()), 'symbol')}
    d = [q[2] for q in sexp.kids(_c[lib][n], 'property') if q[1] == 'Datasheet']; return d[0] if d else ''
pads = []                                                                            # (net, x, y, hw, hh, circle, ref)
for p in PARTS:
    lib, n = p['fp'].split(':'); f = K.FootprintLoad(FP + lib + '.pretty', n); assert f, p['fp']
    f.SetFPID(K.LIB_ID(lib, n)); f.SetReference(p['ref']); f.SetValue(p['val'])
    f.SetPath(K.KIID_PATH('/' + uid(p['ref'] + '/1'))); b.Add(f)
    f.GetField(K.FIELD_T_DATASHEET).SetText(sheet(p['sym'])); x, y, r = p['pcb']; f.SetPosition(V(x + OX, y + OY)); f.SetOrientationDegrees(r)
    for a in f.Pads():
        net = p['nets'].get(a.GetNumber())
        if net: a.SetNet(nets[net])
        elif a.GetNumber() and p['nets']:
            u = f"unconnected-({p['ref']}-Pin_{a.GetNumber()}-Pad{a.GetNumber()})"; ni = K.NETINFO_ITEM(b, u); b.Add(ni); a.SetNet(ni)
        bb = a.GetBoundingBox(); c = bb.GetCenter()
        pads.append((net, K.ToMM(c.x) - OX, K.ToMM(c.y) - OY, K.ToMM(bb.GetWidth()) / 2, K.ToMM(bb.GetHeight()) / 2,
                     a.GetShape() == K.PAD_SHAPE_CIRCLE, p['ref'] + '.' + a.GetNumber(), a.GetPosition()))
NX, NY = int(W / GRID) + 1, int(H / GRID) + 1
gx, gy = np.meshgrid(np.arange(NX) * GRID, np.arange(NY) * GRID, indexing='ij')
def mark(m, x0, y0, x1, y1, r):                                                      # capsule
    i0, i1 = max(0, int((min(x0, x1) - r) / GRID)), min(NX, int((max(x0, x1) + r) / GRID) + 2)
    j0, j1 = max(0, int((min(y0, y1) - r) / GRID)), min(NY, int((max(y0, y1) + r) / GRID) + 2)
    X, Y = gx[i0:i1, j0:j1], gy[i0:i1, j0:j1]; dx, dy = x1 - x0, y1 - y0; L = dx * dx + dy * dy
    t = np.clip(((X - x0) * dx + (Y - y0) * dy) / L, 0, 1) if L else 0
    m[i0:i1, j0:j1] |= (X - x0 - t * dx) ** 2 + (Y - y0 - t * dy) ** 2 < r * r - 1e-9
def markrect(m, x, y, hw, hh, r):
    d = np.hypot(np.maximum(abs(gx - x) - hw, 0), np.maximum(abs(gy - y) - hh, 0)); m |= d < r - 1e-9
def blocked(net, half, segs, vias):
    m = np.zeros((2, NX, NY), bool); e = EDGE + half
    m[:, (gx[:, 0] < e) | (gx[:, 0] > W - e), :] = True; m[:, :, (gy[0] < e) | (gy[0] > H - e)] = True
    for n, x, y, hw, hh, circ, *_ in pads:
        if n == net and n: continue
        if circ: mark(m[0], x, y, x, y, hw + CLR + half)
        else: markrect(m[0], x, y, hw, hh, CLR + half)
    for x, y in [p['pcb'][:2] for p in PARTS if p['ref'][0] == 'H']: mark(m[0], x, y, x, y, 3.4 + half)   # screw heads
    m[1] |= m[0]
    for n, l, x0, y0, x1, y1, w in segs:
        if n != net: mark(m[l], x0, y0, x1, y1, w / 2 + CLR + half)
    for n, x, y in vias:
        if n != net:
            for l in (0, 1): mark(m[l], x, y, x, y, VIA / 2 + CLR + half)
    return m
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
BACK = 1.35                                                                          # bottom costs more: keep it mostly ground
def astar(starts, goals, blk, vblk):
    gs = set(goals); ax = np.array([g[1] for g in gs]); ay = np.array([g[2] for g in gs]); x0, x1, y0, y1 = ax.min(), ax.max(), ay.min(), ay.max()
    def h(i, j):
        dx, dy = max(x0 - i, 0, i - x1), max(y0 - j, 0, j - y1); return max(dx, dy) + .414 * min(dx, dy)
    best, par, q = {}, {}, []
    for s in starts:
        best[(s, -1)] = 0; heapq.heappush(q, (h(s[1], s[2]), 0, s, -1))
    while q:
        _, c, s, d = heapq.heappop(q)
        if best.get((s, d), 1e9) < c: continue
        if s in gs:
            path = [s]; k = (s, d)
            while k in par: k = par[k]; path.append(k[0])
            return path[::-1]
        l, i, j = s; cand = []
        for nd, (dx, dy) in enumerate(DIRS):
            a, e = i + dx, j + dy
            if blk[l, a, e]: continue
            turn = 0 if d < 0 else min((nd - d) % 8, (d - nd) % 8)
            if turn > 2: continue
            cand.append(((l, a, e), nd, (1.414 if dx and dy else 1) * (BACK if l else 1) + turn * 1.0))
        if not vblk[i, j] and not blk[1 - l, i, j]: cand.append(((1 - l, i, j), -1, 14))
        for ns, nd, dc in cand:
            nc = c + dc
            if nc < best.get((ns, nd), 1e9):
                best[(ns, nd)] = nc; par[(ns, nd)] = (s, d); heapq.heappush(q, (nc + h(ns[1], ns[2]), nc, ns, nd))
    return None
def padnodes(p):
    _, x, y, hw, hh, *_ = p; r = max(min(hw, hh) * .5, .2); o = []
    for i in range(int((x - r) / GRID), int((x + r) / GRID) + 2):
        for j in range(int((y - r) / GRID), int((y + r) / GRID) + 2):
            if math.hypot(i * GRID - x, j * GRID - y) <= r: o += [(0, i, j), (1, i, j)]
    return o
def route_net(net, segs, vias):
    mine = [p for p in pads if p[0] == net]; w0 = WIDTH.get(net, .4)
    left = mine[1:]; tree = set(padnodes(mine[0])); node2pad = {}
    for p in mine:
        for n in padnodes(p): node2pad[n] = p
    vb = blocked(net, VIA / 2, segs, vias).any(0)
    for p in mine: mark(vb, p[1], p[2], p[1], p[2], max(p[3], p[4]) + .3)             # no vias inside pads
    maps = {}
    while left:
        path = None
        for w in [w0] + [x for x in (1.5, 1.0, .8, .6, .4) if x < w0]:
            if w < min(w0, 1.0 if w0 >= 1.5 else .4): break
            if w not in maps: maps[w] = blocked(net, w / 2, segs, vias)
            path = astar([t for t in tree if not maps[w][t]], [n for p in left for n in padnodes(p)], maps[w], vb)
            if path: break
        if not path: return False
        hit = node2pad[path[-1]]; left.remove(hit); tree |= set(path) | set(padnodes(hit))
        pts = [(l, i * GRID, j * GRID) for l, i, j in path]
        for k in (0, -1):                                                            # finish exactly on the pad centre
            p = node2pad.get(path[k])
            if p and math.hypot(pts[k][1] - p[1], pts[k][2] - p[2]) > 1e-3: segs.append((net, pts[k][0], pts[k][1], pts[k][2], p[1], p[2], w))
        a = pts[0]
        for k in range(1, len(pts)):
            if pts[k][0] != pts[k - 1][0]:
                if a != pts[k - 1]: segs.append((net, a[0], a[1], a[2], pts[k - 1][1], pts[k - 1][2], w))
                vias.append((net, pts[k][1], pts[k][2])); a = pts[k]
            elif k == len(pts) - 1 or pts[k + 1][0] == pts[k][0] and (round(pts[k + 1][1] - pts[k][1], 3), round(pts[k + 1][2] - pts[k][2], 3)) != (round(pts[k][1] - pts[k - 1][1], 3), round(pts[k][2] - pts[k - 1][2], 3)):
                segs.append((net, a[0], a[1], a[2], pts[k][1], pts[k][2], w)); a = pts[k]
    return True
def span(n):
    q = [p for p in pads if p[0] == n]; return max(p[1] for p in q) - min(p[1] for p in q) + max(p[2] for p in q) - min(p[2] for p in q)
first = ['+5V', 'SENSE', 'PROBE_A']
rest = sorted((n for n in nets if n not in first and n not in ('GND', '+3V3')), key=span)
order = first + rest + ['+3V3']; t0 = time.time()
import hashlib, faulthandler; faulthandler.enable()
KEY = hashlib.md5(repr(('r2', [(p['ref'], p['fp'], p['nets'], p['pcb']) for p in PARTS], WIDTH, CLR, GRID, EDGE, VIA, KEEP, order)).encode()).hexdigest(); RC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'route.json')
cached = json.load(open(RC)) if os.path.exists(RC) else {}
have = cached.get('key') == KEY
if have: segs, vias, bad = cached['segs'], cached['vias'], cached['failed']
for attempt in range(0 if have else 14):
    segs, vias, bad = [], [], []
    for n in order:
        s, v = list(segs), list(vias)
        if route_net(n, s, v): segs, vias = s, v
        else: bad.append(n)
    print(f'attempt {attempt}: {len(segs)} tracks, {len(vias)} vias, failed {bad} ({time.time() - t0:.0f}s)', flush=True)
    if not bad: break
    for n in bad:                                                                    # failed nets go earlier next time
        i = order.index(n); order.remove(n); order.insert(max(0, i // 2), n)
json.dump({'key': KEY, 'segs': segs, 'vias': vias, 'failed': bad}, open(RC, 'w'))
for n, l, x0, y0, x1, y1, w in segs:
    t = K.PCB_TRACK(b); t.SetStart(V(x0 + OX, y0 + OY)); t.SetEnd(V(x1 + OX, y1 + OY)); t.SetWidth(mm(w)); t.SetLayer(K.B_Cu if l else K.F_Cu); t.SetNet(nets[n]); b.Add(t)
# ground stitching vias wherever both layers are free
gb = blocked('GND', VIA / 2 + .1, segs, vias).any(0)
for p in pads: mark(gb, p[1], p[2], p[1], p[2], max(p[3], p[4]) + .8)
st = []
for x in np.arange(3, W - 2, 8):
    for y in np.arange(3, H - 2, 8):
        c = [(math.hypot(dx, dy), x + dx, y + dy) for dx in np.arange(-3, 3.1, .5) for dy in np.arange(-3, 3.1, .5) if 0 < x + dx < W and 0 < y + dy < H and not gb[int(round((x + dx) / GRID)), int(round((y + dy) / GRID))]]
        if c: st.append(('GND', *[round(round(float(v) / GRID) * GRID, 3) for v in min(c)[1:]]))
for n, x, y in vias + st:
    v = K.PCB_VIA(b); v.SetPosition(V(x + OX, y + OY)); v.SetDrill(mm(DRILL)); v.SetWidth(mm(VIA)); v.SetNet(nets[n]); b.Add(v)
def poly(z, x0, y0, x1, y1):
    o = z.Outline(); o.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)): o.Append(mm(x + OX), mm(y + OY))
for l in (K.F_Cu, K.B_Cu):
    z = K.ZONE(b); z.SetLayer(l); z.SetNet(nets['GND']); poly(z, .5, .5, W - .5, H - .5); z.SetLocalClearance(mm(.3)); z.SetMinThickness(mm(.3))
    z.SetThermalReliefGap(mm(.4)); z.SetThermalReliefSpokeWidth(mm(.8)); z.SetPadConnection(K.ZONE_CONNECTION_THERMAL); z.SetIslandRemovalMode(K.ISLAND_REMOVAL_MODE_ALWAYS); b.Add(z)
r = K.PCB_SHAPE(b, K.SHAPE_T_RECT); r.SetStart(V(OX, OY)); r.SetEnd(V(OX + W, OY + H)); r.SetLayer(K.Edge_Cuts); r.SetWidth(mm(.1)); b.Add(r)
def text(s, x, y, size=1.0, rot=0, just=0, layer=K.F_SilkS):
    t = K.PCB_TEXT(b); t.SetText(s); t.SetPosition(V(x + OX, y + OY)); t.SetTextSize(K.VECTOR2I(mm(size), mm(size))); t.SetTextThickness(mm(.15 * max(size, .9))); t.SetTextAngleDegrees(rot); t.SetLayer(layer)
    if layer == K.B_SilkS: t.SetMirrored(True)
    t.SetHorizJustify({0: K.GR_TEXT_H_ALIGN_CENTER, 1: K.GR_TEXT_H_ALIGN_LEFT, 2: K.GR_TEXT_H_ALIGN_RIGHT}[just]); b.Add(t)
if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'silk.py')):
    import silk; silk.apply(b, text, K, mm, V, OX, OY)
pro = OUT.replace('.kicad_pcb', '.kicad_pro'); rules = dict(min_clearance=.2, min_track_width=.3, min_via_diameter=.8, min_through_hole_diameter=.3, min_copper_edge_clearance=.4, min_via_annular_width=.15, min_hole_to_hole=.25, min_hole_clearance=.25, min_resolved_spokes=1)
cls = dict(name='Default', clearance=.25, track_width=.4, via_diameter=VIA, via_drill=DRILL, microvia_diameter=.3, microvia_drill=.1, diff_pair_gap=.25, diff_pair_width=.2, diff_pair_via_gap=.25, bus_width=12, wire_width=6, line_style=0, pcb_color='rgba(0, 0, 0, 0.000)', schematic_color='rgba(0, 0, 0, 0.000)', priority=2147483647)
json.dump({'board': {'design_settings': {'rules': rules}}, 'meta': {'filename': os.path.basename(pro), 'version': 3}, 'net_settings': {'classes': [cls], 'meta': {'version': 4}}}, open(pro, 'w'), indent=2)
K.SaveBoard(OUT, b)
json.dump({'board': {'design_settings': {'rules': rules}}, 'meta': {'filename': os.path.basename(pro), 'version': 3}, 'net_settings': {'classes': [cls], 'meta': {'version': 4}}}, open(pro, 'w'), indent=2)
print('stitch vias', len(st))
