# Motor tests

One small program per motor. Flash one and that motor alone moves back and forth, over and over, until you switch
off. Every other motor stays off. Moves use the main firmware's speeds and stay well inside the machine's travel.

| # | Name | Motor | What it does, over and over |
|---|---|---|---|
| 1 | `table` | turntable stepper | quarter turn one way, back past the start a quarter turn the other way, back to the start |
| 2 | `swing` | arm swing stepper | +10°, −10°, back to the start (the arm can go ±25°). Stops at once if the swing limit switch is pressed |
| 3 | `probe1` | probe 1 rack stepper | +15 mm, −15 mm, back to the start (travel is 62..138 mm) |
| 4 | `probe2` | probe 2 rack stepper | as probe 1 |
| 5 | `lift` | MG995 lift servo | mid-lift (5 mm), two small ±2 mm moves, then slowly 0 → 10 → 5 mm |
| 6 | `pins` | pin finder | every pin an input (nothing moves). Touch the Glyph 3V3 pin to another pin with a jumper wire: the screen names its GPIO, and the driver LED on that line lights if the signal reaches the driver |
| 7 | `main` | – | the real tester firmware, for when the tests are done |

**Calibration (after `main` is flashed):** double-click `calibrate.cmd`. Arrow keys move the chosen motor (1 table,
2 arm, 3 outer probe, 4 inner probe, 5 lift) and every position is shown live. `H` homes, `Z` sets the table / arm
origin where it is (0 deg) or a probe to the distance you measured, `T` stores the lift touch height, `S` saves
(on the board, plus a copy on the laptop in `tests/calibration.json`; `L` loads that copy back onto the board).
Before power-off press `P` (or **Park** in the web app): table and arm go back to exactly 0 deg and the motors switch off.
Next power-on, `H` (or **Home**) is all it needs: no `1 Z` / `2 Z`, as long as nobody turns the table or arm by hand meanwhile.
Lift range: `6` moves the servo pulse directly; at the lowest point press `B`, at the highest `U`, so `LIFT 0` and
`LIFT 10` are your machine's real ends. The lift now ramps at 10 mm/s instead of jumping.
Close the web app's connection first: one program per port.

## Files

```
tests/
  test.cmd        double-click (menu), or: test.cmd table | swing | probe1 | probe2 | lift | pins | main
  setup.cmd       only checks / installs the build tools
  test.ps1        what test.cmd runs: set up, build, flash, show the board's messages
  setup.ps1       Pico SDK 2.3.1 + TinyUSB, Arm GCC 14.2, picotool, CMake, Ninja
  motors/         motor_test.c (one source, TEST_MOTOR picks the motor) and its CMakeLists.txt
  uf2/            ready-made test files, if you'd rather copy them by hand
```

## Once: the build tools

Double-click **`tests\setup.cmd`**. Each line should end `[ok]`:
```
  [ok] CMake + Ninja
  [ok] Pico SDK 2.3.1
  [ok] Arm GCC 14.2
  [ok] picotool 2.3.1
```
On this PC everything is already installed. On another PC it downloads what is missing into
`%USERPROFILE%\.pico-sdk` (about 400 MB, once; needs internet and Git for Windows) and CMake/Ninja into `.venv`.
`test.cmd` runs this check by itself every time, so you can also skip straight to the tests.

## Every test, the same 6 steps

1. **5 V motor supply OFF.** Take the test board off the turntable.
2. **Set the part by hand** (see the table below). Nothing is homed: every move counts from where the part is when
   the board starts.
3. **Plug the Glyph into the laptop** by USB.
4. **Run the test:** double-click `tests\test.cmd` and type its number, or in a terminal:
   ```
   tests\test.cmd table
   ```
   It builds, switches the Glyph to its boot drive by itself, copies the file and waits for the board to restart.
   The very first time, or if the Glyph runs something else, it asks you to **hold BOOT and replug the USB**: do
   that and it carries on.
5. **Switch the 5 V supply ON** when it says so. The motor starts about 3 s after the board restarts. The window
   shows what the board is doing, for example `TABLE motor, cycle 1: +90 deg (should go anticlockwise, seen from above)`.
6. **Watch, then switch the 5 V OFF** and press **Ctrl+C**. Go on with the next test.

| Test | Before you start (5 V off) | It passes if |
|---|---|---|
| 1 table | nothing to set; the table may turn freely | turns a quarter turn each way smoothly, ends at the same spot every cycle (mark the rim with tape) |
| 2 swing | push the arm by hand to point at the turntable centre | swings ±10° without catching, ends straight again every cycle |
| 3 probe1 | slide probe 1's rack to the middle of its travel (tip ~100 mm from the arm pivot) | moves ±15 mm without jamming, ends at the same spot |
| 4 probe2 | the same for probe 2 | the same |
| 5 lift | nothing; keep fingers away from the column | goes up and down smoothly, no buzzing or straining at 0 mm or 10 mm |

**Direction:** the first move of every cycle is the positive one. It should be: table and arm **anticlockwise**
seen from above, probe tips **away from the pivot**. Write down any that go the other way; it's no fault: after
flashing `main`, send `SET dir_table -1` (or `dir_swing`, `dir_probe1`, `dir_probe2`) and `SAVE` from the web app.

**When all five pass:** `tests\test.cmd main` puts the tester firmware back.

## What a fault looks like

| You see | Likely cause |
|---|---|
| Nothing moves, the driver board's LEDs stay dark | 5 V supply off, or the cable is in the wrong motor header on the control PCB |
| Driver LEDs flash but the motor doesn't turn | motor plug not fully in the driver board, or a gear is jammed |
| The motor hums or shakes in place | one of the 4 driver inputs isn't connected: check that cable |
| It doesn't come back to the same spot | it is skipping: something binds, or the 5 V supply is too weak |
| Swing test stops at once with `STOPPED: the swing limit switch reads pressed` | the switch is wired COM + NC: move the wire to NO |
| Servo jitters, or the board restarts | the servo draws more than the supply gives: power it from the 5 V motor supply, not USB |
| Servo strains or buzzes at 0 mm or 10 mm | its gear meets the rack at a different angle than assumed. Switch off, note the µs value printed where it hit, refit the gear or change `servo_us_at_0` later |
| `no RPI-RP2 drive appeared` | hold BOOT while plugging in the USB, and use a data cable (some are power only) |
| `... failed (exit 1)` during the build | send the lines above it to whoever keeps the code |

## By hand, without the script

Hold BOOT, plug in, and copy a file from `tests\uf2\` onto the **RPI-RP2** drive. Build them yourself with
`cmake -S tests/motors -B tests/build -G Ninja` and `cmake --build tests/build` once the SDK is set up.
