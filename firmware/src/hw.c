// Hardware drivers: 28BYJ-48 steppers, MG995 lift servo, probe voltage (ADC).
#include "hw.h"
#include "pico/stdlib.h"
#include "hardware/pwm.h"
#include "hardware/adc.h"
#include <stdlib.h>
#include <math.h>

// ============================================================ steppers
static const uint8_t HALF[8][4] = {{1,0,0,0},{1,1,0,0},{0,1,0,0},{0,1,1,0},{0,0,1,0},{0,0,1,1},{0,0,0,1},{1,0,0,1}};

static void apply(stepper_t *m) { for (int i = 0; i < 4; i++) gpio_put(m->pins[i], HALF[m->phase][i]); }

void stepper_init(stepper_t *m, uint8_t in1, uint8_t in2, uint8_t in3, uint8_t in4, const float *dir) {
    uint8_t p[4] = {in1, in2, in3, in4};
    for (int i = 0; i < 4; i++) { m->pins[i] = p[i]; gpio_init(p[i]); gpio_set_dir(p[i], GPIO_OUT); gpio_put(p[i], 0); }
    m->pos = 0; m->phase = 0; m->dir = dir; m->min_us = 0;
}

void stepper_step(stepper_t *m, int d) {
    int phys = (*m->dir < 0) ? -d : d;
    m->phase = (uint8_t)((m->phase + 8 + phys) & 7);
    m->pos += d;
    apply(m);
}

void stepper_release(stepper_t *m) { for (int i = 0; i < 4; i++) gpio_put(m->pins[i], 0); }

void steppers_move(stepper_t *const m[], const int32_t target[], int n, bool (*stop)(void)) {
    int32_t delta[8], err[8], longest = 0;
    for (int i = 0; i < n; i++) {
        delta[i] = target[i] - m[i]->pos;
        if (labs(delta[i]) > longest) longest = labs(delta[i]);
        err[i] = 0;
        apply(m[i]);                       // re-energise at the current phase before moving
    }
    uint32_t floor_us = 0;                 // slow the whole move down so no motor steps faster than its min_us
    for (int i = 0; i < n; i++)
        if (longest && m[i]->min_us) {
            uint32_t f = (uint32_t)((uint64_t)m[i]->min_us * labs(delta[i]) / longest);
            if (f > floor_us) floor_us = f;
        }
    for (int32_t k = 0; k < longest; k++) {
        if (stop && stop()) break;
        for (int i = 0; i < n; i++) {      // Bresenham: every motor gets its share of steps
            err[i] += labs(delta[i]);
            if (err[i] >= longest) { err[i] -= longest; stepper_step(m[i], delta[i] > 0 ? 1 : -1); }
        }
        int32_t edge = k < longest - k ? k : longest - k;            // distance to the nearer end of the move
        uint32_t us = edge >= RAMP_STEPS ? STEP_US_FAST
                    : STEP_US_SLOW - (uint32_t)((STEP_US_SLOW - STEP_US_FAST) * edge / RAMP_STEPS);
        sleep_us(us > floor_us ? us : floor_us);
    }
}

// ============================================================ lift servo
static float g_lift = -1, g_us = -1;      // last lift (mm) and pulse (us); -1 = not set yet

void servo_init(void) {
    gpio_set_function(PIN_SERVO, GPIO_FUNC_PWM);
    uint slice = pwm_gpio_to_slice_num(PIN_SERVO);
    pwm_set_clkdiv(slice, 125.0f);       // 125 MHz / 125 = 1 MHz: one count per microsecond
    pwm_set_wrap(slice, 19999);          // 20 ms period = 50 Hz
    pwm_set_enabled(slice, true);
}

static float clamp_us(float us) { return us < SERVO_US_MIN ? SERVO_US_MIN : us > SERVO_US_MAX ? SERVO_US_MAX : us; }

void servo_set_us(float us) {
    g_us = clamp_us(us);
    pwm_set_gpio_level(PIN_SERVO, (uint16_t)g_us);
}

float servo_get_us(void) { return g_us; }

void servo_raw(float us) { servo_set_us(us); g_lift = -1; }   // calibration: the lift height is unknown until the next LIFT

// 0 mm = servo_us_at_0 (bottom), 10 mm = the top: both found with tests/calibrate.py (B and U). Ramps, never jumps.
void lift_set(float mm) {
    if (mm < 0) mm = 0;
    if (mm > LIFT_MAX_MM) mm = LIFT_MAX_MM;
    float target = clamp_us(g_set.servo_us_at_0 + mm / LIFT_MM_PER_DEG * g_set.servo_us_per_deg);
    if (g_us >= 0) {
        float step = LIFT_SPEED_MM_S * fabsf(g_set.servo_us_per_deg) / LIFT_MM_PER_DEG * LIFT_STEP_MS / 1000.0f;
        if (step < 0.5f) step = 0.5f;
        while (fabsf(target - g_us) > step) { servo_set_us(g_us + (target > g_us ? step : -step)); sleep_ms(LIFT_STEP_MS); }
    }
    servo_set_us(target);
    if (mm != g_lift) sleep_ms(SERVO_SETTLE_MS);
    g_lift = mm;
}

float lift_get(void) { return g_lift; }

// ============================================================ probe measurement
void probe_init(void) {
    adc_init();
    adc_gpio_init(PIN_SENSE);
    adc_select_input(SENSE_ADC_INPUT);
}

void probe_measure(features_t *out) {
    float v[MEAS_SAMPLES], sum = 0, mn = 99, mx = -99;
    adc_select_input(SENSE_ADC_INPUT);
    for (int i = 0; i < MEAS_SAMPLES; i++) {
        v[i] = adc_read() * (VREF / ADC_MAX);
        sum += v[i];
        if (v[i] < mn) mn = v[i];
        if (v[i] > mx) mx = v[i];
        sleep_us(MEAS_SAMPLE_US);
    }
    float mean = sum / MEAS_SAMPLES, var = 0, first = 0, last = 0;
    int q = MEAS_SAMPLES / 4;
    for (int i = 0; i < MEAS_SAMPLES; i++) {
        var += (v[i] - mean) * (v[i] - mean);
        if (i < q) first += v[i];
        if (i >= MEAS_SAMPLES - q) last += v[i];
    }
    // resistance between the pads from the divider; clipped to 0.1 ohm .. 10 Mohm
    float r = mean >= VREF - 0.0005f ? 1e7f : R_PULLUP * mean / (VREF - mean);
    if (r < 0.1f) r = 0.1f;
    if (r > 1e7f) r = 1e7f;
    out->f[F_V_MEAN] = mean;
    out->f[F_V_STD] = sqrtf(var / MEAS_SAMPLES);
    out->f[F_V_MIN] = mn;
    out->f[F_V_MAX] = mx;
    out->f[F_V_DRIFT] = (last - first) / q;     // contact still settling or sliding
    out->f[F_LOG10_R] = log10f(r);
    out->r_ohm = r;
}
