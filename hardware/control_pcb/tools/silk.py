"""Silkscreen: what plugs in where, and the name of every pin."""
from design import LN, RN, GX, GY
def apply(b, text, K, mm, V, OX, OY):
    for f in b.GetFootprints(): f.Reference().SetVisible(False)
    def col(x, y, names, just=1, size=.9):
        for i, n in enumerate(names): text(n, x, y + 2.54 * i, size, 0, just)
    M = ['IN1', 'IN2', 'IN3', 'IN4', '+5V', 'GND']
    for t, y in (('PROBE 1 MOTOR', 20), ('PROBE 2 MOTOR', 39.5)): text(t, 4, y + 6.35, 1, 90); col(9.2, y, M, 2)
    for t, y in (('TABLE MOTOR', 20), ('SWING MOTOR', 39.5)): text(t, 77.6, y + 6.35, 1, 270); col(71.8, y, M)
    text('5V IN', 30.5, 15.2, 1.2); text('MOTORS ONLY', 30.5, 17.2, .8); text('+', 33, 13, 1.5); text('-', 28, 13, 1.5)
    text('5V ON', 11.6, 14.6, .9); text('R3 2.2k', 16.4, 4, .8)
    text('C1 220uF', 57, 14.6, .9); text('C2 220uF', 21, 27, .9); text('D1 SMBJ5.0A', 43.5, 11.6, .9)
    text('LIFT SERVO', 68.5, 5.2, 1); col(71.8, 8, ['SIG orange', '5V red', 'GND brown'], 1, .8)
    text('SWING LIMIT', 60.6, 42.2, .8); text('TABLE LIMIT', 60.6, 51.2, .8)
    text('R1 2.2k', 21.9, 50.8, .8); text('R2 10k', 21.6, 35.5, .8)
    text('P1', 14.5, 53.8, .9); text('P2', 19.5, 53.8, .9)
    text('PROBES', 26.2, 55.8, .8); col(27.1, 58.5, ['1', '2'], 1, .9)
    col(GX + 1.9, GY, [n.split()[0] for n in LN], 1, .8); col(GX + 18.4, GY, [n.split()[0] for n in RN], 2, .8)
    text('GLYPH', 42, 30, 2.2); text('2040', 42, 33.2, 2.2); text('USB END', 42, 62, 1.2); text('THIS WAY', 42, 64, 1)
    text('PS10 PCB TESTER', 65, 60.6, 1); text('CONTROL REV A', 65, 62.6, .9)
    B = K.B_SilkS
    text('PS10 BARE-PCB TESTER CONTROL BOARD REV A', 42, 11.5, 1, 0, 0, B)
    text('5V IN POWERS MOTORS AND SERVO ONLY', 42, 13.9, 1, 0, 0, B); text('GLYPH 2040 IS POWERED BY LAPTOP USB', 42, 16.3, 1, 0, 0, B)
