"""Assembly mates at the starting pose: (name, type, parent, child, world frame, limits)."""
import numpy as np, math
from model import *
def F(x, y, z, m=None): f = T(x, y, z); return f @ m if m is not None else f
AX = np.array([[0, 0, 1, 0], [0, 1, 0, 0], [-1, 0, 0, 0], [0, 0, 0, 1.]])      # quarter turn about y: z axis along world +x
Q = place(); J = []
def j(n, t, a, b, f, lim=None): J.append((n, t, a, b, f, lim))
j('Hub to base', 'FASTENED', 'Base plate', 'Table hub', F(0, 0, 0)); j('Tower to base', 'FASTENED', 'Base plate', 'Lift tower', F(S, 0, 0))
for k, (x, y) in enumerate(LEG): j(f'Table support {k+1}', 'FASTENED', 'Base plate', f'Table support {k+1}', F(x, y, -3))
for k, (x, y) in enumerate(TMH): j(f'Table motor screw {k+1}', 'FASTENED', 'Base plate', f'Table motor screw {k+1}', F(x, y, -3))
j('TURNTABLE turns', 'REVOLUTE', 'Table hub', 'Turntable', F(0, 0, TZ)); j('Table bolt', 'FASTENED', 'Table hub', 'Table bolt', F(0, 0, TZ))
j('Table motor', 'FASTENED', 'Base plate', 'Table motor', F(0, TY, TM)); j('Table gear turns', 'REVOLUTE', 'Table motor', 'Table gear', F(0, TY, TM + 1.6))
j('LIFT slides', 'SLIDER', 'Lift tower', 'Lift column', F(S, 0, 0), (0, 10)); j('Servo to tower', 'FASTENED', 'Lift tower', 'Lift servo', F(S + SVX, LY, LZ, AX)); j('Lift gear turns', 'REVOLUTE', 'Lift servo', 'Lift gear', F(S + SVX, LY, LZ, AX))
j('Motor plate to column', 'FASTENED', 'Lift column', 'Swing motor plate', F(S, 0, MPZ))
j('SWING turns', 'REVOLUTE', 'Lift column', 'Arm plate', F(S, 0, ARZ), (-25, 25)); j('Swing bolt', 'FASTENED', 'Lift column', 'Swing bolt', F(S, 0, MPZ)); j('Swing motor', 'FASTENED', 'Swing motor plate', 'Swing motor', F(S, -SM, MPZ + 3)); j('Swing gear turns', 'REVOLUTE', 'Swing motor', 'Swing gear', F(S, -SM, MPZ + 5.4))
j('Centre strip to arm', 'FASTENED', 'Arm plate', 'Arm centre strip', F(S, 0, ARZ + 3)); j('Cover to arm', 'FASTENED', 'Arm plate', 'Arm cover', F(S, 0, ARZ + COVZ))
for k in (1, 2): j(f'Side strip {k} to arm', 'FASTENED', 'Arm plate', f'Arm side strip {k}', F(S + RAILC, 0, ARZ + 3))
for k, (x, y) in enumerate(POST):
    j(f'Cover screw {k+1}', 'FASTENED', 'Arm plate', f'Cover screw {k+1}', F(S + x, y, ARZ))
    for L in (1, 2): j(f'Cover spacer {k+1}.{L}', 'FASTENED', 'Arm plate', f'Cover spacer {k+1}.{L}', F(S + x, y, ARZ + 3 + 3 * L))
for n, s, r in (('1', 1, R0[0]), ('2', -1, R0[1])):
    x = S - r
    # the slide is carried by the probe cap: rack 2's layers are turned over, and a turned-over part can't hold a connector this builder can describe
    j(f'PROBE {n} slides', 'SLIDER', 'Arm plate', f'Probe cap {n}', F(x, s * TIPY, ARZ + CAPZ, AX), (round(r - RMAX, 3), round(r - RMIN, 3)))
    for i, (ln, _) in enumerate(RACK_LAYERS): j(f'Rack {n} {ln} glued', 'FASTENED', f'Probe cap {n}', f'Rack {n} {ln}', F(x, s * TIPY, ARZ + RZ0 + 3 * i))
    j(f'Rack motor {n}', 'FASTENED', 'Arm cover', f'Rack motor {n}', F(S + PIN_X, s * PINY, ARZ + COVZ + 3)); j(f'Rack gear {n} turns', 'REVOLUTE', f'Rack motor {n}', f'Rack gear {n}', F(S + PIN_X, s * PINY, ARZ + GZ))
for k, (a, d) in enumerate(((0, 39.1), (90, 34.1), (180, 39.1), (270, 34.1))): j(f'Clamp {k+1}', 'FASTENED', 'Turntable', f'Clamp {k+1}', F(d * math.cos(math.radians(a)), d * math.sin(math.radians(a)), TZ + 3))
j('Test PCB', 'FASTENED', 'Turntable', 'Test PCB', F(0, 0, TZ + 8))
# limit switches (taped) and the table's striker screw
j('Table switch taped', 'FASTENED', 'Base plate', 'Table switch', F(*TSW, TAPE))
j('Table striker', 'FASTENED', 'Turntable', 'Table striker', F(-STRIKE_R, 0, TZ + 4))
for k in (1, 2): j(f'Striker washer {k}', 'FASTENED', 'Turntable', f'Striker washer {k}', F(-STRIKE_R, 0, TZ + 3 + 0.5 * (k - 1)))
j('Striker nut', 'FASTENED', 'Turntable', 'Striker nut', F(-STRIKE_R, 0, TZ - 2.4))
j('Swing switch taped', 'FASTENED', 'Swing motor plate', 'Swing switch', F(S + SSW[0], SSW[1], MPZ + 3 + TAPE))
def local(inst, f): return np.linalg.inv(Q[inst][1]) @ f
assert {b for _, _, _, b, _, _ in J} | {'Base plate'} == set(Q), set(Q) ^ ({b for _, _, _, b, _, _ in J} | {'Base plate'})
if __name__ == '__main__': print(len(J), 'mates', len(Q), 'instances')
