"""PS10 bare-PCB tester control board: single source of truth for schematic + PCB.
P(ref, symbol, value, footprint, {pin: net}, pcb=(x, y, rot), sch=(x, y), code)   net None = no-connect"""
W, H = 84.0, 66.0
R = 'Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal'
CP = 'Capacitor_THT:CP_Radial_D10.0mm_P5.00mm'
HD = 'Connector_PinHeader_2.54mm:PinHeader_1x%02d_P2.54mm_Vertical'
SK = 'Connector_PinSocket_2.54mm:PinSocket_1x%02d_P2.54mm_Vertical'
SCR = 'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2_1x02_P5.00mm_Horizontal'
PARTS = []; CODE = {}
def P(ref, sym, val, fp, nets, pcb, sch, code=''):
    if isinstance(nets, (list, tuple)):
        nets = {str(i + 1): n for i, n in enumerate(nets)}
    PARTS.append(dict(ref=ref, sym=sym, val=val, fp=fp, nets=nets, pcb=pcb, sch=sch)); CODE[ref] = code
G, V5, V3 = 'GND', '+5V', '+3V3'
GX, GY = 31.84, 22.0                 # Glyph pin 1 (SCL). Rows are 20.32 mm apart, USB end at the bottom edge
# --- 5 V motor supply
P('J1', 'Connector:Screw_Terminal_01x02', '5V IN', SCR, [V5, G], (33, 6, 180), (30, 45), '2-pin screw terminal')
P('D1', 'Device:D_Zener', 'SMBJ5.0A', 'Diode_SMD:D_SMB_Handsoldering', [V5, G], (43.5, 8, 0), (55, 45), 'GEE066')
P('C1', 'Device:C_Polarized', '220uF 50V', CP, [V5, G], (54.5, 8, 0), (72, 45), 'GEE022')
P('C2', 'Device:C_Polarized', '220uF 50V', CP, [V5, G], (21, 18, 270), (90, 45), 'GEE022')
P('R3', 'Device:R', '2.2k', R, [V5, 'PWR_LED'], (21.5, 4, 180), (108, 45), 'GEE042')
P('D2', 'Device:LED', '5V ON green', 'LED_THT:LED_D5.0mm', [G, 'PWR_LED'], (14.5, 10.5, 0), (126, 45), 'GEID003')
# --- controller sockets
L = ['PROBE1_IN1', 'PROBE1_IN2', 'PROBE1_IN3', 'PROBE1_IN4', 'PROBE2_IN1', 'SENSE', 'PROBE2_IN2', 'PROBE2_IN3', 'PROBE2_IN4', None, None, None]
RR = [G, 'TABLE_IN1', 'TABLE_IN2', 'TABLE_IN3', 'TABLE_IN4', 'SWING_IN1', 'SWING_IN2', 'SWING_IN3', 'SWING_IN4', 'LIM_SWING', 'LIM_TABLE', 'SERVO', G, V3, V3, None]
LN = ['SCL GPIO21', 'SDA GPIO20', 'A3 GPIO29', 'A2 GPIO28', 'A1 GPIO27', 'A0 GPIO26', 'D25', 'D24', 'D23', 'USB 5V', 'EN', 'BAT']
RN = ['GND', 'TX GPIO12', 'RX GPIO13', 'MI GPIO4', 'MO GPIO7', 'SCK GPIO6', 'D5', 'D8', 'D3', 'D2', 'D1', 'D0 + LED', 'GND', '3V3', '3V3', 'RST']
P('J2', 'Connector:Conn_01x12_Socket', 'GLYPH 2040 LEFT', SK % 12, L, (GX, GY, 0), (60, 110), 'GEC024')
P('J3', 'Connector:Conn_01x16_Socket', 'GLYPH 2040 RIGHT', SK % 16, RR, (GX + 20.32, GY, 0), (135, 115), 'GEC024')
# --- stepper driver sockets: IN1 IN2 IN3 IN4 + -
for ref, n, x, y, sx, sy in (('J4', 'TABLE', 70, 20, 200, 45), ('J5', 'SWING', 70, 39.5, 255, 45), ('J6', 'PROBE1', 11, 20, 200, 80), ('J7', 'PROBE2', 11, 39.5, 255, 80)):
    P(ref, 'Connector:Conn_01x06_Socket', n + ' MOTOR', SK % 6, [f'{n}_IN{k}' for k in (1, 2, 3, 4)] + [V5, G], (x, y, 0), (sx, sy), 'GEC024')
# --- servo, limit switches
P('J8', 'Connector:Conn_01x03_Pin', 'LIFT SERVO', HD % 3, ['SERVO', V5, G], (70, 8, 0), (200, 120), 'GEC025')
P('J9', 'Connector:Conn_01x02_Pin', 'SWING LIMIT', HD % 2, ['LIM_SWING', G], (62, 45, 0), (255, 112), 'GEC025')
P('J10', 'Connector:Conn_01x02_Pin', 'TABLE LIMIT', HD % 2, ['LIM_TABLE', G], (62, 54, 0), (255, 130), 'GEC025')
# --- probes
P('R1', 'Device:R', '2.2k', R, [V3, 'PROBE_A'], (27, 50.8, 180), (60, 165), 'GEE042')
P('R2', 'Device:R', '10k', R, ['PROBE_A', 'SENSE'], (16.5, 35.5, 0), (90, 165), 'GEE045')
P('J11', 'Connector:Screw_Terminal_01x02', 'PROBES', SCR, ['PROBE_A', G], (14.5, 60, 0), (120, 165), '2-pin screw terminal')
P('J12', 'Connector:Conn_01x02_Pin', 'PROBES', HD % 2, ['PROBE_A', G], (25.5, 58.5, 0), (150, 165), 'GEC025')
for i, (x, y) in enumerate([(4, 4), (80, 4), (4, 62), (80, 62)]):
    P(f'H{i+1}', 'Mechanical:MountingHole', 'M3', 'MountingHole:MountingHole_3.2mm_M3', {}, (x, y, 0), (200 + 14 * i, 155))
FLAGS = [(G, 30, 190), ('+5V', 50, 190), ('+3V3', 75, 190)]
NOTES = [(15, 25, '5 V MOTOR SUPPLY (FROM CHARGER)'), (40, 80, 'GLYPH 2040 SOCKETS (GLYPH IS POWERED BY LAPTOP USB)'), (180, 25, 'STEPPER DRIVER BOARDS (ULN2003)'), (180, 102, 'LIFT SERVO AND LIMIT SWITCHES'),
         (40, 148, 'PROBES: CONNECTED = NEAR 0 V, OPEN = NEAR 3.3 V'), (15, 180, 'POWER FLAGS'), (180, 146, 'MOUNTING HOLES')]
WIDTH = {'+5V': 2.0, '+3V3': 0.6}
