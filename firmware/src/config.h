// PS10 tester: pins, machine constants, calibrated settings, flash storage.
#pragma once
#include <stdbool.h>
#include <stdint.h>

// ============================================================ pins and constants
// PS10 bare-PCB tester firmware: pins and machine constants.
// Pins come from the control PCB (hardware/control_pcb/tools/design.py) and the Glyph RP2040 pinout,
// where every "Dn" label is GPIO n.

// ---------------- pins ----------------
// Stepper driver sockets J4..J7 (ULN2003 boards), IN1..IN4
#define PIN_TABLE_IN1   12   // TX
#define PIN_TABLE_IN2   13   // RX
#define PIN_TABLE_IN3    4   // MI
#define PIN_TABLE_IN4    7   // MO
#define PIN_SWING_IN1    6   // SCK
#define PIN_SWING_IN2    5   // D5
#define PIN_SWING_IN3    8   // D8
#define PIN_SWING_IN4    3   // D3
#define PIN_PROBE1_IN1  21   // SCL
#define PIN_PROBE1_IN2  20   // SDA
#define PIN_PROBE1_IN3  29   // A3 (used as a plain GPIO)
#define PIN_PROBE1_IN4  28   // A2 (used as a plain GPIO)
#define PIN_PROBE2_IN1  27   // A1 (used as a plain GPIO)
#define PIN_PROBE2_IN2  25   // D25
#define PIN_PROBE2_IN3  24   // D24
#define PIN_PROBE2_IN4  23   // D23
#define PIN_SERVO        0   // D0, also the Glyph's on-board LED (it will glow with the servo pulses)
#define PIN_LIM_SWING    2   // D2, switch to GND, internal pull-up
#define PIN_LIM_TABLE    1   // D1, switch to GND, internal pull-up
#define PIN_SENSE       26   // A0 = ADC0. PROBE_A -> 10k -> here. PROBE_A has R_PULLUP to 3V3; the other probe is GND
#define SENSE_ADC_INPUT  0

// ---------------- probe circuit ----------------
#define VREF            3.3f      // ADC reference = 3V3 rail
#define R_PULLUP        2350.0f   // R1 on the control PCB: two 4.7k in parallel (the "2.2k" pack was 2.2 ohm). Put your meter reading here
#define ADC_MAX         4095.0f

// ---------------- mechanics (from hardware/cad/model.py) ----------------
#define GEAR_MODULE       1.5f
// half-steps per motor output turn is a calibrated setting (steps_per_rev): the 28BYJ-48 gearbox is really
// 63.68:1, so about 4076, not the 4096 often quoted. 0.5% matters: it is ~0.6 mm at a pad after half a table turn.
#define TABLE_RATIO       (18.0f / 78.0f)   // motor gear 18T -> turntable 78T
#define SWING_RATIO       (18.0f / 60.0f)   // motor gear 18T -> swing sector 60T
#define RACK_MM_PER_REV   (3.14159265f * GEAR_MODULE * 18.0f)   // 84.823 mm per motor turn
#define LIFT_MM_PER_DEG   (3.14159265f * GEAR_MODULE * 20.0f / 360.0f) // 20T servo gear: 0.2618 mm per servo degree

#define ARM_PIVOT_MM      100.0f    // turntable centre to arm pivot
#define R_MIN_MM           62.0f    // probe tip distance from the pivot, travel limits
#define R_MAX_MM          138.0f
#define PROBE_GAP_MM        8.6f    // closest the two probe noses may come
#define SWING_MAX_DEG      25.0f
#define LIFT_MAX_MM        10.0f

// ---------------- motion ----------------
#define STEP_US_FAST       1200     // fastest half-step period that 28BYJ-48 at 5 V keeps reliably
#define STEP_US_SLOW       3000     // start/stop period (simple linear ramp in between)
#define HOVER_MM           1.5f     // fine-tune height: tips this far above the touch height
#define PROBE_STEP_US      2400     // probe racks at half speed: twice the torque margin, so they don't skip steps
#define RAMP_STEPS          200
#define HOME_MAX_TABLE_STEPS  ((int)(4096 / TABLE_RATIO * 1.05f))           // a bit more than one table turn
#define HOME_MAX_SWING_STEPS  ((int)(4096 / SWING_RATIO * 60.0f / 360.0f))  // more than the whole +-25 deg swing
#define PARK_R2_MM         R_MIN_MM                    // after homing: inner probe as far in as moves allow (62 mm)
#define PARK_R1_MM         (R_MIN_MM + PROBE_GAP_MM + 0.4f)   // outer probe just behind it (71 mm): both ~2-3 mm out from their stops
#define HOME_PROBE_TRAVEL_MM  90.0f // drive this far against the stop (28BYJ-48 just skips, harmless)
#define SERVO_SETTLE_MS     250
#define LIFT_SPEED_MM_S     10.0f   // the lift ramps at this speed instead of jumping: smooth, gentle touches
#define LIFT_STEP_MS          5
#define SERVO_US_MIN        400.0f  // raw pulse limits (SERVO command, lift calibration). MG995: listen for buzzing at the ends
#define SERVO_US_MAX       2600.0f
#define TOUCH_SETTLE_MS     120

// ---------------- measurement ----------------
#define MEAS_SAMPLES        64
#define MEAS_SAMPLE_US      20
#define MAX_ATTEMPTS         4      // most touches per pad pair (retried while the MLP is unsure)

#define FW_VERSION "ps10-fw 0.1"

// ============================================================ calibrated settings (SET / GET, main.c)
// Values that are calibrated on the real machine. Changed with "SET name value", kept in flash with "SAVE".

typedef struct {
    // stepper direction: +1 or -1 so that a positive logical move goes the way the code expects
    // (table: anticlockwise seen from above; swing: anticlockwise; probes: tip away from the pivot)
    float dir_table, dir_swing, dir_probe1, dir_probe2;
    float steps_per_rev;     // half-steps per 28BYJ-48 output turn (about 4075.8; check yours, see README)
    float table_home_deg;    // turntable angle when its limit switch closes
    float swing_home_deg;    // arm angle when its limit switch closes (homing turns towards negative)
    float home_r1_mm;        // probe 1 tip distance when driven home: its nose rests against probe 2's nose
    float home_r2_mm;        // probe 2 tip distance when driven home: its nose rests against the arm front
    float lift_touch_mm;     // lift height where the probe pins just touch the test board
    float lift_press_mm;     // extra travel below touch, compresses the probe springs
    float lift_clear_mm;     // travel height
    float servo_us_at_0;     // servo pulse for lift = 0 mm
    float servo_us_per_deg;  // MG995: about 11.1 us per degree
    float board_dx_mm;       // test board origin, measured from the turntable centre at table angle 0
    float board_dy_mm;
    // added 2026-12-19, kept at the END so settings saved by older firmware still load (main.c persist_load)
    float probe1_scale;      // outer probe: real mm / firmware mm. Fixes an offset that grows with distance (rack/gear pitch)
    float probe_backlash_mm; // probes always finish a move going OUTWARD, after first going this far past the target
                             // inward: the gear/gearbox play is then always taken up the same way. 0 = off, max 2
} settings_t;
#define SETTINGS_V1_FLOATS 16   // how many floats settings_t had before probe1_scale was added
#define BACKLASH_MAX_MM    2.0f // more would push probe 2 into its stop (59.7) when it goes to 62

extern settings_t g_set;

void settings_defaults(settings_t *s);
bool settings_set(const char *name, float value);     // false if the name is unknown
void settings_print(void);                            // one JSON line

// ============================================================ flash storage (SAVE, main.c)
// Settings live in the last 4 KB sector of flash, so they survive power-off
// and re-flashing a new UF2 (the UF2 never reaches that far).
bool persist_load(void);   // false if nothing valid is stored (first boot, or the layout changed)
void persist_save(void);
