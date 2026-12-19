"""PS10 simple tester, v4: probe racks are glued stacks of 3 mm laser-cut acrylic running in a closed acrylic channel (low friction, can be oiled, no flex); both probe tips on the arm centre line. Each part = list of ops (kind, plane, outer loops, hole loops, a, b, name) in its own local mm frame.
plane Z: loop = (x, y), extruded z a..b.  plane X: loop = (y, z), extruded x a..b.  A loop is a list of points or ('c', x, y, r)."""
import math
S = 100.0            # table centre to arm pivot
M = 1.5; PA = math.radians(20)
PINR = 18 * M / 2; TABR = 78 * M / 2; SWR = 60 * M / 2; LIFR = 20 * M / 2; GAP = .12
def rect(x0, y0, x1, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
def c(x, y, r): return ('c', x, y, r)
def add(p, o, h, a, b, n): return ('add', p, o, h, a, b, n)
def cut(p, o, a, b, n): return ('cut', p, o, [], a, b, n)
def inv(a): return math.tan(a) - a
def gear(n, rot=0, thin=.10, sector=None, inner=0):
    """Involute gear outline. thin = total backlash per tooth. sector=(deg0, deg1) gives a wedge."""
    r = n * M / 2; rb = r * math.cos(PA); ra = r + M; rf = r - 1.25 * M; half = math.pi / (2 * n) - thin / (2 * r) + inv(PA)
    def ang(q): return half - (inv(math.acos(rb / q)) if q > rb else 0)
    rs = [max(rb, rf) + (ra - max(rb, rf)) * t for t in (0, .35, .7, 1)]; pts = []
    for i in range(-(n // 2), n - n // 2) if sector else range(n):
        m = rot + 2 * math.pi * i / n; d = (math.degrees(m) + 180) % 360 - 180
        if sector and not (sector[0] <= (d - sector[0]) % 360 + sector[0] <= sector[1]): continue
        a0 = ang(rs[0]); prof = [(rf, -min(a0 * 1.05, math.pi / n * .92))] + [(q, -ang(q)) for q in rs] + [(q, ang(q)) for q in rs[::-1]] + [(rf, min(a0 * 1.05, math.pi / n * .92))]
        pts += [(q * math.cos(m + t), q * math.sin(m + t)) for q, t in prof]
    if sector: pts.append((0, 0))
    return pts
def rackteeth(x0, n, pitchy, base, s=1, thin=.10):
    """Rack outline along +x from x0, tooth centres at x0 + (i+.5)p, teeth towards s*y."""
    p = math.pi * M; w = p / 2 - thin; t = math.tan(PA); pts = [(x0, base)]
    for i in range(n):
        xc = x0 + (i + .5) * p
        for dx, h in ((-w / 2 - 1.25 * M * t, -1.25 * M), (-w / 2 + M * t, M), (w / 2 - M * t, M), (w / 2 + 1.25 * M * t, -1.25 * M)): pts.append((xc + dx, pitchy + h))
    pts.append((x0 + n * p, base)); return [(x, s * y) for x, y in pts]
def hexa(x, y, af): return [(x + af / math.sqrt(3) * math.cos(math.pi * k / 3), y + af / math.sqrt(3) * math.sin(math.pi * k / 3)) for k in range(6)]
def flats(x=0, y=0, r=2.6, f=3.15):      # 28BYJ-48 shaft hole: 5 mm round with two flats, long way along x
    a = math.asin(f / 2 / r); arc = [(r * math.cos(t), r * math.sin(t)) for t in [-a + 2 * a * k / 4 for k in range(5)]]
    return [(x + u, y + v) for u, v in arc] + [(x - u, y - v) for u, v in arc]
def strip(x0, y0, x1, y1, w):
    L = math.hypot(x1 - x0, y1 - y0); u, v = (x1 - x0) / L * w / 2, (y1 - y0) / L * w / 2
    return [(x0 - u + v, y0 - v - u), (x1 + u + v, y1 + v - u), (x1 + u - v, y1 + v + u), (x0 - u - v, y0 - v + u)]
# heights above the base top, mm
TZ = 22.2            # underside of the turntable. M3 x 25 screws through the base end at 22.0, so they are its supports
TM = 19.5            # table motor face, clamped between nuts on two M3 x 25 screws
COLH = 32.7; MPZ = .5 + COLH          # lift column height; underside of the swing motor plate
ARZ = MPZ + 3 + 3                     # underside of the arm plate: motor plate plus three M4 washers
LEG = [(52 * math.cos(math.radians(a)), 52 * math.sin(math.radians(a))) for a in (30, 150, 270)]
HUB = [(12.3 * math.cos(math.radians(a)), 12.3 * math.sin(math.radians(a))) for a in (90, 210, 330)]
TY = TABR + PINR + GAP; TMH = [(17.5, TY - 8), (-17.5, TY - 8)]
TOWH = [(-15.8, -7), (15.8, -7), (-15.8, 7), (10.1, 34), (10.1, 62)]       # lift tower to base
PCBC = (194.0, -18.0); PCBH = [(PCBC[0] + a * 29, PCBC[1] + b * 38) for a in (-1, 1) for b in (-1, 1)]
TIPY = 0.0                                   # both probe tips sit on the arm centre line
R0 = (93.055 + 4 * math.pi * M, 93.055 - 2 * math.pi * M); RMIN, RMAX = 62.0, 138.0 # tip distances drawn in the assembly; travel
COVZ = 12.5                                  # underside of the arm cover: side strip + two spacer layers (12.0) + one 0.5 mm M3 washer per post, so the 9 mm racks have 0.5 mm running play
A_Y, PIN_X = 14.3, -25.0; RP = 3.5; PINY = A_Y + RP + PINR + GAP; MOTY = PINY - 8
RAILC = -10.5; POST = [(RAILC + a * 39.5, b * 29.5) for a in (-1, 1) for b in (1, -1)]
CTOP = [(a * 6.2, b * 6.2) for a in (-1, 1) for b in (-1, 1)]               # motor plate to column
SM = PINR + SWR + GAP                        # pivot to swing motor shaft
LZ, LP, SVX = 17.5, 12.0, 14.2; LY = LP + LIFR + GAP      # lift gear centre height, rack pitch line, servo flange face
P = {}
# ---- laser cut, all 3 mm
P['Base plate'] = dict(how='Laser 3 mm', ops=[add('Z', [rect(-68, -90, 150, 90)], [c(0, 0, 7)] + [c(x, y, 1.65) for x, y in LEG + HUB + TMH] + [c(S + x, y, 1.65) for x, y in TOWH], 0, 3, 'Plate')])
P['Turntable'] = dict(how='Laser 3 mm', ops=[add('Z', [gear(78, math.pi / 2)], [c(0, 0, 2.15)] + [rect(22, -1.7, 44, 1.7), rect(-44, -1.7, -22, 1.7), rect(-1.7, 22, 1.7, 44), rect(-1.7, -44, 1.7, -22)], 0, 3, 'Gear plate')])
P['Arm plate'] = dict(how='Laser 3 mm', ops=[add('Z', [rect(-55.5, -34.5, 34.5, 34.5)], [], 0, 3, 'Floor'), add('Z', [gear(60, math.radians(-90), sector=(-128, -52))], [], 0, 3, 'Swing gear'),
    cut('Z', [c(0, 0, 2.15)] + [c(x, y, 1.65) for x, y in POST], 0, 3, 'Pivot and screw holes')])
P['Arm centre strip'] = dict(how='Laser 3 mm', ops=[add('Z', [rect(-55.5, -7.1, 34.5, 7.1)], [c(0, 0, 2.15)], 0, 3, 'Strip')])
P['Arm side strip'] = dict(how='Laser 3 mm', qty=2, ops=[add('Z', [[(-45, 19.8), (45, 19.8), (45, 34.5), (34, 34.5), (34, 27), (-34, 27), (-34, 34.5), (-45, 34.5)]], [c(a * 39.5, 29.5, 1.65) for a in (-1, 1)], 0, 3, 'Strip')])
P['Arm cover'] = dict(how='Laser 3 mm', ops=[add('Z', [rect(-56, -40, 36, 40)], [c(x, y, 1.65) for x, y in POST] + [c(PIN_X, s * PINY, 5) for s in (1, -1)] + [c(PIN_X + d, s * MOTY, 1.65) for s in (1, -1) for d in (-17.5, 17.5)] + [c(0, 0, 6)], 0, 3, 'Cover')])
P['Swing motor plate'] = dict(how='Laser 3 mm', ops=[add('Z', [[(-23, -84), (-9.5, -84), (-9.5, -66), (-14, -58), (14, -58), (9.5, -66), (9.5, -84), (23, -84), (23, -44), (10, -30), (10, 10), (-10, 10), (-10, -30), (-23, -44)]], [], 0, 3, 'Plate'),
    cut('Z', [c(0, -SM - 8, 14.4)], 0, 3, 'Motor hole'), cut('Z', [c(0, 0, 2.15)] + [c(x, y, 1.65) for x, y in CTOP + [(17.5, -SM - 8), (-17.5, -SM - 8)]], 0, 3, 'Screw holes')])
P['Probe cap'] = dict(how='Laser 3 mm', qty=2, ops=[add('Z', [[(-4.2, -3.6), (4.2, -3.6), (4.2, 3.6), (-4.2, 3.6), (-4.2, 1), (1, 1), (1, -1), (-4.2, -1)]], [], 0, 3, 'Cap with wire slot')])
# ---- 3D printed
P['Table hub'] = dict(how='3D print', ops=[add('Z', [c(0, 0, 15.8)], [], 0, 4, 'Flange'), add('Z', [c(0, 0, 8.6)], [], 0, TZ - 1, 'Hub'),
    cut('Z', [c(0, 0, 6)], 0, 7.5, 'Nut space'), cut('Z', [c(0, 0, 2.2)], 7, TZ - 1, 'Pivot hole'), cut('Z', [c(x, y, 1.35) for x, y in HUB], 0, 4, 'Base screw holes')])
P['Lift tower'] = dict(how='3D print', ops=[
    add('Z', [rect(-11.7, -11.7, 11.7, 11.7)], [], 0, 32, 'Guide'), add('Z', [rect(-20, -11.7, 20, -2.5), rect(-20, 2.5, 0, 11.7)], [], 0, 4, 'Feet'),
    add('Z', [rect(11.7, -11.7, SVX, 9.2)], [], 0, 32, 'Side wall'),     # thickens the guide's +x wall to the servo frame's outer face, so tower and frame are one flush block
    # servo bracket = closed frame round the servo: posts as tall as the guide, foot 6.5 mm (1 mm under the servo), top beam 1 mm over it
    add('Z', [rect(6, 9.2, SVX, 16.6)], [], 0, 32, 'Servo post near'), add('Z', [rect(6, 9.2, SVX, 66)], [], 0, 6.5, 'Servo foot'), add('Z', [rect(6, 58, SVX, 66)], [], 0, 32, 'Servo post far'),
    add('Z', [rect(6, 9.2, SVX, 66)], [], 28.5, 32, 'Servo top beam'),       # before the cuts, so it can't cap the base screw holes
    cut('Z', [rect(-9.2, -9.2, 9.2, 9.2)], 0, 32, 'Column hole'), cut('Z', [rect(-5.4, 9, 6, 12)], 0, 32, 'Gear slot'),     # x -5.4..6, as edited in Onshape: the old -4.6..5.2 left 0.8 mm fins, one half-covering the near servo screw holes
    cut('X', [c(LY + d, z, 1.75) for d in (-14.6, 34.9) for z in (LZ - 5, LZ + 5)], 6, SVX, 'Servo screw holes'),
    cut('Z', [c(x, y, 1.35) for x, y in TOWH[:4]], 0, 32, 'Base screw holes'),     # right through: (10.1, 34) used to stop 4 mm in
    cut('Z', [c(*TOWH[4], 1.35)], 0, 8, 'Far post base hole')])     # 8 deep only: any deeper runs through the far servo screw holes (bottom at z 10.75)
NL = 6
P['Lift column'] = dict(how='3D print', flip=True, ops=[            # local z0 = 0.5 mm above the base
    add('Z', [rect(-9, -9, 9, 9)], [], 0, COLH, 'Column'), add('X', [[(v, u) for u, v in rackteeth(0, NL, LP, 8)]], [], -4, 4.6, 'Lift teeth'),
    cut('Z', [hexa(0, 0, 7.4)], 0, 22, 'Bolt head pocket'), cut('Z', [c(0, 0, 2.2)], 21.5, COLH, 'Pivot hole'), cut('Z', [c(x, y, 1.35) for x, y in CTOP], COLH - 6, COLH, 'Motor plate screw holes')])
NT, TX0, RL = 21, 28.0, 165.0                # rack teeth from 28 mm behind the tip; racks lengthened from 142 so at full reach 82 mm stays inside the channel (was 60)
NOSE_Y = -(A_Y - TIPY)                       # probe axis, rack local y
def rack_outline():                          # local: probe tip axis at x=0, rack centre line y=0, teeth towards +y; the other rack uses the same parts turned over
    t = rackteeth(TX0, NT, RP, 1)
    return [(-4.2, NOSE_Y - 3.6), (4.2, NOSE_Y - 3.6), (4.2, -7), (RL, -7), (RL, 1)] + t[::-1] + [(-4.2, 1)]
PIN_SQ = rect(-1.4, NOSE_Y - 1.4, 1.4, NOSE_Y + 1.4); SPRING = c(0, NOSE_Y, 2.7)
P['Rack layer'] = dict(how='Laser 3 mm', qty=6, ops=[add('Z', [rack_outline()], [PIN_SQ], 0, 3, 'Rack layer, square probe hole')])       # three identical layers per rack
P['Probe nose layer'] = dict(how='Laser 3 mm', qty=4, ops=[add('Z', [rect(-4.2, NOSE_Y - 3.6, 4.2, -5)], [SPRING], 0, 3, 'Nose layer, spring hole')])   # layers 4 and 5
P['Cover spacer'] = dict(how='Laser 3 mm', qty=8, ops=[add('Z', [rect(-5, -5, 5, 5)], [c(0, 0, 1.65)], 0, 3, 'Spacer')])             # two on each cover screw, on top of the side strip
RACK_LAYERS = (('layer 1', 'Rack layer'), ('layer 2', 'Rack layer'), ('layer 3', 'Rack layer'), ('nose 1', 'Probe nose layer'), ('nose 2', 'Probe nose layer'))
RZ0, GZ, CAPZ = 3.1, 6.3, 3.1 + 15           # rack underside (0.1 above the floor), rack gear underside, probe cap underside; arm frame
P['Motor gear'] = dict(how='3D print', qty=4, ops=[add('Z', [gear(18, thin=.16)], [flats()], 0, 6, 'Gear 18T')])
P['Lift gear'] = dict(how='3D print', ops=[add('Z', [gear(20, thin=.16)], [c(0, 0, 3.6)], 0, 6.6, 'Gear 20T'), cut('Z', [c(0, 0, 10.3)], 4, 6.6, 'Servo horn pocket'), cut('Z', [c(7 * math.cos(a * math.pi / 2), 7 * math.sin(a * math.pi / 2), 1) for a in range(4)], 0, 4, 'Horn screw holes')])
P['PCB clamp'] = dict(how='3D print', qty=4, ops=[add('Z', [rect(-7, -5, 6, 5)], [], 0, 5, 'Ledge'), add('Z', [rect(-4, -5, 6, 5)], [], 5, 8, 'Stop'), cut('Z', [c(0, 0, 1.7)], 0, 8, 'Screw hole')])
# --- bought parts, for reference only
P['REF stepper 28BYJ-48'] = dict(how='Buy', qty=4, ops=[add('Z', [c(0, -8, 14)], [], -19, 0, 'Body'), add('Z', [rect(-21, -11.5, 21, -4.5)], [c(-17.5, -8, 2.1), c(17.5, -8, 2.1)], -.8, 0, 'Ears'), add('Z', [rect(-8.5, -25, 8.5, -8)], [], -18, -1.5, 'Wire box'), add('Z', [c(0, 0, 4.5)], [], -.5, 1.5, 'Boss'), add('Z', [flats(r=2.5, f=3.0)], [], 0, 10, 'Shaft')])
P['REF servo MG995'] = dict(how='Buy', ops=[add('Z', [rect(-10, -30.5, 10, 10.2)], [], -30, 7, 'Body'), add('Z', [rect(-10, -37.3, 10, 17.1)], [c(a, y, 2.2) for a in (-5, 5) for y in (-34.9, 14.6)], -2.5, 0, 'Flange'), add('Z', [c(0, 0, 3)], [], 6, 13, 'Shaft'), add('Z', [c(0, 0, 10)], [], 10.5, 13, 'Horn')])
P['REF test PCB 70 x 60'] = dict(how='Reference', ops=[add('Z', [rect(-35, -30, 35, 30)], [], 0, 1.6, 'Board')])
P['REF M4 x 30 bolt'] = dict(how='Buy', qty=2, ops=[add('Z', [hexa(0, 0, 7)], [], 0, 2.8, 'Head'), add('Z', [c(0, 0, 1.95)], [], -30, 0, 'Thread')])
P['REF M3 x 25 screw'] = dict(how='Buy', qty=10, ops=[add('Z', [c(0, 0, 2.8)], [], -2.4, 0, 'Head'), add('Z', [c(0, 0, 1.45)], [], 0, 25, 'Thread')])
P['REF M3 nut'] = dict(how='Buy', ops=[add('Z', [hexa(0, 0, 5.5)], [c(0, 0, 1.5)], 0, 2.4, 'Nut')])
P['REF M3 washer'] = dict(how='Buy', qty=2, ops=[add('Z', [c(0, 0, 3.5)], [c(0, 0, 1.6)], 0, 0.5, 'Washer')])
# limit switch KW11-3Z (store GEIN006), lying flat: body 20 x 10 x 6.4, lever along the +y edge (hinge at x 18, free end 3.5 mm past x 0), pins out of the -y edge.
# Stuck on with thin double-sided tape: nothing is printed or drilled for it.
SW_LEVER = [(18.0, 10.0), (18.0, 10.5), (-3.5, 12.7), (-3.5, 12.2)]
P['REF limit switch KW11-3Z'] = dict(how='Buy', qty=2, ops=[add('Z', [rect(0, 0, 20, 10)], [c(5.25, 2.6, 1.15), c(14.75, 2.6, 1.15)], 0, 6.4, 'Body'),
    add('Z', [SW_LEVER], [], 1.2, 5.2, 'Lever'), add('Z', [rect(x - 1.6, -4, x + 1.6, 0) for x in (1.8, 10.0, 18.2)], [], 2.95, 3.45, 'Pins COM NC NO')])
# ---------- placement: 4x4 matrices in world mm, base top z = 0
import numpy as np
def T(x=0, y=0, z=0): m = np.eye(4); m[:3, 3] = x, y, z; return m
def Rz(d): a = math.radians(d); m = np.eye(4); m[:2, :2] = [[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]; return m
FX = np.diag([1., -1, -1, 1])                                    # turn upside down about x
Yx = np.array([[0, 0, -1, 0], [1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 0, 1.]])   # local z -> world -x, local x -> +y, local y -> -z
def place(table=0, lift=0, swing=0, r1=R0[0], r2=R0[1]):
    """lift 0..10 mm, swing +-25 deg, r1/r2 = probe tip distance from the pivot, 62..138, at least 8.6 mm apart"""
    q = {}; tb = Rz(table); cl = T(S, 0, .5 + lift); ar = T(S, 0, ARZ + lift) @ Rz(swing)
    q['Base plate'] = ('Base plate', T(0, 0, -3)); q['Table hub'] = ('Table hub', T()); q['Lift tower'] = ('Lift tower', T(S))
    for k, (x, y) in enumerate(LEG): q[f'Table support {k+1}'] = ('REF M3 x 25 screw', T(x, y, -3))
    for k, (x, y) in enumerate(TMH): q[f'Table motor screw {k+1}'] = ('REF M3 x 25 screw', T(x, y, -3))
    q['Turntable'] = ('Turntable', T(0, 0, TZ) @ tb); q['Table bolt'] = ('REF M4 x 30 bolt', T(0, 0, TZ + 4)); q['Swing bolt'] = ('REF M4 x 30 bolt', T(S, 0, 22.5 + lift) @ FX)
    q['Table motor'] = ('REF stepper 28BYJ-48', T(0, TY, TM)); q['Table gear'] = ('Motor gear', T(0, TY, TM + 1.6) @ Rz((-near(table, 78) * 78 / 18) % 20))
    q['Lift column'] = ('Lift column', cl); q['Swing motor plate'] = ('Swing motor plate', T(S, 0, MPZ + lift)); q['Lift servo'] = ('REF servo MG995', T(S + SVX, LY, LZ) @ SV)
    q['Lift gear'] = ('Lift gear', T(S + SVX - 17.2, LY, LZ) @ LGF @ Rz(lift_phase(lift)))
    q['Swing motor'] = ('REF stepper 28BYJ-48', T(S, -SM, MPZ + 3.8 + lift)); q['Swing gear'] = ('Motor gear', T(S, -SM, MPZ + 5.4 + lift) @ Rz((-near(swing, 60) * 60 / 18) % 20))
    q['Arm plate'] = ('Arm plate', ar); q['Arm centre strip'] = ('Arm centre strip', ar @ T(0, 0, 3)); q['Arm side strip 1'] = ('Arm side strip', ar @ T(RAILC, 0, 3)); q['Arm side strip 2'] = ('Arm side strip', ar @ T(RAILC, 0, 3) @ Rz(180))
    q['Arm cover'] = ('Arm cover', ar @ T(0, 0, COVZ))
    for k, (x, y) in enumerate(POST): q[f'Cover screw {k+1}'] = ('REF M3 x 25 screw', ar @ T(x, y))
    for k, (x, y) in enumerate(POST):
        for L in (1, 2): q[f'Cover spacer {k+1}.{L}'] = ('Cover spacer', ar @ T(x, y, 3 + 3 * L))
    for nm, s, r in (('1', 1, r1), ('2', -1, r2)):
        for i, (ln, part) in enumerate(RACK_LAYERS): q[f'Rack {nm} {ln}'] = (part, ar @ T(-r, s * A_Y, RZ0 + 3 * i) if s > 0 else ar @ T(-r, -A_Y, RZ0 + 3 * i + 3) @ FX)
        q['Probe cap ' + nm] = ('Probe cap', ar @ T(-r, s * TIPY, CAPZ))
        # shaft down, body towards the arm centre
        q['Rack motor ' + nm] = ('REF stepper 28BYJ-48', ar @ T(PIN_X, s * PINY, COVZ + 3) @ (FX @ Rz(180) if s > 0 else FX))
        q['Rack gear ' + nm] = ('Motor gear', ar @ T(PIN_X, s * PINY, GZ) @ Rz(rack_phase(s, r)))
    for k, (a, d) in enumerate(((0, 39.1), (90, 34.1), (180, 39.1), (270, 34.1))): q[f'Clamp {k+1}'] = ('PCB clamp', T(0, 0, TZ + 3) @ tb @ Rz(a) @ T(d))
    q['Test PCB'] = ('REF test PCB 70 x 60', T(0, 0, TZ + 8) @ tb)
    # limit switches, taped on (0.2 mm tape). Table: on the base under the turntable, lever towards the centre; an extra M3 x 25
    # screw hanging from the inner end of the -x clamp slot is the striker. Swing: on the swing motor plate, the arm plate's corner presses it at -25 deg.
    q['Table switch'] = ('REF limit switch KW11-3Z', T(*TSW, TAPE) @ Rz(180))
    q['Table striker'] = ('REF M3 x 25 screw', T(0, 0, TZ + 3) @ tb @ T(-STRIKE_R, 0, 1.0) @ FX)
    for k in (1, 2): q[f'Striker washer {k}'] = ('REF M3 washer', T(0, 0, TZ + 3) @ tb @ T(-STRIKE_R, 0, 0.5 * (k - 1)))
    q['Striker nut'] = ('REF M3 nut', T(0, 0, TZ) @ tb @ T(-STRIKE_R, 0, -2.4))
    q['Swing switch'] = ('REF limit switch KW11-3Z', T(S + SSW[0], SSW[1], MPZ + 3 + TAPE + lift))
    return q
TAPE = 0.2                                   # thin double-sided tape under each switch
STRIKE_R = 24.0                              # striker screw, mm from the table centre (slot runs 22..44)
TSW = (-27.0, 11.0)                          # table switch: body x -47..-27, y 1..11; lever edge at y 1, faces -y (the striker comes from -y when homing clockwise)
SSW = (17.5, -57.0)                          # swing switch, from the arm pivot: body x 17.5..37.5, y -57..-47 (5.5 mm of it on the plate, the rest over its edge); the arm corner meets the lever at -22.5 deg
def near(a, n): w = 360 / n; return (a + w / 2) % w - w / 2            # offset of the closest tooth, degrees
# servo: local z (shaft) -> world -x, local y (long side, +y = short end) -> world -y
SV = np.array([[0, 0, -1, 0], [0, -1, 0, 0], [-1, 0, 0, 0], [0, 0, 0, 1.]])
LGF = np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1.]])     # local z -> +x (horn pocket faces servo), x -> y, y -> z
def lift_phase(l):          # rack tooth centres at local z (i+.5)p + .5 + l; gear axis at LZ; gear gap must face -y (local -x = 180 deg) at that height
    p = math.pi * M; zc = [(i + .5) * p + .5 + l - LZ for i in range(NL)]; d = min(zc, key=abs)      # nearest rack tooth, height above axis
    return 180 - math.degrees(d / LIFR) + 180 / 20
def rack_phase(s, r):       # tooth centres at arm x = -r + TX0 + (i+.5)p ; gear at PIN_X, rack lies towards -s*y
    p = math.pi * M; xc = min((-r + TX0 + (i + .5) * p - PIN_X for i in range(NT)), key=abs)
    return round(s * math.degrees(xc / PINR), 2) % 20
