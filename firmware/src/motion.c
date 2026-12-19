// Where to put the machine: pad pair -> pose (kinematics), homing and moves.
#include "motion.h"
#include "hw.h"
#include "pico/stdlib.h"
#include <math.h>

// ============================================================ kinematics (same maths as hardware/cad/probe_math.py)
#define RAD2DEG (180.0f / 3.14159265f)

bool kin_solve(pt_t A, pt_t B, pose_t *out) {
    float L = hypotf(B.x - A.x, B.y - A.y);
    if (L < PROBE_GAP_MM) return false;                       // the probe noses would touch
    for (int k = 0; k < 2; k++) {                             // a = the pad nearer the pivot; try both ways
        pt_t a = k ? B : A, b = k ? A : B;
        float ux = (b.x - a.x) / L, uy = (b.y - a.y) / L;
        float s = -(a.x * uy - a.y * ux) / ARM_PIVOT_MM;       // sine of the swing: how far the pad line misses the table centre
        if (s < -1 || s > 1) continue;
        float swing = asinf(s);
        float near = ARM_PIVOT_MM * cosf(swing) + a.x * ux + a.y * uy, far = near + L;
        float table = fmodf(180.0f + swing * RAD2DEG - atan2f(uy, ux) * RAD2DEG, 360.0f);
        if (table < 0) table += 360.0f;
        if (fabsf(swing * RAD2DEG) <= SWING_MAX_DEG && near >= R_MIN_MM && far <= R_MAX_MM) {
            out->table_deg = table; out->swing_deg = swing * RAD2DEG;
            out->r1_mm = far; out->r2_mm = near;               // probe 1 always takes the farther pad
            return true;
        }
    }
    return false;
}

bool kin_pose_ok(const pose_t *p) {
    return fabsf(p->swing_deg) <= SWING_MAX_DEG && p->r2_mm >= R_MIN_MM && p->r1_mm <= R_MAX_MM &&
           p->r1_mm - p->r2_mm >= PROBE_GAP_MM - 1e-3f;
}

// ============================================================ homing and moves
static stepper_t S[M_COUNT];
static stepper_t *const ALL[M_COUNT] = {&S[M_TABLE], &S[M_SWING], &S[M_PROBE1], &S[M_PROBE2]};
static bool homed = false;

// unit conversions: logical half-steps <-> degrees / mm
#define TABLE_STEPS_PER_DEG (g_set.steps_per_rev / (360.0f * TABLE_RATIO))
#define SWING_STEPS_PER_DEG (g_set.steps_per_rev / (360.0f * SWING_RATIO))
#define RACK_STEPS_PER_MM   (g_set.steps_per_rev / RACK_MM_PER_REV)
static float p1_scale(void) { return g_set.probe1_scale > 0.5f && g_set.probe1_scale < 1.5f ? g_set.probe1_scale : 1.0f; }
#define RACK1_STEPS_PER_MM  (RACK_STEPS_PER_MM / p1_scale())   // outer probe: its own calibrated scale

// step counts are kept relative to the home positions in g_set
static int32_t to_steps(int m, float v) {
    switch (m) {
        case M_TABLE:  return (int32_t)lroundf((v - g_set.table_home_deg) * TABLE_STEPS_PER_DEG);
        case M_SWING:  return (int32_t)lroundf((v - g_set.swing_home_deg) * SWING_STEPS_PER_DEG);
        case M_PROBE1: return (int32_t)lroundf((v - g_set.home_r1_mm) * RACK1_STEPS_PER_MM);
        default:       return (int32_t)lroundf((v - g_set.home_r2_mm) * RACK_STEPS_PER_MM);
    }
}
static float from_steps(int m, int32_t s) {
    switch (m) {
        case M_TABLE:  return g_set.table_home_deg + s / TABLE_STEPS_PER_DEG;
        case M_SWING:  return g_set.swing_home_deg + s / SWING_STEPS_PER_DEG;
        case M_PROBE1: return g_set.home_r1_mm + s / RACK1_STEPS_PER_MM;
        default:       return g_set.home_r2_mm + s / RACK_STEPS_PER_MM;
    }
}

bool limit_table(void) { return !gpio_get(PIN_LIM_TABLE); }   // switch closes to GND
bool limit_swing(void) { return !gpio_get(PIN_LIM_SWING); }

void motion_init(void) {
    stepper_init(&S[M_TABLE],  PIN_TABLE_IN1,  PIN_TABLE_IN2,  PIN_TABLE_IN3,  PIN_TABLE_IN4,  &g_set.dir_table);
    stepper_init(&S[M_SWING],  PIN_SWING_IN1,  PIN_SWING_IN2,  PIN_SWING_IN3,  PIN_SWING_IN4,  &g_set.dir_swing);
    stepper_init(&S[M_PROBE1], PIN_PROBE1_IN1, PIN_PROBE1_IN2, PIN_PROBE1_IN3, PIN_PROBE1_IN4, &g_set.dir_probe1);
    stepper_init(&S[M_PROBE2], PIN_PROBE2_IN1, PIN_PROBE2_IN2, PIN_PROBE2_IN3, PIN_PROBE2_IN4, &g_set.dir_probe2);
    S[M_PROBE1].min_us = S[M_PROBE2].min_us = PROBE_STEP_US;
    gpio_init(PIN_LIM_TABLE); gpio_set_dir(PIN_LIM_TABLE, GPIO_IN); gpio_pull_up(PIN_LIM_TABLE);
    gpio_init(PIN_LIM_SWING); gpio_set_dir(PIN_LIM_SWING, GPIO_IN); gpio_pull_up(PIN_LIM_SWING);
}

static bool home_one(int m, int32_t max_steps, bool (*sw)(void)) {
    stepper_t *one[1] = {ALL[m]};
    int32_t t[1];
    if (sw()) { t[0] = ALL[m]->pos + 200; steppers_move(one, t, 1, NULL); }   // already on the switch: back off first
    t[0] = ALL[m]->pos - max_steps;
    steppers_move(one, t, 1, sw);
    if (!sw()) return false;
    ALL[m]->pos = 0;                              // the switch position is the home value in g_set
    return true;
}

bool motion_home(bool here) {
    homed = false;
    lift_set(g_set.lift_clear_mm);
    bool ok = true;
    if (here) { ALL[M_TABLE]->pos = to_steps(M_TABLE, 0); ALL[M_SWING]->pos = to_steps(M_SWING, 0); }
    else ok = home_one(M_TABLE, HOME_MAX_TABLE_STEPS, limit_table) && home_one(M_SWING, HOME_MAX_SWING_STEPS, limit_swing);
    if (!ok) { motion_release(); return false; }
    // probes have no switches: drive both towards the pivot until they stall on their stops
    // (probe 2 against the arm front, probe 1 against probe 2's nose). The 28BYJ-48 only skips steps.
    stepper_t *pr[2] = {ALL[M_PROBE1], ALL[M_PROBE2]};
    int32_t travel = (int32_t)(HOME_PROBE_TRAVEL_MM * RACK_STEPS_PER_MM);
    int32_t t[2] = {pr[0]->pos - travel, pr[1]->pos - travel};
    steppers_move(pr, t, 2, NULL);
    pr[0]->pos = 0; pr[1]->pos = 0;
    homed = true;
    pose_t park = {g_set.table_home_deg, 0, PARK_R1_MM, PARK_R2_MM};
    return motion_goto(&park);
}

bool motion_is_homed(void) { return homed; }

static bool goto_pose(const pose_t *p, bool raise) {
    if (!homed || !kin_pose_ok(p)) return false;
    if (raise && lift_get() < g_set.lift_clear_mm - 0.01f) lift_set(g_set.lift_clear_mm);
    // turntable: nothing on it has a cable, so take the shorter way round (same as host.py's time estimate)
    float now = from_steps(M_TABLE, S[M_TABLE].pos);
    float turn = fmodf(p->table_deg - now, 360.0f);
    if (turn >= 180.0f) turn -= 360.0f;
    if (turn < -180.0f) turn += 360.0f;
    int32_t t[M_COUNT] = {S[M_TABLE].pos + (int32_t)lroundf(turn * TABLE_STEPS_PER_DEG), to_steps(M_SWING, p->swing_deg),
                          to_steps(M_PROBE1, p->r1_mm), to_steps(M_PROBE2, p->r2_mm)};
    // Backlash: homing pushes both probes inward, so the gear play is taken up the inward way. A probe that then
    // stops after moving inward sits up to the play's width away from one that stops after moving outward.
    // So a probe that has to go inward first goes probe_backlash_mm past its target, then comes back out:
    // every probe finishes going outward, and lands the same way calibration measured it.
    float b = g_set.probe_backlash_mm;
    if (b > BACKLASH_MAX_MM) b = BACKLASH_MAX_MM;
    float r1_now = from_steps(M_PROBE1, S[M_PROBE1].pos), r2_now = from_steps(M_PROBE2, S[M_PROBE2].pos);
    if (b > 0.01f && (p->r1_mm < r1_now - 0.01f || p->r2_mm < r2_now - 0.01f)) {
        float pre1 = p->r1_mm < r1_now - 0.01f ? p->r1_mm - b : p->r1_mm;
        float pre2 = p->r2_mm < r2_now - 0.01f ? p->r2_mm - b : p->r2_mm;
        if (pre1 - pre2 < PROBE_GAP_MM) pre2 = pre1 - PROBE_GAP_MM;   // keep the noses apart: probe 2 goes further in,
        int32_t pre[M_COUNT] = {t[0], t[1], to_steps(M_PROBE1, pre1), to_steps(M_PROBE2, pre2)};   // still ends going out
        // start gap and pre gap are both >= PROBE_GAP_MM, and the move is a straight line, so the noses never touch
        steppers_move(ALL, pre, M_COUNT, NULL);
    }
    // all four motors move together in straight-line proportion, so the nose gap (r1 - r2) changes linearly
    // from its start value to its end value; both are >= PROBE_GAP_MM, so the noses never close up mid-move
    steppers_move(ALL, t, M_COUNT, NULL);
    return true;
}

bool motion_goto(const pose_t *p) { return goto_pose(p, true); }

// Fine-tuning by eye: move with the tips hovering HOVER_MM above the board (a bare board has nothing taller
// than the clamps), so you can see them sit over the pads. Small moves only; GOTO for long ones.
bool motion_nudge(const pose_t *p) {
    float hover = g_set.lift_touch_mm + HOVER_MM;
    if (lift_get() < hover - 0.01f) lift_set(hover);   // never slide with the tips down
    if (!goto_pose(p, false)) return false;
    lift_set(hover);
    return true;
}

// The resistance between two pads is the same whichever probe touches which, so try both and take the one the table
// reaches with the shorter turn from where it is now (often 10 deg instead of half a turn).
bool kin_solve_near(pt_t a, pt_t b, pose_t *out) {
    pose_t p1, p2;
    bool o1 = kin_solve(a, b, &p1), o2 = kin_solve(b, a, &p2);
    if (!o1 && !o2) return false;
    if (o1 != o2) { *out = o1 ? p1 : p2; return true; }
    float now = from_steps(M_TABLE, S[M_TABLE].pos);
    float t1 = fabsf(remainderf(p1.table_deg - now, 360.0f)), t2 = fabsf(remainderf(p2.table_deg - now, 360.0f));
    *out = t1 <= t2 ? p1 : p2;
    return true;
}

void motion_current(pose_t *p) {
    p->table_deg = from_steps(M_TABLE, S[M_TABLE].pos);
    p->swing_deg = from_steps(M_SWING, S[M_SWING].pos);
    p->r1_mm = from_steps(M_PROBE1, S[M_PROBE1].pos);
    p->r2_mm = from_steps(M_PROBE2, S[M_PROBE2].pos);
}

void motion_jog(int motor, int32_t half_steps) {
    if (motor < 0 || motor >= M_COUNT) return;
    stepper_t *one[1] = {ALL[motor]};
    int32_t t[1] = {ALL[motor]->pos + half_steps};
    steppers_move(one, t, 1, NULL);
}

void motion_zero(int motor, float value) {
    if (motor >= 0 && motor < M_COUNT) ALL[motor]->pos = to_steps(motor, value);
}

// Without limit switches the table and arm are found again by HOME HERE, which says "they are at 0 deg now".
// So end every session here: the geared motors don't turn by themselves while unpowered, and the next
// HOME HERE then lands on exactly the zero (and the saved board offset) of this session.
bool motion_park(void) {
    pose_t p = {0, 0, PARK_R1_MM, PARK_R2_MM};
    if (!motion_goto(&p)) return false;
    motion_release();
    return true;
}

void motion_release(void) { for (int i = 0; i < M_COUNT; i++) stepper_release(ALL[i]); }
