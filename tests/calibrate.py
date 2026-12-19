"""PS10 calibration: move each motor from the keyboard, see every position live, set the origins.

Double-click tests\\calibrate.cmd, or:  .venv\\Scripts\\python tests\\calibrate.py [COM5]
Needs the main tester firmware (tests\\test.cmd, choice 7) and the web app disconnected (one program per port).

The steppers have no sensors: the machine knows a position only from the steps it made. So move them here, not by
hand, and press Z when the table mark lines up (table = 0 deg) or the arm points at the table centre (arm = 0 deg).
Those two origins are lost at power-off (no limit switches); probe and lift calibration is kept by S (SAVE).
"""
import json, msvcrt, os, sys, time
from datetime import datetime

import serial
from serial.tools import list_ports

AXES = [  # name, unit, small step, big step
    ('Turntable', 'deg', 0.5, 5.0),
    ('Arm swing', 'deg', 0.5, 5.0),
    ('Outer probe (1)', 'mm', 0.5, 5.0),
    ('Inner probe (2)', 'mm', 0.5, 5.0),
    ('Lift', 'mm', 0.5, 2.0),
    ('Lift servo (raw)', 'us', 10.0, 50.0),
]
SAVED = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'calibration.json')   # copy on the laptop (S writes, L loads)
LIFT_DEG_10MM = 10 / (3.14159265 * 1.5 * 20 / 360)    # servo degrees for 10 mm of lift (config.h LIFT_MM_PER_DEG)
KEYS = ('1-6 choose a motor    <- -> small step    up/down big step    (right / up = + : anticlockwise, outward, up)\n'
        'Z set this as the origin    T lift: tips just touch here    H home    G probe gap (ruler)    P park (before power-off)    S save    R motors off    Q quit\n'
        'C type any command (e.g. JOG 2 -400, SET dir_probe1 -1, GET)    L load the laptop copy (tests\\calibration.json) onto the board\n'
        'Lift range (motor 6): move to the lowest point, B = bottom (LIFT 0); to the highest, U = top (LIFT 10)')


class Link:
    def __init__(self, port):
        self.s = serial.Serial(port, 115200, timeout=0.2)
        time.sleep(0.3)
        self.s.reset_input_buffer()

    def send(self, line, timeout=60):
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
                if not msg.get('log') and 'boot' not in msg:
                    return msg
        raise TimeoutError(f'no reply to {line!r}: is the tester firmware on the Glyph (test.cmd, choice 7)?')


class Calibrator:
    def __init__(self, link):
        self.t, self.axis, self.msg = link, 0, ''
        self.st = {}
        self.bottom = self.top = None             # raw servo pulses marked with B and U

    def status(self):
        self.st = self.t.send('STATUS')

    def pose(self):
        s = self.st
        return [s.get('table', 0), s.get('swing', 0), s.get('r1', 0), s.get('r2', 0), s.get('lift', 0), s.get('servo_us', 0)]

    def move(self, d):
        p = self.pose()
        if self.axis == 4:
            r = self.t.send(f'LIFT {min(10.0, max(0.0, p[4] + d)):.2f}')
        elif self.axis == 5:
            r = self.t.send(f'SERVO {(p[5] if p[5] > 0 else 1000) + d:.0f}')
        elif not self.st.get('homed'):
            self.msg = 'Press H first (home), so the machine knows where everything is.'
            return
        else:
            p[self.axis] += d
            r = self.t.send(f'MOVE {p[0]:.3f} {p[1]:.3f} {p[2]:.3f} {p[3]:.3f}')
        self.msg = '' if r.get('ok') else f"Can't: {r.get('error')} (the arm stops at +-25 deg, the probes at 62..138 mm, 8.6 mm apart)"
        self.status()

    def origin(self):
        p = self.pose()
        if self.axis in (0, 1):
            self.t.send(f'ZERO {self.axis} 0')
            self.msg = f'{AXES[self.axis][0]} is 0 deg here now. (Lost at power-off: redo after every Home.)'
        elif self.axis in (2, 3):
            v = input(f'\n  Measure the {AXES[self.axis][0].lower()} tip to the swing motor shaft centre (mm), type it: ').strip()
            try:
                v = float(v)
            except ValueError:
                self.msg = 'Not a number: nothing changed.'
                return
            key = 'home_r1_mm' if self.axis == 2 else 'home_r2_mm'
            home = self.t.send('GET')['settings'][key]
            self.t.send(f'SET {key} {home + v - p[self.axis]:.3f}')   # where the end stop really is
            self.t.send(f'ZERO {self.axis} {v:.3f}')
            self.msg = f'{AXES[self.axis][0]} is {v:.2f} mm now ({key} {home + v - p[self.axis]:.2f}). Press S to keep it.'
        else:
            self.msg = 'For the lift use T (touch height), or 6 then B / U for its range, not Z.'
        self.status()

    def key(self, k):
        if not k:
            return
        if k in '123456':
            self.axis = int(k) - 1
            self.msg = ''
        elif k in ('LEFT', 'RIGHT', 'UP', 'DOWN', '-', '+'):
            _, _, small, big = AXES[self.axis]
            self.move({'LEFT': -small, 'RIGHT': small, '-': -small, '+': small, 'DOWN': -big, 'UP': big}[k])
        elif k in 'zZ':
            self.origin()
        elif k in 'gG':      # the outer probe homes against the inner one's holder: the real tip gap fixes home_r1_mm
            p = self.pose()
            v = input(f'\n  Firmware thinks the tips are {p[2] - p[3]:.2f} mm apart. Measure pin centre to pin centre (mm), type it: ').strip()
            try:
                v = float(v)
            except ValueError:
                self.msg = 'Not a number: nothing changed.'
                return
            home = self.t.send('GET')['settings']['home_r1_mm']
            new = home + v - (p[2] - p[3])
            self.t.send(f'SET home_r1_mm {new:.3f}')
            self.t.send(f'ZERO 2 {p[3] + v:.3f}')
            self.msg = f'Outer probe corrected by {v - (p[2] - p[3]):+.2f} mm (home_r1_mm {home:.2f} -> {new:.2f}). Press S to keep it.'
            self.status()
        elif k in 'bBuU':
            if self.axis != 5:
                self.msg = 'B and U are for motor 6 (lift servo, raw): press 6 first.'
                return
            us = self.pose()[5]
            if k in 'bB': self.bottom = us
            else: self.top = us
            if self.bottom is None or self.top is None:
                self.msg = f"{'Bottom' if k in 'bB' else 'Top'} = {us:.0f} us. Now go to the {'top, press U' if self.top is None else 'bottom, press B'}."
                return
            per_deg = (self.top - self.bottom) / LIFT_DEG_10MM
            self.t.send(f'SET servo_us_at_0 {self.bottom:.1f}')
            self.t.send(f'SET servo_us_per_deg {per_deg:.3f}')
            self.t.send('LIFT 10')
            self.msg = (f'Lift range set: LIFT 0 = {self.bottom:.0f} us, LIFT 10 = {self.top:.0f} us. Press S to keep it. '
                        'Then 5 and the arrows down until the tips just touch, and T.')
            self.status()
        elif k in 'cC':
            line = input('\n  Command: ').strip()
            if line:
                r = self.t.send(line, timeout=120)
                self.msg = f'{line}  ->  {json.dumps(r)}'
                self.status()
        elif k in 'tT':
            lift = self.pose()[4]
            self.t.send(f'SET lift_touch_mm {lift:.2f}')
            self.msg = f'Touch height = {lift:.2f} mm. Press S to keep it.'
        elif k in 'hH':
            self.msg = 'Homing... (probes click against their stops)'
            self.draw()
            r = self.t.send('HOME HERE', timeout=120)
            self.msg = 'Homed: table and arm are 0 deg where they are now. Fine-tune them with the arrows, then Z.' if r.get('ok') else f"Home failed: {r.get('error')}"
            self.status()
        elif k in 'pP':
            self.msg = 'Parking...'
            self.draw()
            r = self.t.send('PARK', timeout=120)
            self.msg = ('Parked: table and arm are back at 0 deg, motors off. Power off now without touching them;\n'
                        '  next time press H only (no 1 Z / 2 Z needed).') if r.get('ok') else f"Park failed: {r.get('error')} (press H first)"
            self.status()
        elif k in 'sS':
            self.t.send('SAVE')
            vals = self.t.send('GET')['settings']
            with open(SAVED, 'w') as f:
                json.dump({'saved': datetime.now().isoformat(timespec='seconds'), 'settings': vals}, f, indent=1)
            self.msg = ('Saved on the board and on the laptop (tests\\calibration.json):\n    ' +
                        '\n    '.join(f'{k:<18} {v:g}' for k, v in vals.items()) +
                        '\n  Table/arm origins are not stored: redo H, 1 Z, 2 Z after every power-on.')
        elif k in 'lL':
            if not os.path.exists(SAVED):
                self.msg = 'No laptop copy yet: press S once to make tests\\calibration.json.'
                return
            d = json.load(open(SAVED))
            for name, v in d['settings'].items():
                self.t.send(f'SET {name} {v}')
            self.t.send('SAVE')
            self.msg = f"Loaded the copy from {d.get('saved', '?')} onto the board and saved it there. Press H to home."
            self.status()
        elif k in 'rR':
            self.t.send('RELEASE')
            self.msg = 'Motors off. Press H to home again before moving.'
            self.status()

    def draw(self):
        os.system('cls' if os.name == 'nt' else 'clear')
        s = self.st
        print(f"PS10 calibration    {'homed' if s.get('homed') else 'NOT homed: press H'}    firmware {s.get('fw', '?')}\n")
        for i, ((name, unit, small, big), v) in enumerate(zip(AXES, self.pose())):
            mark = '>' if i == self.axis else ' '
            print(f'  {mark} {i + 1}  {name:<16} {v:9.2f} {unit:<4}' + (f'   steps {small:g} / {big:g} {unit}' if i == self.axis else ''))
        print('\n' + KEYS + '\n')
        if self.msg:
            print('  ' + self.msg)


def read_key():
    k = msvcrt.getwch()
    if k in ('\x00', '\xe0'):
        return {'K': 'LEFT', 'M': 'RIGHT', 'H': 'UP', 'P': 'DOWN'}.get(msvcrt.getwch(), '')
    return k


def find_port():
    ports = [p.device for p in list_ports.comports() if p.vid == 0x2E8A]
    if not ports:
        sys.exit('No Glyph found. Plug it in by USB, with the tester firmware on it (tests\\test.cmd, choice 7).')
    return ports[0]


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else find_port()
    try:
        link = Link(port)
    except serial.SerialException as e:
        sys.exit(f'Could not open {port}: {e}\nClose the web app (Disconnect) and any test window, then try again.')
    c = Calibrator(link)
    c.status()
    c.msg = (f'Connected on {port}. Turn the table to its tape mark and the arm to the centre by hand (5 V off), '
             'then 5 V on and press H.') if not c.st.get('homed') else f'Connected on {port}.'
    while True:
        c.draw()
        k = read_key()
        if k in 'qQ' and k:
            break
        try:
            c.key(k)
        except TimeoutError as e:
            c.msg = str(e)


if __name__ == '__main__':
    main()
