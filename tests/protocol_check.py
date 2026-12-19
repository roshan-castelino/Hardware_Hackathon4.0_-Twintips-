"""Check a firmware on the real board against docs/firmware_spec.md: every command, reply format and the kinematics.

    .venv\\Scripts\\python tests\\protocol_check.py            replies only, nothing moves
    .venv\\Scripts\\python tests\\protocol_check.py --motion   also homes (HOME HERE), moves to two pad pairs and parks

Settings are read first and written back at the end, so a calibration on the board is kept (nothing is SAVEd).
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'firmware', 'sim')]
from calibrate import Link, find_port   # noqa: E402
import fw                               # noqa: E402  (the simulator's copy of the kinematics)

SETTINGS = ['dir_table', 'dir_swing', 'dir_probe1', 'dir_probe2', 'steps_per_rev', 'table_home_deg', 'swing_home_deg',
            'home_r1_mm', 'home_r2_mm', 'lift_touch_mm', 'lift_press_mm', 'lift_clear_mm', 'servo_us_at_0',
            'servo_us_per_deg', 'board_dx_mm', 'board_dy_mm']
STATUS = ['fw', 'homed', 'table', 'swing', 'r1', 'r2', 'lift', 'servo_us', 'lim_table', 'lim_swing', 'log', 'model']
PAIRS = [((-10.155, -4.24), (10.165, -9.32)), ((-30.995, 0.3), (28.005, -19.2)), ((0, 0), (20, 5)), ((-5, 30), (5, -30))]

fails = 0
def check(name, cond, got=''):
    global fails
    fails += not cond
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + ('' if cond else f'   got {json.dumps(got)[:160]}'))


def main():
    t = Link(find_port())
    r = t.send('PING'); check('PING', r == {'ok': True, 'fw': 'ps10-fw 0.1'}, r)
    r = t.send('ping'); check('commands are case-insensitive', r.get('ok') is True, r)
    r = t.send('HELP'); check('HELP lists commands', r.get('ok') and len(r.get('help', [])) >= 20, r)
    r = t.send('STATUS'); check('STATUS fields', r.get('ok') and all(k in r for k in STATUS), r)
    g = t.send('GET'); s = g.get('settings', {})
    check('GET: 16 settings in order', list(s) == SETTINGS, list(s))
    r = t.send('SET lift_touch_mm 4.25'); check('SET', r == {'ok': True}, r)
    r = t.send('GET'); check('SET is read back', abs(r['settings']['lift_touch_mm'] - 4.25) < 1e-3, r)
    t.send(f"SET lift_touch_mm {s['lift_touch_mm']}")
    r = t.send('SET nope 1'); check('unknown setting', r == {'ok': False, 'error': 'unknown setting, send GET for the list'}, r)
    r = t.send('FOO'); check('unknown command', r == {'ok': False, 'error': 'unknown command, send HELP'}, r)
    r = t.send('JOG 1'); check('missing arguments', r == {'ok': False, 'error': 'missing arguments, send HELP'}, r)
    r = t.send('SOLVE 0 0 1 1'); check('pads too close: unreachable', r == {'ok': False, 'error': 'unreachable'}, r)
    r = t.send('MLP BUILTIN'); check('MLP BUILTIN', r == {'ok': True}, r)
    r = t.send('MLP USE 7'); check('incomplete model refused', r.get('ok') is False, r)
    r = t.send('LOG 0'); check('LOG', r == {'ok': True}, r)

    dx, dy = s['board_dx_mm'], s['board_dy_mm']
    for a, b in PAIRS:   # the firmware picks one of the two probe orders: it must match one of the simulator's
        r = t.send(f'SOLVE {a[0]} {a[1]} {b[0]} {b[1]}')
        A, B = (a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)
        want = [p for p in (fw.kin_solve(A, B), fw.kin_solve(B, A)) if p]
        got = [r.get(k) for k in ('table', 'swing', 'r1', 'r2')] if r.get('ok') else None
        same = bool(want) and got is not None and any(all(abs(x - y) < 0.01 for x, y in zip(got, w)) for w in want)
        check(f'SOLVE {a} {b}', same if want else r.get('ok') is False, r)

    if '--motion' in sys.argv:
        r = t.send('PAIR 1 0 0 20 5 ?'); check('PAIR before homing refused', r.get('ok') is False, r)
        r = t.send('HOME HERE', timeout=120); check('HOME HERE', r == {'ok': True}, r)
        r = t.send('STATUS'); check('homed, parked at r1 71 / r2 62', r.get('homed') and abs(r['r1'] - 71) < .05 and abs(r['r2'] - 62) < .05, r)
        r = t.send('GOTO 0 0 20 5', timeout=120); check('GOTO', r.get('ok') and 'r1' in r, r)
        r = t.send('NUDGE 0 0 20 5', timeout=120); st = t.send('STATUS')
        check('NUDGE hovers at touch + 1.5', r.get('ok') and abs(st['lift'] - (s['lift_touch_mm'] + 1.5)) < .01, st)
        r = t.send('PARK', timeout=120); st = t.send('STATUS')
        check('PARK: table and arm at 0', r == {'ok': True} and min(st['table'] % 360, 360 - st['table'] % 360) < .05 and abs(st['swing']) < .05, st)

    for k in SETTINGS:   # put the board's own values back
        t.send(f'SET {k} {s[k]}')
    print(f"\n{'All checks passed.' if not fails else f'{fails} check(s) failed.'}")
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
