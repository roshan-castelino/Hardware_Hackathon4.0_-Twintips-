"""What the simulator needs from the firmware, read straight out of the C sources so the two can't drift apart:
constants from src/config.h, settings from settings_defaults() in src/main.c, and Python copies of kin_solve()
(src/motion.c) and probe_measure()'s features (src/hw.c). If you change one of those C functions, change it here too.
"""
import math, os, re
import numpy as np

SRC = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))


def _read(name):
    with open(os.path.join(SRC, name), encoding='utf-8') as f:
        return f.read()


def _c(s):
    """C constant expression -> Python: drop comments, float suffixes and casts."""
    s = s.split('//')[0].strip()
    s = re.sub(r'(\d+\.\d*|\d*\.\d+|\d+)(?:[eE][+-]?\d+)?[fF]\b', lambda m: m.group(0)[:-1], s)
    return re.sub(r'\((?:int|float|uint32_t|int32_t)\)', '', s)


C = {}
for _name, _body in re.findall(r'^\s*#define\s+(\w+)\s+(.+)$', _read('config.h'), re.M):
    try:
        C[_name] = eval(_c(_body), {'__builtins__': {}, 'int': int}, dict(C))
    except Exception:
        pass                                     # strings and macros with arguments

_body = re.search(r'void settings_defaults\(settings_t \*s\)\s*\{(.*?)\n\}', _read('main.c'), re.S).group(1)
SET = {k: float(eval(_c(v), {'__builtins__': {}})) for k, v in re.findall(r's->(\w+)\s*=\s*([^;]+);', _body)}

MEAS_SAMPLES = int(C['MEAS_SAMPLES'])
FEATURES = ['v_mean', 'v_std', 'v_min', 'v_max', 'v_drift', 'log10_r']        # order of src/hw.h
CLASSES = ['CONNECTED', 'OPEN', 'RESISTIVE', 'BAD_CONTACT']                     # order of cls_t in src/ml/ml.h
CONNECTED, OPEN, RESISTIVE, BAD_CONTACT = range(4)


def kin_solve(A, B):
    """Copy of kin_solve(): two pads (mm, turntable frame) -> (table deg, swing deg, r1 mm, r2 mm), or None."""
    L = math.hypot(B[0] - A[0], B[1] - A[1])
    if L < C['PROBE_GAP_MM']:
        return None
    for a, b in ((A, B), (B, A)):
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        s = -(a[0] * uy - a[1] * ux) / C['ARM_PIVOT_MM']
        if not -1 <= s <= 1:
            continue
        swing = math.asin(s)
        near = C['ARM_PIVOT_MM'] * math.cos(swing) + a[0] * ux + a[1] * uy
        table = math.fmod(180.0 + math.degrees(swing) - math.degrees(math.atan2(uy, ux)), 360.0) % 360.0
        if abs(math.degrees(swing)) <= C['SWING_MAX_DEG'] and near >= C['R_MIN_MM'] and near + L <= C['R_MAX_MM']:
            return table, math.degrees(swing), near + L, near
    return None


def steps_per_unit():
    """Half-steps per degree (table, swing) and per mm (racks), as motion.c converts them."""
    spr = SET['steps_per_rev']
    return spr / (360 * C['TABLE_RATIO']), spr / (360 * C['SWING_RATIO']), spr / C['RACK_MM_PER_REV'], spr / C['RACK_MM_PER_REV']


def features(v):
    """Copy of probe_measure(): MEAS_SAMPLES voltages -> 6 features, in float32 like the RP2040."""
    v = np.asarray(v, np.float32)
    n, q = len(v), len(v) // 4
    mean = np.float32(v.sum(dtype=np.float32) / np.float32(n))
    var = np.float32(((v - mean) ** 2).sum(dtype=np.float32))
    vref = np.float32(C['VREF'])
    r = 1e7 if mean >= vref - np.float32(0.0005) else float(np.float32(C['R_PULLUP']) * mean / (vref - mean))
    r = min(max(r, 0.1), 1e7)
    return [float(mean), float(np.sqrt(var / np.float32(n))), float(v.min()), float(v.max()),
            float((v[n - q:].sum(dtype=np.float32) - v[:q].sum(dtype=np.float32)) / np.float32(q)), math.log10(r)]
