"""What the probes measure: the board's wiring (with faults), the pogo-pin contact, and the ADC.

MuJoCo says, for each tip, whether it touches the board, how hard (N, over the 1.4 ms ADC window) and where.
This turns that into the 64 voltages probe_measure() in hw.c reads:

  R_total = R_net + R_contact1 + R_contact2        probe A -> pad -> trace (or fault) -> pad -> probe B
  V       = 3.3 * R_total / (R_total + R_PULLUP)   R1 on the control PCB (config.h), the other probe is GND
  ADC     = 12 bits, about 0.6 mV of noise

One tip's contact resistance:
  - off the pad (on solder mask) or not touching: open circuit
  - clean pad: R = 0.02 ohm / sqrt(F / 1 N), larger when the tip is on the pad's edge
  - dirty pad (oxide or flux, 15 % of pads): an insulating film until enough force breaks it; until then
    30 ohm .. 10 Mohm, noisy, and drifting down during the window. Pressing harder can break it.
Typical published values for gold pogo pins on HASL pads. Change them when real touches show otherwise.
"""
import math
from dataclasses import dataclass
import numpy as np
import fw

TIP_PATCH_MM = 0.10           # radius of the patch the crown tip touches
R_CLEAN_1N = 0.02             # ohm at 1 N on a clean pad
OPEN_OHM = 1e12
ADC_NOISE_V = 0.0006
R_CONN_MAX, R_OPEN_MIN = 20.0, 1e5     # what the classes mean: below 20 ohm CONNECTED, above 100 k OPEN, between RESISTIVE


@dataclass
class Pad:
    xy: tuple                 # board mm, from the board centre (as the web app and host.py give them)
    half: tuple               # half width, half height
    round: bool = False
    film_ohm: float = 0.0     # 0 = clean
    film_break_n: float = 1.0

    def inside(self, p):
        """Signed distance from the pad edge (mm), positive inside."""
        dx, dy = p[0] - self.xy[0], p[1] - self.xy[1]
        if self.round:
            return self.half[0] - math.hypot(dx, dy)
        return min(self.half[0] - abs(dx), self.half[1] - abs(dy))


def finish(rng, pad):
    """Random surface: most pads clean, some with oxide or flux, a few badly contaminated."""
    u = rng.random()
    if u < 0.12:
        pad.film_ohm, pad.film_break_n = 10 ** rng.uniform(1.5, 4.5), float(rng.lognormal(math.log(0.55), 0.4))
    elif u < 0.15:
        pad.film_ohm, pad.film_break_n = 10 ** rng.uniform(4, 7), float(rng.lognormal(math.log(1.0), 0.4))
    return pad


def net_resistance(rng, fault_rate=0.15):
    """Ohms really between two pads: a good connection, a good isolation, or one of four faults."""
    u = rng.random()
    if u >= fault_rate:
        return 10 ** rng.uniform(-1.5, 0.3) if rng.random() < 0.55 else 10 ** rng.uniform(9, 12)
    return [10 ** rng.uniform(9, 12),          # open trace
            10 ** rng.uniform(1.7, 4.7),       # cracked joint
            10 ** rng.uniform(-2, 0),          # solder bridge
            10 ** rng.uniform(2, 4.9)][int(rng.integers(4))]   # leakage


def true_class(r):
    return fw.CONNECTED if r < R_CONN_MAX else fw.OPEN if r > R_OPEN_MIN else fw.RESISTIVE


@dataclass
class Landing:
    """Luck of one landing of one tip: how well it scrubs through a film. Lifting off and landing again re-rolls it."""
    scrub: float
    tau_ms: float
    film_scale: float
    residual: float
    broken: bool = False


def new_landing(rng):
    return Landing(float(rng.random()), float(rng.uniform(0.3, 3.0)), float(rng.lognormal(0, 0.5)), float(1 + 10 * rng.random()))


def tip_resistance(rng, land, pad, force, point, t_ms):
    """Contact resistance of one tip over the window (ohms per sample) and whether it is on the pad."""
    n = len(force)
    if point is None or force.mean() < 0.02:
        return np.full(n, OPEN_OHM), False
    frac = min(max((pad.inside(point) + TIP_PATCH_MM) / (2 * TIP_PATCH_MM), 0.0), 1.0)
    if frac <= 0:
        return np.full(n, OPEN_OHM), False                       # on the solder mask beside the pad
    F = np.maximum(force, 0.02)
    r = R_CLEAN_1N / np.sqrt(F) / max(frac, 0.05)
    jitter = 0.02 + 0.3 * (1 - frac)
    if pad.film_ohm > 0:
        if not land.broken and F.mean() * (0.6 + 0.8 * land.scrub) > pad.film_break_n:
            land.broken = True
        if land.broken:
            r, jitter = r * land.residual, jitter + 0.05
        else:
            r = r + pad.film_ohm * land.film_scale * (pad.film_break_n / F) ** 2 * np.exp(-t_ms / land.tau_ms)
            jitter += 0.3
    return r * rng.lognormal(0, jitter, n), True


def adc(rng, r_total):
    """The voltages probe_measure() reads: divider, noise, 12-bit codes."""
    v = fw.C['VREF'] * r_total / (r_total + fw.C['R_PULLUP'])
    code = np.clip(np.round((v + rng.normal(0, ADC_NOISE_V, len(v))) / fw.C['VREF'] * fw.C['ADC_MAX']), 0, fw.C['ADC_MAX'])
    return code * (fw.C['VREF'] / fw.C['ADC_MAX'])


def label(r_net, r_total, on_pads):
    """The right answer for this touch. BAD_CONTACT when a tip missed its pad, or the contact itself changed the class."""
    if not all(on_pads) or true_class(float(np.mean(r_total))) != true_class(r_net):
        return fw.BAD_CONTACT
    return true_class(r_net)
