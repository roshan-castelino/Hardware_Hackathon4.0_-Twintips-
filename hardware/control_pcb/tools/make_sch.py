import sys, uuid, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import *; from design import *
LIB = 'C:/Program Files/KiCad/10.0/share/kicad/symbols/'
NAME = 'ps10_control'; OUT = sys.argv[1]
uid = lambda s: str(uuid.uuid5(uuid.NAMESPACE_URL, 'ps10/' + s)); ROOT = uid('root')
cache, libs = {}, {}
def load(full):
    if full in cache: return cache[full]
    lib, n = full.split(':')
    if lib not in libs:
        libs[lib] = {s[1]: s for s in kids(parse(open(LIB + lib + '.kicad_sym', encoding='utf8').read()), 'symbol')}
    s = libs[lib][n]; e = kid(s, 'extends')
    if e:
        b = parse(dump(libs[lib][e[1]])); over = {p[1]: p for p in kids(s, 'property')}
        b = [over.pop(i[1], i) if isinstance(i, list) and i[0] == 'property' else i for i in b]
        for i in b:
            if isinstance(i, list) and i[0] == 'symbol': i[1] = Q(n + i[1][len(e[1]):])
        s = b
    s = parse(dump(s)); s[1] = Q(full); cache[full] = s
    return s
def pins(full):
    r = []
    for u in kids(load(full), 'symbol'):
        unit = int(u[1].split('_')[-2])
        for p in kids(u, 'pin'):
            a = [float(v) for v in kid(p, 'at')[1:]]
            r.append((unit, kid(p, 'number')[1], *a))
    return r
body = []; g = lambda v: round(round(v / 1.27) * 1.27, 4)
def prop(k, v, x, y, hide=False, just='left'):
    return f'(property "{k}" "{v}" (at {x} {y} 0) {"(hide yes)" if hide else ""} (effects (font (size 1.27 1.27)) (justify {just})))'
def place(ref, full, val, fp, unit, x, y, hide_ref=False, dx=3.0, dy=-1.3):
    s = load(full); ps = [p for p in pins(full) if p[0] in (0, unit)]
    ds = [p[2] for p in kids(s, 'property') if p[1] == 'Datasheet']
    tag = f'{ref}/{unit}'
    body.append(f'(symbol (lib_id "{full}") (at {x} {y} 0) (unit {unit}) (exclude_from_sim no) (in_bom {"no" if "MountingHole" in full else "yes"}) (on_board yes) (dnp no) (uuid "{uid(tag)}")'
        + prop('Reference', ref, round(x + dx, 2), round(y + dy, 2), hide_ref) + prop('Value', val, round(x + dx, 2), round(y + dy + 2.3, 2))
        + prop('Footprint', fp, x, y, True) + prop('Datasheet', ds[0] if ds else '', x, y, True)
        + ''.join(f'(pin "{p[1]}" (uuid "{uid(tag + "/" + p[1])}"))' for p in ps)
        + f'(instances (project "{NAME}" (path "/{ROOT}" (reference "{ref}") (unit {unit})))))')
    return ps
npwr = 0
def end(net, x, y, ux, uy, key):
    """Stub wire from a pin, finished with a power symbol or a global label."""
    global npwr
    ex, ey = round(x + 2.54 * ux, 4), round(y + 2.54 * uy, 4)
    body.append(f'(wire (pts (xy {x} {y}) (xy {ex} {ey})) (stroke (width 0) (type default)) (uuid "{uid("w" + key)}"))')
    if (net == 'GND' and uy == 1) or (net in ('+12V', '+5V', '+3V3') and uy == -1):
        npwr += 1
        place(f'#PWR{npwr:03d}', 'power:' + net, net, '', 1, ex, ey, True, -2.0, 3.0 if uy == 1 else -5.6)
        return
    ang, j = {(1, 0): (0, 'left'), (-1, 0): (180, 'right'), (0, -1): (90, 'left'), (0, 1): (270, 'right')}[(ux, uy)]
    body.append(f'(global_label "{net}" (shape passive) (at {ex} {ey} {ang}) (effects (font (size 1.1 1.1)) (justify {j})) (uuid "{uid("l" + key)}"))')
OUTW = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}
OFF = {'J1': (-4, -6.5), 'J11': (-4, -6.5), 'J2': (-3, -19.5), 'J3': (-3, -24.5), 'J4': (-3, -10.5), 'J5': (-3, -10.5), 'J6': (-3, -10.5), 'J7': (-3, -10.5), 'D1': (-4, -6.5)}
for p in PARTS:
    units = p['sch'] if isinstance(p['sch'], dict) else {1: p['sch']}
    for unit, (x, y) in units.items():
        x, y = g(x), g(y); d = OFF.get(p['ref'])
        if not d:
            s = p['sym']
            d = (-3, -8.5) if 'Conn_01x0' in s else (-3, -6.5) if s.startswith(('Diode', 'Switch')) or s.endswith(':LED') else (4.5, -1.3) if 'Transistor' in s else (2.2, -1.3)
        for (_, num, px, py, a) in place(p['ref'], p['sym'], p['val'], p['fp'], unit, x, y, False, *d):
            net = p['nets'][num]; sx, sy = round(x + px, 4), round(y - py, 4); key = p['ref'] + '.' + num
            if net is None: body.append(f'(no_connect (at {sx} {sy}) (uuid "{uid("n" + key)}"))')
            else: end(net, sx, sy, *OUTW[int(a)], key)
for i, (net, x, y) in enumerate(FLAGS):
    x, y = g(x), g(y)
    place(f'#FLG{i+1:02d}', 'power:PWR_FLAG', 'PWR_FLAG', '', 1, x, y, True, -4, -6)
    end(net, x, y, *((0, 1) if net == 'GND' else (1, 0)), f'flag{i}')
for i, (x, y, t) in enumerate(NOTES):
    body.append(f'(text "{t}" (exclude_from_sim no) (at {x} {y} 0) (effects (font (size 2.2 2.2) (bold yes)) (justify left)) (uuid "{uid("t%d" % i)}"))')
for ref, names in (('J2', LN), ('J3', RN)):
    p = next(q for q in PARTS if q['ref'] == ref); x, y = g(p['sch'][0]), g(p['sch'][1])
    for (_, num, px, py, a), n in zip(pins(p['sym']), names):
        body.append(f'(text "{n}" (exclude_from_sim no) (at {x + 3} {round(y - py, 3)} 0) (effects (font (size 1.1 1.1)) (justify left)) (uuid "{uid(ref + n + num)}"))')
txt = f'''(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{ROOT}") (paper "A4")
(title_block (title "PS10 bare-PCB tester - control board") (rev "A") (comment 1 "Glyph 2040, 4 steppers, 1 servo, 2 limit switches, 2 probes. Store parts only"))
(lib_symbols {' '.join(dump(s) for s in cache.values())})
{chr(10).join(body)}
(sheet_instances (path "/" (page "1"))) (embedded_fonts no))'''
open(OUT, 'w', encoding='utf8').write(txt)
print('symbols', len(PARTS), 'power', npwr)
