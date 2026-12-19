# TwinTips: a low-cost two-probe tester for bare PCBs

**Hardware Hackathon 4.0** · Problem statement 10 (PS10) · Team **Zenith RTOS**:
[Lucky Belel](https://github.com/belellucky-15), [Roshan Castelino](https://github.com/roshan-castelino), [Sunit Dighe](https://github.com/ssdunit), [Soham Aney](https://github.com/sohshri796-cell)

TwinTips is a desktop flying-probe tester for bare PCBs. A turntable turns the board, an arm swings over it, and
two rack-driven, spring-loaded probe tips on the arm touch a pair of pads to check continuity and isolation.
A Glyph RP2040 runs the machine, a small neural network (MLP) judges every touch, and a browser app turns the
board's Gerber files into test targets.

![TwinTips, side view](photos/1_side_view.jpg)

| | |
|---|---|
| **Project page** | **[twin-tips.github.io](https://twin-tips.github.io)**: parts, schematic, 3D models of the board and the machine, demo |
| **Demo video (1–2 min)** | **[youtu.be/uctgtsE0-f4](https://youtu.be/uctgtsE0-f4)** · file: [`videos/TwinTips_demo.mp4`](videos/TwinTips_demo.mp4) (1 min 2 s) |
| **PCB** | KiCad source + Gerbers: [`hardware/control_pcb/`](hardware/control_pcb/) |
| **CAD (STEP)** | [`hardware/cad/step/`](hardware/cad/step/) · Onshape: [Onshape document](https://cad.onshape.com/documents/8d044b2278354db3db060a51/w/5ee12ab7153106cd81131b3d/e/d1b36864c8f16dac78d5330d) |
| **Firmware** | [`firmware/`](firmware/) (C, Pico SDK 2.3.1) · spec: [`docs/firmware_spec.md`](docs/firmware_spec.md) |
| **FirmGen** | chat export and task-list screenshots: [`docs/firmgen/`](docs/firmgen/) |
| **Report / slides** | [`docs/report/TwinTips_report.pdf`](docs/report/TwinTips_report.pdf) · [`docs/presentation/TwinTips_presentation.pdf`](docs/presentation/TwinTips_presentation.pdf) |
| **How to run it** | [Running and testing](#running-and-testing): single pad pairs or the whole board |

## Contents

1. [Problem statement](#problem-statement)
2. [Target users](#target-users)
3. [How it works](#how-it-works)
4. [Repository layout](#repository-layout)
5. [Bill of materials](#bill-of-materials)
6. [Wiring](#wiring)
7. [PCB design files](#pcb-design-files)
8. [CAD files](#cad-files)
9. [Build instructions](#build-instructions)
10. [Running and testing](#running-and-testing)
11. [Firmware](#firmware)
12. [FirmGen](#firmgen)
13. [Photos](#photos)
14. [Demo video](#demo-video)
15. [Current limitations](#current-limitations)

## Problem statement

A freshly made PCB can come back from the fab with broken traces or shorts. A short found after soldering costs far
more to fix than one found on the bare board. Fabs check boards with flying-probe testers, but those cost lakhs of
rupees. So students, hobbyists and small labs check boards by hand with a multimeter, which is slow and makes it
easy to miss a net.

TwinTips does the same job as a flying-probe tester with parts from a college store: four 28BYJ-48 steppers, one
servo, laser-cut acrylic, a few 3D-printed parts and a two-layer control PCB. Store codes and prices for every part
are in the [bill of materials](#bill-of-materials).

## Target users

- Students and makers who order small batches of PCBs and want to check them before soldering.
- College labs and hardware clubs that need a cheap shared tester.
- Small hardware startups testing prototype runs.

## How it works

```
 Gerber zip ──► web app (host/) ──► pad positions + MLP trained in a simulator ──► USB serial ──► Glyph RP2040
                                                                                                    │
     result: CONNECTED / OPEN / RESISTIVE / BAD_CONTACT  ◄── ADC reading through probe A ◄──────────┘
                                                             turntable + arm swing + 2 probe racks + lift servo
```

1. **Load the board.** Open its Gerber zip in the web app. The app finds every test pad and shows its position.
2. **Train.** The app builds the machine with this board in a MuJoCo simulator, simulates about 900 touches and trains
   the MLP classifier in about 15 s. The weights go to the tester over USB.
3. **Align.** *Auto-align* touches two GND pads and works out the board's offset on the turntable.
4. **Measure.** Pick two pads and press **Measure**. The firmware turns the table and swings the arm so both pads lie
   on the probe line, drives each probe rack to its pad and lowers the probes with the servo. It reads the voltage
   across a 2.2 kΩ pull-up and the MLP classifies the touch as CONNECTED, OPEN, RESISTIVE or BAD_CONTACT.
   When the MLP is unsure, the firmware presses harder or touches again (up to 4 touches).
5. **Or test the whole board.** Add the board's netlist (IPC-D-356, exported from KiCad). The app links every pad of
   each net (continuity) and checks every pair of neighbouring nets (shorts), orders the tests for the shortest
   machine time, runs them one after another and reports each open and short by net and pad.

Both probe tips sit on one straight line through the arm pivot, which gives the name *TwinTips* and keeps the
motion maths to two angles and two distances.

## Repository layout

| Folder | Contents |
|---|---|
| [`firmware/`](firmware/) | RP2040 firmware (C, Pico SDK); PC tools for test planning, MLP training and the simulator |
| [`docs/firmware_spec.md`](docs/firmware_spec.md) | Firmware specification given to FirmGen: pins, kinematics, measurement, MLP, USB protocol |
| [`docs/firmgen/`](docs/firmgen/) | FirmGen chat export and task-list / iteration screenshots |
| [`host/`](host/) | Web app: Gerber viewer, pad finder, simulator training, USB control of the tester |
| [`tests/`](tests/) | One test program per motor, calibration tool, firmware protocol check |
| [`hardware/control_pcb/`](hardware/control_pcb/) | Control PCB: KiCad project, schematic, Gerbers, DRC/ERC reports |
| [`hardware/cad/`](hardware/cad/) | Machine CAD: STEP, laser-cut DXFs, 3D-print STL/3MF, parametric source |
| [`hardware/bom/`](hardware/bom/) | Parts list with store codes and prices; screw list with where each screw goes |
| [`docs/report/`](docs/report/) | Technical report: PDF, LaTeX source, Overleaf zip |
| [`docs/presentation/`](docs/presentation/) | Pitch deck: PPTX and PDF |
| [`docs/`](docs/) | Project website (`index.html`, GitHub Pages) |
| [`photos/`](photos/) | Prototype and team photos |
| [`videos/`](videos/) | Short clips of the machine working |

## Bill of materials

Full lists with store codes, prices and what each part is for:
[`hardware/bom/BOM_parts.xlsx`](hardware/bom/BOM_parts.xlsx) (electronics, power, wiring, printed and cut parts) and
[`hardware/bom/BOM_screws.xlsx`](hardware/bom/BOM_screws.xlsx) (95 fasteners, with where each one goes).

| Part | Qty | Used for |
|---|---|---|
| Glyph 2040 (RP2040) board | 1 | Controller, powered from the laptop's USB |
| 28BYJ-48 stepper + ULN2003 driver board | 4 | Turntable, arm swing, two probe racks |
| MG995 servo | 1 | Lifts the arm to lower the probes |
| Control PCB ([`hardware/control_pcb/`](hardware/control_pcb/)) | 1 | Connects everything |
| 2.2 kΩ, 10 kΩ resistors; 2 × 220 µF capacitors; SMBJ5.0A diode; green LED | – | Probe sense circuit, supply filtering, protection, power LED |
| Female / male header strips, 2 × 2-pin screw terminals, 4 × M3 × 8 mm standoffs | – | Sockets for the Glyph and drivers, 5 V and probe inputs, PCB legs |
| Probe tips (male jumper pins) + 5 mm × 10 mm springs | 2 + 2 | Spring-loaded probes |
| Limit switches (optional) | 2 | Table and arm start position |
| 3 mm clear acrylic, laser cut | 28 pieces | Base, turntable, arm, rack stacks, covers |
| PLA, 3D printed | 12 pieces | Table hub, lift tower, lift column, lift gear, 4 motor gears, 4 PCB clamps |
| M2 / M3 / M4 screws, nuts, washers | 95 | See the screw list |
| 5 V, 2 A USB charger | 1 | Motor and servo power |

## Wiring

All motors, the servo and the probes plug into the control PCB. The silkscreen names every connector.

| Function | Glyph GPIO |
|---|---|
| Turntable stepper IN1–IN4 | 12, 13, 4, 7 |
| Arm swing stepper IN1–IN4 | 6, 5, 8, 3 |
| Probe 1 (outer) stepper IN1–IN4 | 21, 20, 29, 28 |
| Probe 2 (inner) stepper IN1–IN4 | 27, 25, 24, 23 |
| Lift servo signal (50 Hz PWM) | 0 |
| Limit switches (optional, to GND): table, swing | 1, 2 |
| Probe sense (ADC0) | 26 |

- **Power:** a 5 V charger into the **5V IN** terminal feeds the motors and the servo only. The Glyph is powered over
  USB from the laptop.
- **Probe circuit:** probe A is pulled up to 3.3 V through 2.2 kΩ and read on ADC0 through a 10 kΩ series resistor;
  probe B is GND. A connected pair pulls the ADC low.
- Step-by-step soldering and wiring: [`hardware/control_pcb/README.md`](hardware/control_pcb/README.md).
  Schematic: [`hardware/control_pcb/schematic.pdf`](hardware/control_pcb/schematic.pdf).

## PCB design files

Designed in **KiCad** (two layers, 84 × 66 mm).

| File | What it is |
|---|---|
| [`ps10_control.kicad_pro`](hardware/control_pcb/ps10_control.kicad_pro), [`.kicad_sch`](hardware/control_pcb/ps10_control.kicad_sch), [`.kicad_pcb`](hardware/control_pcb/ps10_control.kicad_pcb) | KiCad source: project, schematic, layout |
| [`gerbers/`](hardware/control_pcb/gerbers/) | Gerber and drill files |
| [`ps10_control_gerbers.zip`](hardware/control_pcb/ps10_control_gerbers.zip) | The same Gerbers zipped, ready to upload to a PCB fab |
| [`schematic.pdf`](hardware/control_pcb/schematic.pdf) | Schematic as PDF |
| [`reports/`](hardware/control_pcb/reports/) | DRC and ERC reports |
| [`control_pcb_assembled.step`](hardware/cad/step/control_pcb_assembled.step) | 3D model of the assembled board (exported from KiCad) |
| [`tools/`](hardware/control_pcb/tools/) | Python scripts that generated the schematic, placement and routing |

| Top | Bottom |
|---|---|
| ![PCB top](hardware/control_pcb/board_top.png) | ![PCB bottom](hardware/control_pcb/board_bottom.png) |

## CAD files

The machine was designed in Onshape: [Onshape document](https://cad.onshape.com/documents/8d044b2278354db3db060a51/w/5ee12ab7153106cd81131b3d/e/d1b36864c8f16dac78d5330d).

**STEP files** ([`hardware/cad/step/`](hardware/cad/step/)):

| File | Part |
|---|---|
| [`Lift_tower.step`](hardware/cad/step/Lift_tower.step) | Lift tower: guides the column, holds the MG995 |
| [`Lift_column.step`](hardware/cad/step/Lift_column.step) | Lift column with rack, carries the arm |
| [`Lift_gear.step`](hardware/cad/step/Lift_gear.step) | 20-tooth lift gear on the servo horn |
| [`Table_hub.step`](hardware/cad/step/Table_hub.step) | Turntable pivot hub |
| [`Motor_gear.step`](hardware/cad/step/Motor_gear.step) | 18-tooth stepper gear (print 4) |
| [`PCB_clamp.step`](hardware/cad/step/PCB_clamp.step) | Board clamp that slides in the turntable slots (print 4) |
| [`control_pcb_assembled.step`](hardware/cad/step/control_pcb_assembled.step) | Control PCB with its parts |

**Fabrication files:**

- Laser cutting, 3 mm acrylic, all 28 pieces on one 472 × 254 mm sheet:
  [`LASER_ALL_28_PARTS_3mm_acrylic_472x254.dxf`](hardware/cad/LASER_ALL_28_PARTS_3mm_acrylic_472x254.dxf)
  ([preview](hardware/cad/LASER_ALL_28_PARTS_preview.svg)); one DXF per part in [`laser_dxf/`](hardware/cad/laser_dxf/).
- 3D printing (PLA): [`stl/`](hardware/cad/stl/), Bambu Studio plates in [`bambu/`](hardware/cad/bambu/).
- Parametric source: [`model.py`](hardware/cad/model.py) (every part's outline and placement; the simulator builds
  the machine from it). [`probe_math.py`](hardware/cad/probe_math.py) checks the probe kinematics.

| Full machine | Cover off |
|---|---|
| ![CAD, full machine](hardware/cad/preview_full.png) | ![CAD, cover off](hardware/cad/preview_cover_off.png) |

## Build instructions

**Tools:** laser cutter, 3D printer, soldering iron, Windows PC with Python 3.11, Edge or Chrome.

1. **Make the parts.**
   - Laser-cut the one-sheet DXF from 3 mm acrylic.
   - Print the 12 parts from [`hardware/cad/stl/`](hardware/cad/stl/) in PLA (3 walls, 15 % infill, 0.2 mm layers).
   - Order the control PCB: upload [`ps10_control_gerbers.zip`](hardware/control_pcb/ps10_control_gerbers.zip) to a fab
     (2 layers).
2. **Solder the control PCB** as in [`hardware/control_pcb/README.md`](hardware/control_pcb/README.md): headers for the
   Glyph and the four drivers, resistors, capacitors, diode (stripe towards 5V IN), LED, screw terminals.
3. **Assemble the machine** following the CAD and the screw list
   ([`BOM_screws.xlsx`](hardware/bom/BOM_screws.xlsx); sheet 2 says where every screw, nut and washer goes).
4. **Wire it** as in [Wiring](#wiring). Power the motors from a 5 V charger into 5V IN; plug the Glyph into the laptop.
5. **Flash the firmware.** Run `tests\test.cmd` and pick `main` (choice 7). The script installs the Pico SDK 2.3.1,
   Arm GCC and picotool if they are missing, builds the firmware and copies the UF2 to the board.
   Manual build: [`firmware/README.md`](firmware/README.md#4-building-and-flashing).
6. **Check each motor.** `tests\test.cmd`, choices 1–6, one motor at a time ([`tests/README.md`](tests/README.md)).
7. **Calibrate.** Run `tests\calibrate.cmd`:
   home (`H`), set the table and arm zero (`1 Z`, `2 Z`), lift range (`6`, then `B` / `U`), touch height (`5`, `T`),
   save (`S`). Before power-off press `P` (park); after that, `H` is all it needs at the next power-on.
8. **Test a board:** see [Running and testing](#running-and-testing).

## Running and testing

### 1. One-time setup (Windows)

```
git clone https://github.com/roshan-castelino/Hardware_Hackathon4.0_-Twintips-.git
cd Hardware_Hackathon4.0_-Twintips-
python -m venv .venv
.venv\Scripts\pip install -r firmware\tools\requirements.txt
```

Python 3.11 is enough (`numpy`, `pyserial`, `mujoco`). The web app needs **Edge or Chrome** (it talks to the tester
over Web Serial). Flashing needs nothing else: `tests\test.cmd` installs the Pico SDK, Arm GCC and picotool the
first time.

### 2. Flash and check the machine

| Step | Command | What to look for |
|---|---|---|
| Flash a motor test | `tests\test.cmd` → choices 1–6 (`table`, `swing`, `probe1`, `probe2`, `lift`, `pins`) | Only that motor moves, back and forth; `pins` names any GPIO you touch with 3V3 |
| Flash the tester firmware | `tests\test.cmd` → choice 7 (`main`) | Serial window shows the firmware's JSON boot line |
| Check the firmware | `.venv\Scripts\python tests\protocol_check.py` | Every command of [`docs/firmware_spec.md`](docs/firmware_spec.md) answers in the right format |
| Check with motion | `.venv\Scripts\python tests\protocol_check.py --motion` | Homes, moves to two pad pairs, parks |

To flash by hand instead: hold **BOOT** on the Glyph, plug in USB, release, and copy the UF2 onto the `RPI-RP2` drive
(build steps in [`firmware/README.md`](firmware/README.md#4-building-and-flashing)).

### 3. Calibrate (once, and after anyone turns the table or arm by hand)

Run `tests\calibrate.cmd`. Arrow keys move the chosen motor (`1` table, `2` arm, `3` outer probe, `4` inner probe,
`5` lift) and every position is shown live.

1. `H` home.
2. `1`, line the table up with its tape mark, `Z`. `2`, point the arm at the table centre, `Z`.
3. `3` / `4`: measure each probe tip's distance from the arm pivot and enter it with `Z`.
4. `6`: move the servo to its lowest point and press `B`, then its highest and press `U`.
5. `5`: lower the probes until they just touch a board, `T`.
6. `S` saves (on the board, and a copy in `tests/calibration.json`; `L` loads it back).

Before power-off always press `P` (park). At the next power-on, `H` (or **Home** in the web app) is all it needs.

### 4. Start the web app

```
.venv\Scripts\python host\server.py
```

Open http://localhost:8000 in Edge or Chrome. (Opening `host/index.html` directly also works, but without the
per-board model training.)

1. **Open Gerbers:** drop the board's Gerber zip on the page. The app draws the board, lists every test pad with its
   position, and says how to clamp it on the turntable.
2. Wait for **Model updated**: the server builds the machine with this board in MuJoCo, simulates about 900 touches
   and trains the MLP (about 15 s).
3. Clamp the board on the turntable, centred, and press **Connect** (pick the Glyph's COM port). The new model is
   sent to the board.
4. Press **Home**.
5. **Align once per board:** click two GND pads (A, B), press **Auto-align**. It touches around the pads until both
   tips sit centred, then saves the board offset. For a quick visual fix use **Look** and the arrow keys, then
   **Keep as board offset**.

### 5. Test one pad pair

Click two pads on the board (or in the pad list): A, then B. The app greys out pairs the probes can't reach (closer
than 8.6 mm, or outside the reach circle).

- **Move probes** sends the tips above the pads without touching.
- **Measure** touches both pads and shows CONNECTED, OPEN, RESISTIVE or BAD_CONTACT with the resistance, the
  confidence and the number of touches.

### 6. Test the whole board

A full test needs to know which pads belong to which net, and Gerbers don't say. So give the app the board's
**IPC-D-356 netlist**:

- **KiCad:** File → Fabrication Outputs → IPC-D-356 Netlist File, or
  `kicad-cli pcb export ipcd356 -o board.ipc board.kicad_pcb`.
- Other tools (Altium, EasyEDA, Eagle) export IPC-D-356 as well.

Then:

1. Put the `.ipc` file in the Gerber zip, drop it together with the Gerbers, or press **Add netlist** in the
   **Whole-board test** card.
2. The card shows how many pads were matched to the netlist, the number of nets, the planned tests and an estimated
   time. For our control PCB (`hardware/control_pcb/ps10_control.ipc`): 79 pads, 29 nets, 82 tests
   (48 continuity, 34 short checks), about 5 minutes.
   - **Continuity:** for every net, a chain of pad pairs that links all its pads (shortest reachable links).
     Each must read CONNECTED.
   - **Shorts:** for every two nets that come closer than the set distance (default 3 mm), the closest reachable pad
     pair. Each must read OPEN.
   - Pads that can't be paired (too close together or out of reach) are listed as *not testable*.
3. Home and align as above, then press **Test whole board**. Each tested pair turns green (pass), red (fault) or
   amber (unsure) on the board; faults are listed by net and pad, and clicking one shows it. Pairs that came back
   as bad contact are touched again at the end. **Stop** halts after the current touch.
4. The result is one of **BOARD PASSED**, **BOARD FAILED**, or **NO FAULTS FOUND, NOT FULLY TESTED** (some pairs
   unreachable or unsure). **Export report** saves a CSV with every test: nets, pads, coordinates, reading, ohms,
   confidence, touches and verdict.

The board is tested one side at a time: switch **Top / Bottom**, flip the board, align and run again.

### 7. Whole-board test from the command line (optional)

`firmware/tools/host.py` does the same without the browser (same planning code):

```
cd firmware\tools
..\..\.venv\Scripts\python host.py board  ..\..\hardware\control_pcb\ps10_control_gerbers.zip                 # size, clamping, reach
..\..\.venv\Scripts\python host.py pairs  ..\..\hardware\control_pcb\ps10_control.ipc pairs.csv --gerbers ..\..\hardware\control_pcb\ps10_control_gerbers.zip
..\..\.venv\Scripts\python host.py plan   pairs.csv ordered.csv                                              # shortest machine time
..\..\.venv\Scripts\python host.py run    ordered.csv results.csv --port COM5 --home-here
```

`results.csv` has one row per pair with the verdict. Add `--log touches.csv --label-from-expect` on a known-good board
to collect real touches for retraining (`train_classifier.py`, see [`firmware/README.md`](firmware/README.md#7-the-mlp-classifier)).

### 8. Simulator only (no machine)

```
.venv\Scripts\python firmware\sim\sim.py --help
```

Builds the machine from the CAD with a board on the turntable, simulates touches, trains the MLP and tests it on
unseen touches. The web app's server runs this for every board you open.

## Firmware

C on the Pico SDK 2.3.1, one executable `ps10_tester` ([`firmware/src/`](firmware/src/)):

| File | Job |
|---|---|
| [`main.c`](firmware/src/main.c) | USB serial command loop |
| [`hw.c`](firmware/src/hw.c) | Steppers (half-step, ramped), servo PWM, ADC, limit switches, settings in flash |
| [`motion.c`](firmware/src/motion.c) | Kinematics: pad pair → table angle, arm angle, two rack distances |
| [`tester.c`](firmware/src/tester.c) | One measurement: move, lower, sample the ADC, classify, retouch if unsure |
| [`ml/ml.c`](firmware/src/ml/ml.c) | MLP inference (6 inputs, 12 hidden, 4 classes); weights in `model_weights.h` |
| [`config.h`](firmware/src/config.h) | Pins and machine constants |

Serial commands, calibration, the classifier and the full pin and constant tables are documented in
[`firmware/README.md`](firmware/README.md). The specification the firmware must meet is
[`docs/firmware_spec.md`](docs/firmware_spec.md); [`tests/protocol_check.py`](tests/protocol_check.py) checks a build
on the real board against it, command by command.

## FirmGen

The firmware was planned in **FirmGen** (CraftifAI) from the specification
[`docs/firmware_spec.md`](docs/firmware_spec.md), which gives FirmGen the pins, machine constants, calibration layout,
measurement method, MLP layout and the exact USB command protocol that the web app expects.

- **Exported chat:** [`docs/firmgen/`](docs/firmgen/)
- **Task list and iteration history:**

  TODO: add the screenshots, for example
  `![FirmGen task list](docs/firmgen/screenshots/01_task_list.png)` and
  `![FirmGen iterations](docs/firmgen/screenshots/02_iterations.png)`

## Photos

| | |
|---|---|
| ![Side view of the machine](photos/1_side_view.jpg) | ![Top view](photos/2_top_view.jpg) |
| ![Wiring to the control PCB](photos/3_wiring.jpg) | ![Board under test on the turntable](photos/4_board_on_turntable.jpg) |
| ![Probes on the pads](photos/5_probes_on_pads.jpg) | ![Team Zenith RTOS: Lucky Belel, Roshan Castelino, Sunit Dighe, Soham Aney](photos/team.jpg) |

## Demo video

**YouTube: https://youtu.be/uctgtsE0-f4**

[![TwinTips demo video](https://img.youtube.com/vi/uctgtsE0-f4/hqdefault.jpg)](https://youtu.be/uctgtsE0-f4)

Same video in the repo: [`videos/TwinTips_demo.mp4`](videos/TwinTips_demo.mp4) (1 min 2 s): first motion test, calibration, picking two pads in the web app
and the probes moving to them, and auto-align.

Short clips of the machine (in [`videos/`](videos/)):

- [`calibrate.mp4`](videos/calibrate.mp4): calibration with `tests/calibrate.py`
- [`positioning.mp4`](videos/positioning.mp4): moving the probes to pads
- [`auto_align.mp4`](videos/auto_align.mp4): auto-align on two GND pads

## Current limitations

- **Probe positioning error.** The probes land off their pads, and the error grows with the distance from the
  turntable centre. That points to an angle scale or zero error (steps per revolution, table or arm zero) rather
  than a constant shift. Until it is calibrated out, reliable pad-pair measurements need the probes placed by hand.
- **No limit switches fitted.** The table and arm zero are set by eye once and kept by parking before power-off. If
  someone turns the table or arm by hand while it is off, the zero has to be set again.
- **Open-loop steppers.** A 28BYJ-48 that skips steps (stiff rack, weak supply) goes unnoticed, so positions can
  drift. Auto-align corrects the board offset, not lost steps.
- **Pad size.** The design target is about 1 mm accuracy, which suits pads of about 1.5 mm and up, not fine-pitch
  SMD pads.
- **One side at a time.** The probes reach only the top; the board is flipped by hand for the bottom.
- **Reach.** Pads must be at least 8.6 mm apart and inside the probes' reach (boards up to about 85 × 70 mm, clamps
  hold 77 mm).
- **Speed.** A few seconds per pad pair, so a full board takes minutes.
- **Classifier data.** The MLP is trained on simulated touches; logged real touches would make it more reliable.
