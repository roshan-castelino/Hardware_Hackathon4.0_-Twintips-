"""PS10 tester, PC side.

  python host.py board  gerbers.zip [board.ipc]           board size from the Gerber outline, how to clamp it, reach
  python host.py pairs  board.ipc  pairs.csv --gerbers gerbers.zip     netlist (IPC-D-356 from KiCad, or the .kicad_pcb)
                                                          -> pad pairs to test, coordinates from the board outline's centre
  python host.py plan   pairs.csv  ordered.csv            order the pairs for the shortest machine time
  python host.py run    ordered.csv results.csv --port COM5 [--log touches.csv --label-from-expect]
  python host.py collect touches.csv --port COM5 --label BAD_CONTACT --n 40      training data at the current spot
  python host.py cmd    "STATUS" --port COM5              send one command

KiCad: File > Fabrication Outputs > IPC-D-356 Netlist File (or kicad-cli pcb export ipcd356).
Coordinates are mm in the board's own frame; the firmware adds board_dx_mm / board_dy_mm (SET ... and SAVE).
"""
import argparse, csv, json, math, os, re, sys, time
from math import atan2, asin, cos, degrees, hypot


# ---------------------------------------------------------------- machine model (same maths as the firmware)
S, RMIN, RMAX, GAP, SWING = 100.0, 62.0, 138.0, 8.6, 25.0
STEPS_PER_REV = 4075.77         # half-steps per 28BYJ-48 output turn (63.68:1 gearbox)
TABLE_STEPS_PER_DEG = STEPS_PER_REV / (360 * 18 / 78)
SWING_STEPS_PER_DEG = STEPS_PER_REV / (360 * 18 / 60)
RACK_STEPS_PER_MM = STEPS_PER_REV / (3.14159265 * 1.5 * 18)
STEP_RATE = 1e6 / 1200          # half-steps per second at full speed (STEP_US_FAST)
TOUCH_S = 1.2                   # lift down, settle, measure, lift up


def solve(A, B):
    """(table_deg, swing_deg, r1, r2) with r1 the farther probe, or None if the pair can't be reached."""
    L = hypot(B[0] - A[0], B[1] - A[1])
    if L < GAP:
        return None
    for a, b in ((A, B), (B, A)):
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        s = -(a[0] * uy - a[1] * ux) / S
        if not -1 <= s <= 1:
            continue
        swing = asin(s)
        near = S * cos(swing) + a[0] * ux + a[1] * uy
        far = near + L
        table = (180 + degrees(swing) - degrees(atan2(uy, ux))) % 360
        if abs(degrees(swing)) <= SWING and near >= RMIN and far <= RMAX:
            return table, degrees(swing), far, near
    return None


def travel_s(p, q):
    """Seconds to move between two poses: all motors move together, so the slowest one sets the time."""
    if p is None or q is None:
        return 0.0
    dt = abs(q[0] - p[0])
    dt = min(dt, 360 - dt)
    steps = max(dt * TABLE_STEPS_PER_DEG, abs(q[1] - p[1]) * SWING_STEPS_PER_DEG,
                abs(q[2] - p[2]) * RACK_STEPS_PER_MM, abs(q[3] - p[3]) * RACK_STEPS_PER_MM)
    return steps / STEP_RATE

FEATURES = ['v_mean', 'v_std', 'v_min', 'v_max', 'v_drift', 'log10_r']     # same order as src/hw.h


# ---------------------------------------------------------------- netlist -> pairs
def read_ipc356(path, vias=False, centre=True, origin=None):
    """Test points from an IPC-D-356 file: list of (net, x_mm, y_mm).
    origin: (x, y) to subtract, normally the middle of the board outline from read_outline(), because the board is
      clamped by its edges and centred on the turntable.
    centre (used only without origin): move the origin to the middle of the pads instead. Less exact: on most boards
      the pads are not centred on the board.
    vias: include vias (normally tented under solder mask, so they can't be probed)."""
    if path.lower().endswith('.kicad_pcb'):
        path = kicad_to_ipc356(path)
    inch, mm = 0.0001 * 25.4, 0.001
    scale, pts = inch, []                          # IPC-D-356 default: 0.0001 inch
    for line in open(path, encoding='latin-1'):
        if line.startswith('P  UNITS'):
            w = line.split()
            u = w[-1].upper()
            scale = {'0': inch, '1': mm, '2': inch, 'SI': mm, 'CUST': inch}.get(u, inch)   # CUST 0 inch, CUST 1 metric, CUST 2 inch+degrees
        if line[:3] not in ('317', '327'):         # 317 through-hole, 327 surface-mount test point
            continue
        if not vias and line[20:26].strip() == 'VIA':
            continue
        net = line[3:17].strip()
        m = re.search(r'X([+-]?\d+)Y([+-]?\d+)', line)
        if not net or not m or net.upper().startswith('N/C'):
            continue
        pts.append((net, int(m.group(1)) * scale, int(m.group(2)) * scale))
    # one point per pad position (a pad can appear twice for top and bottom)
    seen, out = set(), []
    for n, x, y in pts:
        k = (n, round(x, 3), round(y, 3))
        if k not in seen:
            seen.add(k)
            out.append(k)
    if origin and out:
        cx, cy = origin
        out = [(n, round(x - cx, 3), round(y - cy, 3)) for n, x, y in out]
    elif centre and out:
        cx = (min(p[1] for p in out) + max(p[1] for p in out)) / 2
        cy = (min(p[2] for p in out) + max(p[2] for p in out)) / 2
        out = [(n, round(x - cx, 3), round(y - cy, 3)) for n, x, y in out]
    return out


def kicad_to_ipc356(pcb):
    """Export the IPC-D-356 netlist from a .kicad_pcb with kicad-cli, next to the board file."""
    import glob, shutil, subprocess
    cli = shutil.which('kicad-cli') or next(iter(sorted(glob.glob(r'C:\Program Files\KiCad\*\bin\kicad-cli.exe'), reverse=True)), None)
    if not cli:
        sys.exit('kicad-cli not found. In KiCad: File > Fabrication Outputs > IPC-D-356 Netlist File, then give that .ipc file')
    out = os.path.splitext(pcb)[0] + '.ipc'
    subprocess.run([cli, 'pcb', 'export', 'ipcd356', '-o', out, pcb], check=True, capture_output=True)
    return out


# ---------------------------------------------------------------- Gerber board outline, fit on the turntable
CLAMP_EDGE = (19.5, 38.5)   # a screwed clamp holds a board edge this far from the turntable centre (screw anywhere in its slot)
LOOSE_EDGE = 46.0           # a loose clamp used as an end support still sits on the turntable up to here
TABLE_TIP_R = 60.0          # turntable rim (gear tips: 78 teeth, module 1.5)


def _files(path):
    """(name, text) for each file in a folder, a .zip, or one file."""
    import zipfile
    if os.path.isdir(path):
        for n in sorted(os.listdir(path)):
            if os.path.isfile(os.path.join(path, n)):
                yield n, open(os.path.join(path, n), encoding='latin-1').read()
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if not n.endswith('/'):
                    yield os.path.basename(n), z.read(n).decode('latin-1')
    else:
        yield os.path.basename(path), open(path, encoding='latin-1').read()


def read_outline(path):
    """Board outline box (xmin, ymin, xmax, ymax) in mm, from the Gerber profile layer (KiCad Edge.Cuts: .gm1;
    Eagle/Altium: .gko). path: the Gerber folder, the .zip sent to the PCB shop, or the outline file itself.
    Uses the centre of the outline lines, which is where the board is cut."""
    files = list(_files(path))
    pick = ([f for f in files if '%TF.FileFunction,Profile' in f[1]]
            or [f for f in files if f[0].lower().endswith(('.gm1', '.gko', '.gml')) or re.search(r'edge.?cuts|outline', f[0], re.I)])
    pick = [f for f in pick if not f[0].lower().endswith(('.drl', '.xln', '.gbrjob', '.zip'))]
    if not pick:
        sys.exit(f'{path}: no board outline layer found (Edge.Cuts / .gm1 / .gko)')
    name, text = pick[0]
    fs = re.search(r'%FS([LT]?)A?X(\d)(\d)Y\d\d', text)
    lead, ints, dec = (fs.group(1), int(fs.group(2)), int(fs.group(3))) if fs else ('L', 2, 4)
    unit = 25.4 if re.search(r'%MOIN|G70', text) else 1.0

    def num(s):
        neg = s.startswith('-')
        d = s.lstrip('+-')
        if lead == 'T':                                       # trailing zeros omitted (old files)
            d = d.ljust(ints + dec, '0')
        v = int(d) / 10 ** dec * unit
        return -v if neg else v

    body = re.sub(r'%[^%]*%', '', text)                       # drop the extended commands (apertures, attributes)
    x = y = 0.0
    mode, pts = 1, []
    for st in body.replace('\n', '').replace('\r', '').split('*'):
        g = re.match(r'G0?([123])(?!\d)', st)
        if g:
            mode = int(g.group(1))
        c = dict(re.findall(r'([XYIJD])([+-]?\d+)', re.sub(r'^G\d+', '', st)))
        if not c:
            continue
        nx = num(c['X']) if 'X' in c else x
        ny = num(c['Y']) if 'Y' in c else y
        d = int(c.get('D', '1'))
        if d == 1 and mode in (2, 3) and ('I' in c or 'J' in c):
            cx, cy = x + num(c.get('I', '0')), y + num(c.get('J', '0'))
            r = hypot(x - cx, y - cy)
            a0, a1 = atan2(y - cy, x - cx), atan2(ny - cy, nx - cx)
            if mode == 3 and a1 <= a0:
                a1 += 2 * math.pi
            if mode == 2 and a1 >= a0:
                a1 -= 2 * math.pi
            pts += [(cx + r * math.cos(a0 + (a1 - a0) * k / 32), cy + r * math.sin(a0 + (a1 - a0) * k / 32)) for k in range(33)]
        elif d in (1, 3):
            pts += [(x, y), (nx, ny)] if d == 1 else [(nx, ny)]
        x, y = nx, ny
    if len(pts) < 2:
        sys.exit(f'{name}: no outline found in this file')
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def placement(box, points=None):
    """How the board goes on the turntable, as lines of text. points: pads, already centred on the board."""
    w, h = box[2] - box[0], box[3] - box[1]
    out = [f'Board {w:.2f} x {h:.2f} mm (from the outline).']
    held = {ax: CLAMP_EDGE[0] <= d / 2 <= CLAMP_EDGE[1] for ax, d in (('x', w), ('y', h))}
    for ax, d, other in (('x', w, 'y'), ('y', h, 'x')):
        half = d / 2
        edges = 'left and right' if ax == 'x' else 'top and bottom'
        if held[ax]:
            out.append(f'  {edges} edges ({d:.1f} mm apart): two clamps, screwed in the slots, step against the edge.')
        elif half < CLAMP_EDGE[0]:
            out.append(f'  {edges} edges: only {d:.1f} mm apart; the clamps cannot come closer than {2 * CLAMP_EDGE[0]:.0f} mm. '
                       'Hold this direction with a strip of tape.')
        elif half <= LOOSE_EDGE:
            out.append(f'  {edges} edges ({d:.1f} mm apart): too far apart for the clamp slots (max {2 * CLAMP_EDGE[1]:.0f} mm). '
                       f'Use the two spare clamps LOOSE as end supports: ledge under the board end, step against the end, '
                       f'no screw, a piece of double-sided tape under each. Without them the ends are unsupported and tip '
                       f'down when a probe presses there. Centre the board: each end {TABLE_TIP_R - half:.1f} mm in from the '
                       f'turntable rim (gear tips), measured along the slot.')
        else:
            out.append(f'  {edges} edges ({d:.1f} mm apart): too long even for loose end supports (max {2 * LOOSE_EDGE:.0f} mm).')
    if not any(held.values()):
        out.append('  Neither pair of edges fits the screwed clamps: the board cannot be held. Not testable on this machine.')
    if points:
        far = max(hypot(x, y) for _, x, y in points)
        lim = reach_radius()
        out.append(f'  Farthest pad: {far:.1f} mm from the board centre; the probes reach {lim:.0f} mm. '
                   + ('All pads are in reach.' if far <= lim else 'Pads beyond that cannot be tested.'))
    return out


def reach_radius():
    """Largest distance from the turntable centre where a pad can still be probed (paired with a pad 9..76 mm away)."""
    best = 0.0
    for r in (k * 0.5 for k in range(0, 200)):
        if any(solve((r, 0.0), (r + L * cos(math.radians(a)), L * math.sin(math.radians(a))))
               for a in range(0, 360, 5) for L in (9, 20, 40, 60, 76)):
            best = r
    return best


def make_pairs(points, iso_mm, dx=0.0, dy=0.0):
    """Pad pairs the machine can actually reach (probe noses can't come closer than 8.6 mm).
    Continuity: per net, a minimum spanning tree over reachable pad pairs, so every pad is linked to the
      rest of its net through some chain of tests (expect C).
    Isolation: nets that come within iso_mm of each other are where shorts happen. A short between two nets
      shows between ANY pad of one and ANY pad of the other, so take the closest reachable pad pair (expect O).
    Returns (pairs, problems)."""
    ok = lambda p, q: solve((p[0] + dx, p[1] + dy), (q[0] + dx, q[1] + dy)) is not None
    nets, pairs, problems = {}, [], []
    for n, x, y in points:
        nets.setdefault(n, []).append((x, y))
    for n, ps in nets.items():                         # Prim's algorithm, edges limited to reachable pairs
        if len(ps) < 2:
            continue
        inside, left = [ps[0]], ps[1:]
        while left:
            best = min(((math.dist(p, q), p, q) for p in inside for q in left if ok(p, q)), default=None)
            if best is None:
                break
            pairs.append((n, n, best[1], best[2], 'C'))
            inside.append(best[2])
            left.remove(best[2])
        if left:                                       # retry the rest as their own groups so nothing is silently dropped
            problems.append(f'net {n}: {len(left)} of {len(ps)} pads cannot be linked to pad {ps[0]} by reachable pairs: '
                            + ' '.join(f'({x:.1f},{y:.1f})' for x, y in left))
    names = sorted(nets)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if min(math.dist(p, q) for p in nets[a] for q in nets[b]) > iso_mm:
                continue                               # far apart: a short between them is unlikely
            best = min(((math.dist(p, q), p, q) for p in nets[a] for q in nets[b] if ok(p, q)), default=None)
            if best:
                pairs.append((a, b, best[1], best[2], 'O'))
            else:
                problems.append(f'nets {a} / {b}: neighbours, but no reachable pad pair to test isolation')
    return pairs, problems


# ---------------------------------------------------------------- ordering
def plan(rows, dx=0.0, dy=0.0):
    """Greedy nearest-next in machine time, then 2-opt improvement. Unreachable pairs go last."""
    pose = {r['id']: solve((float(r['ax']) + dx, float(r['ay']) + dy), (float(r['bx']) + dx, float(r['by']) + dy)) for r in rows}
    ok = [r for r in rows if pose[r['id']]]
    bad = [r for r in rows if not pose[r['id']]]
    if not ok:
        return bad, 0.0, 0.0
    order, left = [ok[0]], ok[1:]
    while left:
        cur = pose[order[-1]['id']]
        nxt = min(left, key=lambda r: travel_s(cur, pose[r['id']]))
        order.append(nxt)
        left.remove(nxt)

    def cost(o):
        return sum(travel_s(pose[a['id']], pose[b['id']]) for a, b in zip(o, o[1:]))

    before, improved, t0 = cost(order), True, time.time()
    while improved and time.time() - t0 < 20:
        improved = False
        for i in range(1, len(order) - 2):
            for j in range(i + 1, len(order) - 1):
                a, b, c, d = (pose[order[k]['id']] for k in (i - 1, i, j, j + 1))
                if travel_s(a, c) + travel_s(b, d) < travel_s(a, b) + travel_s(c, d) - 1e-6:
                    order[i:j + 1] = order[i:j + 1][::-1]
                    improved = True
    return order + bad, before, cost(order)


# ---------------------------------------------------------------- serial link
class Tester:
    def __init__(self, port):
        import serial                                  # pip install pyserial
        self.s = serial.Serial(port, 115200, timeout=0.2)
        time.sleep(0.3)
        self.s.reset_input_buffer()

    def send(self, line, timeout=120, on_log=None):
        """Send one command; return its reply. Log lines (feature vectors) go to on_log."""
        self.s.write((line.strip() + '\n').encode())
        t0, buf = time.time(), b''
        while time.time() - t0 < timeout:
            buf += self.s.read(256)
            while b'\n' in buf:
                raw, buf = buf.split(b'\n', 1)
                try:
                    msg = json.loads(raw.decode(errors='replace'))
                except ValueError:
                    continue
                if msg.get('log'):
                    if on_log:
                        on_log(msg)
                    continue
                return msg
        raise TimeoutError(f'no reply to {line!r}')


def write_touches(path, rows):
    new = not os.path.exists(path)
    with open(path, 'a', newline='') as f:
        w = csv.writer(f)
        if new:
            w.writerow(FEATURES + ['label', 'pair_id', 'attempt', 'after', 'model_class'])
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=['board', 'pairs', 'plan', 'run', 'collect', 'cmd'])
    ap.add_argument('a')
    ap.add_argument('b', nargs='?')
    ap.add_argument('--port')
    ap.add_argument('--iso', type=float, default=3.0, help='isolation check: max distance to a neighbour pad, mm')
    ap.add_argument('--vias', action='store_true', help='also probe vias (only if they are not covered by solder mask)')
    ap.add_argument('--no-centre', action='store_true', help='keep KiCad coordinates instead of centring the board')
    ap.add_argument('--gerbers', help='pairs: Gerber folder or .zip; the board outline sets the board size and centre')
    ap.add_argument('--dx', type=float, default=0.0, help='board offset used for planning (same as board_dx_mm)')
    ap.add_argument('--dy', type=float, default=0.0)
    ap.add_argument('--log', help='append every touch (features) to this CSV for training')
    ap.add_argument('--label-from-expect', action='store_true', help='known-good board: label C as CONNECTED, O as OPEN')
    ap.add_argument('--label', help='label for collect: CONNECTED, OPEN, RESISTIVE or BAD_CONTACT')
    ap.add_argument('--n', type=int, default=30)
    ap.add_argument('--home-here', action='store_true', help='no limit switches: table and arm were set to 0 deg by hand')
    o = ap.parse_args()

    if o.what == 'board':
        box = read_outline(o.a)
        pts = None
        if o.b:
            pts = read_ipc356(o.b, o.vias, origin=((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
        print('\n'.join(placement(box, pts)))

    elif o.what == 'pairs':
        if o.gerbers:
            box = read_outline(o.gerbers)
            raw = read_ipc356(o.a, o.vias, centre=False)
            outside = [p for p in raw if not (box[0] - .5 <= p[1] <= box[2] + .5 and box[1] - .5 <= p[2] <= box[3] + .5)]
            if outside:
                sys.exit(f'{len(outside)} of {len(raw)} pads lie outside the board outline, e.g. {outside[0]}: the netlist and the '
                         'Gerbers were exported with different origins. Export both again from the same board file.')
            mid = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            pts = [(n, round(x - mid[0], 3), round(y - mid[1], 3)) for n, x, y in raw]
            pc = ((min(p[1] for p in raw) + max(p[1] for p in raw)) / 2 - mid[0], (min(p[2] for p in raw) + max(p[2] for p in raw)) / 2 - mid[1])
            print('\n'.join(placement(box, pts)))
            print(f'  Coordinates are from the board centre (the middle of the pads is {pc[0]:+.2f}, {pc[1]:+.2f} mm from it).\n')
        else:
            pts = read_ipc356(o.a, o.vias, not o.no_centre)
            if not o.no_centre:
                print('No --gerbers: centring on the pads, not on the board edges. Give the Gerbers for exact positions.')
        prs, problems = make_pairs(pts, o.iso, o.dx, o.dy)
        for p in problems:
            print('NOT TESTABLE:', p)
        with open(o.b, 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['id', 'net_a', 'net_b', 'ax', 'ay', 'bx', 'by', 'expect'])
            for i, (na, nb, p, q, e) in enumerate(prs):
                w.writerow([i, na, nb, f'{p[0]:.3f}', f'{p[1]:.3f}', f'{q[0]:.3f}', f'{q[1]:.3f}', e])
        print(f'{len(pts)} pads on {len({p[0] for p in pts})} nets -> {len(prs)} pairs '
              f'({sum(p[4] == "C" for p in prs)} continuity, {sum(p[4] == "O" for p in prs)} isolation)')

    elif o.what == 'plan':
        rows = list(csv.DictReader(open(o.a)))
        order, t_greedy, t_final = plan(rows, o.dx, o.dy)
        reach = sum(1 for r in order if solve((float(r['ax']) + o.dx, float(r['ay']) + o.dy), (float(r['bx']) + o.dx, float(r['by']) + o.dy)))
        with open(o.b, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(order)
        print(f'{reach}/{len(rows)} pairs reachable. Travel {t_greedy:.0f} s greedy -> {t_final:.0f} s after 2-opt; '
              f'plus about {reach * TOUCH_S:.0f} s of touching. Estimated total {(t_final + reach * TOUCH_S) / 60:.1f} min')

    elif o.what == 'cmd':
        print(json.dumps(Tester(o.port).send(o.a)))

    elif o.what == 'run':
        t = Tester(o.port)
        print(t.send('PING'))
        if not t.send('STATUS').get('homed'):
            print('homing...', t.send('HOME HERE' if o.home_here else 'HOME'))
        t.send('LOG 1' if o.log else 'LOG 0')
        rows, out, touches = list(csv.DictReader(open(o.a))), [], []
        for r in rows:
            lab = {'C': 'CONNECTED', 'O': 'OPEN'}.get(r['expect']) if o.label_from_expect else ''
            res = t.send(f"PAIR {r['id']} {r['ax']} {r['ay']} {r['bx']} {r['by']} {r['expect']}",
                         on_log=lambda m: touches.append([*m['f'], lab or '', m['id'], m['attempt'], m['after'], m['class']]))
            out.append({**r, **{k: res.get(k, '') for k in ('class', 'conf', 'ohm', 'touches', 'verdict', 'ms', 'error')}})
            print(r['id'], r['net_a'], r['net_b'], res.get('verdict'), res.get('class'), res.get('ohm'))
        with open(o.b, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
            w.writeheader()
            w.writerows(out)
        if o.log:
            write_touches(o.log, touches)
        v = [x['verdict'] for x in out]
        print({k: v.count(k) for k in sorted(set(v))})

    elif o.what == 'collect':
        assert o.label in ('CONNECTED', 'OPEN', 'RESISTIVE', 'BAD_CONTACT'), '--label is needed'
        t = Tester(o.port)
        t.send('LOG 1')
        touches = []
        for _ in range(o.n):
            t.send('MEAS', on_log=lambda m: touches.append([*m['f'], o.label, m['id'], m['attempt'], m['after'], m['class']]))
        write_touches(o.a, touches)
        print(f'{len(touches)} touches labelled {o.label} -> {o.a}')


if __name__ == '__main__':
    sys.exit(main())
