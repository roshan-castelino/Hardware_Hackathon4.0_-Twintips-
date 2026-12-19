"""Turntable angle, arm swing and probe distances for one pad pair. Both probe tips are on one line through the arm pivot.
Pads are (x, y) in mm from the turntable centre, with the arm pivot 100 mm away along +x. Angles are in degrees, anticlockwise from above."""
from math import atan2, asin, cos, degrees, hypot
S, RMIN, RMAX, GAP, SWING = 100.0, 62.0, 138.0, 8.6, 25.0
def solve(A, B):
    """Returns (table, swing, r_A, r_B), or None if this pair can't be reached."""
    L = hypot(B[0] - A[0], B[1] - A[1])
    if L < GAP: return None                                   # probe noses would touch
    for a, b, swap in ((A, B, False), (B, A, True)):          # a = pad nearer the pivot
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        swing = asin(-(a[0] * uy - a[1] * ux) / S)            # how far the pad line misses the table centre
        near = S * cos(swing) + a[0] * ux + a[1] * uy; far = near + L
        table = (180 + degrees(swing) - degrees(atan2(uy, ux))) % 360
        if abs(degrees(swing)) <= SWING and near >= RMIN and far <= RMAX: return (table, degrees(swing), far, near) if swap else (table, degrees(swing), near, far)
    return None
if __name__ == '__main__': print(solve((-10, 5), (20, -8)))
