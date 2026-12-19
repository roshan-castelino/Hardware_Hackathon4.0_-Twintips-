// Where to put the machine: pad pair -> pose (kinematics), homing and moves.
#pragma once
#include "config.h"
#include <stdbool.h>
#include <stdint.h>

// ============================================================ kinematics
// Pad pair -> machine pose. Same maths as hardware/cad/probe_math.py.
// Pads are (x, y) mm from the turntable centre at table angle 0, arm pivot at (100, 0).

typedef struct { float x, y; } pt_t;
typedef struct { float table_deg, swing_deg, r1_mm, r2_mm; } pose_t;   // r1 = probe 1 (always the farther), r2 = probe 2

bool kin_solve(pt_t a, pt_t b, pose_t *out);   // false if the pair can't be reached
bool kin_solve_near(pt_t a, pt_t b, pose_t *out); // either probe on either pad: the one with the shorter table turn
bool kin_pose_ok(const pose_t *p);              // inside all travel limits

// ============================================================ motion
// Turntable, arm swing, both probe racks and the lift, in machine units (degrees, mm).

enum { M_TABLE, M_SWING, M_PROBE1, M_PROBE2, M_COUNT };

void motion_init(void);
bool motion_home(bool here);               // lift up, then home table, swing and both probes. false if a switch never closed.
                                           // here: no limit switches, the table and arm were set to 0 deg by hand (tape mark, arm at the table centre)
bool motion_is_homed(void);
bool motion_goto(const pose_t *p);         // lifts to travel height first if needed. false if outside limits / not homed
void motion_current(pose_t *p);
void motion_jog(int motor, int32_t half_steps);   // raw move for calibration, ignores limits
void motion_zero(int motor, float value);  // "this motor is at value now" (deg or mm): sets the origin, nothing moves
void motion_release(void);                 // coils off
bool motion_nudge(const pose_t *p);       // like goto, but ends with the tips hovering just above the board
bool motion_park(void);                    // table and arm back to 0 deg, probes in, coils off: power off now, HOME HERE next time
bool limit_table(void);
bool limit_swing(void);
