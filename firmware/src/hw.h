// Hardware drivers: 28BYJ-48 steppers, MG995 lift servo, probe voltage (ADC).
#pragma once
#include "config.h"
#include <stdint.h>
#include <stdbool.h>

// ============================================================ steppers
// 28BYJ-48 through a ULN2003 board, half-step drive.

typedef struct {
    uint8_t pins[4];
    int32_t pos;        // logical half-steps since homing
    uint8_t phase;      // 0..7 in the half-step table
    const float *dir;   // points at the calibrated direction (+1 / -1) in g_set
    uint16_t min_us;    // this motor never steps faster than one half-step per min_us (0 = no limit)
} stepper_t;

void stepper_init(stepper_t *m, uint8_t in1, uint8_t in2, uint8_t in3, uint8_t in4, const float *dir);
void stepper_step(stepper_t *m, int d);          // one logical half-step, d = +1 or -1
void stepper_release(stepper_t *m);              // all coils off (no holding torque, no heat)

// Move several motors together so they start and finish at the same time, with a simple ramp.
// stop(i) may be NULL; when it returns true the move ends early (used for limit switches).
void steppers_move(stepper_t *const m[], const int32_t target[], int n, bool (*stop)(void));

// ============================================================ lift servo
// MG995 lift servo on GPIO0, 50 Hz PWM. Lift 0 mm = arm lowest, 10 mm = highest.
void servo_init(void);
void servo_set_us(float us);
float servo_get_us(void);      // last pulse, -1 before the first
void servo_raw(float us);      // raw pulse for calibration (SERVO command)
void lift_set(float mm);       // moves and waits for the servo to settle
float lift_get(void);          // last commanded lift, -1 before the first command

// ============================================================ probe measurement
// Probe measurement. PROBE_A has R_PULLUP (config.h) to 3V3, the other probe is GND, so the voltage at PROBE_A is
// V = 3.3 * R / (R + R_PULLUP) for a resistance R between the two pads: ~0 V connected, ~3.3 V open.

// The feature vector is the interface between the firmware and the machine-learning tools.
// Keep this order in step with FEATURES in tools/train_classifier.py.
enum { F_V_MEAN, F_V_STD, F_V_MIN, F_V_MAX, F_V_DRIFT, F_LOG10_R, FEAT_COUNT };
typedef struct { float f[FEAT_COUNT]; float r_ohm; } features_t;

void probe_init(void);
void probe_measure(features_t *out);   // MEAS_SAMPLES ADC readings -> features
