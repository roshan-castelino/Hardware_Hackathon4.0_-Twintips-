# PS 10 control board (rev A)

One board for the Glyph 2040, four stepper drivers, the lift servo, two limit switches and the two probes. 84 x 66 mm, two layers. Every part on it is in the venue store.

## Send to the PCB shop
`ps10_control_gerbers.zip`. Two layers, 1.6 mm FR4, 1 oz copper, any colour. Tracks are 0.4 mm or wider with at least 0.25 mm gaps, so any shop can make it.

## Parts to solder
| Mark on board | Part | Store code | Qty |
|---|---|---|---|
| Glyph sockets | Female header, 12 pins and 16 pins | GEC024 | 1 each |
| TABLE, SWING, PROBE 1, PROBE 2 MOTOR | Female header, 6 pins | GEC024 | 4 |
| LIFT SERVO | Male header, 3 pins | GEC025 | 1 |
| SWING LIMIT, TABLE LIMIT, PROBES (small) | Male header, 2 pins | GEC025 | 3 |
| 5V IN, PROBES (large) | 2-pin screw terminal, 5 mm | no code listed | 2 |
| C1, C2 | 220 uF 50 V capacitor, long leg to + | GEE022 | 2 |
| D1 | SMBJ5.0A, stripe towards 5V IN | GEE066 | 1 |
| D2 (5V ON) | 5 mm green LED, short leg to the flat side | GEID003 | 1 |
| R1, R3 | 2.2 k resistor (check: red-red-**red**; the store pack held 2.2 Ω, red-red-gold, which burns the LED). Built here: R1 = two 4.7 k in parallel (2.35 k, `R_PULLUP` in firmware/src/config.h), R3 = one 4.7 k | GEE042 | 2 |
| R2 | 10 k resistor | GEE045 | 1 |

D1 is the only surface-mount part. Solder it first. It absorbs voltage spikes, and it shorts the charger instead of letting the motors burn if 5 V is wired backwards.

## Wiring
- **5V IN:** 5 V 2 A USB-A phone charger > USB male connector > red wire to +, black wire to -. Check + and - with a meter first.
- **Glyph 2040:** plug it in with its USB socket at the board edge marked USB END. Its power comes from the laptop. Do not wire its USB or BAT pins to 5V IN.
- **Each stepper driver:** six male-to-female jumpers. IN1 to IN1, IN2 to IN2, IN3 to IN3, IN4 to IN4, +5V to +, GND to -.
- **Servo:** plug in directly. Orange to SIG, red to 5V, brown to GND.
- **Limit switches:** use the COM and NO tabs (the firmware reads a low pin as pressed). Not NC: then the switch reads "pressed" whenever it is not pressed. A broken wire reads "not pressed", so HOME gives up with an error after about one turn.
- **Probes:** a male-to-female jumper wire can be the probe. Its socket end plugs on the small PROBES pins and its metal pin touches the pad. Bare wire can go in the screw terminal instead. Use one or the other.

## Pins for the code
| Job | GPIO |
|---|---|
| Table motor IN1-IN4 | 12, 13, 4, 7 |
| Swing motor IN1-IN4 | 6, 5, 8, 3 |
| Probe 1 motor IN1-IN4 | 21, 20, 29, 28 |
| Probe 2 motor IN1-IN4 | 27, 25, 24, 23 |
| Servo | 0 (the Glyph's LED shares this pin and will glow) |
| Swing limit, table limit | 2, 1 (turn on the internal pull-up) |
| Probe reading | 26 (A0). Near 0 V = connected, near 3.3 V = open |

All 20 side pins are used. The same table works on a breadboard if the PCB is late.

## First power-up
1. With nothing plugged in, check there is no short between + and - at 5V IN.
2. Connect only the charger. The green LED lights, and +5V to GND reads about 5 V at each motor socket.
3. Unplug it. Fit the Glyph and connect only the laptop. Touch the probes together: A0 should drop from about 3.3 V to near 0 V.
4. Add one motor at a time, then the servo last.

## Change the board
Edit `tools/design.py` or `tools/silk.py`, then run `bash tools/build.sh`. This overwrites the KiCad files, so do not mix it with changes made by hand in KiCad.
