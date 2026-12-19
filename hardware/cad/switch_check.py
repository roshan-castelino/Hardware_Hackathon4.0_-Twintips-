"""Limit switches: nothing hits them over the whole motion except their own striker, and where they click.
python switch_check.py"""
import numpy as np
from check import clash, place
NEW = ('Table switch', 'Table striker', 'Striker washer 1', 'Striker washer 2', 'Striker nut', 'Swing switch')
OWN = {frozenset(('Table switch', 'Table striker')), frozenset(('Swing switch', 'Arm plate')),       # meant to touch
       frozenset(('Table striker', 'Striker washer 1')), frozenset(('Table striker', 'Striker washer 2')), frozenset(('Table striker', 'Striker nut')),
       frozenset(('Table striker', 'Turntable'))}                                                      # screw through its slot


def hits(q, names, h=.25):
    sub = {k: v for k, v in q.items() if k in names}
    return clash(sub, h=h)


def first_contact(make, a, b, angles):
    for t in angles:
        if hits(make(t), (a, b), .1):
            return t
    return None


if __name__ == '__main__':
    bad = {}
    for lift in (0, 10):
        for sw in (-25, -12, 0, 12, 25):
            for tb in range(0, 360, 15):
                q = place(table=tb, lift=lift, swing=sw, r1=112, r2=84)
                for a, b, v, lo, hi in clash(q, h=.4):
                    if (a in NEW or b in NEW) and frozenset((a, b)) not in OWN:
                        bad.setdefault((a, b), (v, lo, hi, (tb, lift, sw)))
    print('unwanted contacts:', bad or 'none')
    # table: turn clockwise (table angle decreasing) from +20; swing: swing clockwise from 0
    t = first_contact(lambda x: place(table=x), 'Table switch', 'Table striker', np.arange(20, -20, -0.25))
    print(f'table: striker reaches the lever at table {t} deg (turning clockwise)')
    back = first_contact(lambda x: place(table=x), 'Table switch', 'Table striker', np.arange(-20, 20, 0.25))
    print(f'table: coming the other way it would hit the lever back at table {back} deg -> blocked sector {back} .. {t} deg')
    s = first_contact(lambda x: place(swing=x), 'Swing switch', 'Arm plate', np.arange(0, -25.01, -0.25))
    print(f'swing: arm plate reaches the lever at swing {s} deg')
    for lift in (0, 10):
        print(f'swing at -25, lift {lift}: contact', [(a, b, round(v, 2)) for a, b, v, *_ in hits(place(swing=-25, lift=lift), ('Swing switch', 'Arm plate', 'Arm side strip 2', 'Arm cover', 'Swing gear', 'Swing motor plate'), .1)])
