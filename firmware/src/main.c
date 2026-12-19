// PS10 bare-PCB tester. USB serial: one command per line in, one JSON line out. Send HELP.
// Also holds the settings table and the flash storage, since only the commands use them.
#include "config.h"
#include "hw.h"
#include "motion.h"
#include "tester.h"
#include "ml.h"
#include "pico/stdlib.h"
#include "hardware/flash.h"
#include "hardware/sync.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <stddef.h>

// ============================================================ calibrated settings
settings_t g_set;

typedef struct { const char *name; float *p; } entry_t;
static const entry_t *table(void) {
    static entry_t t[] = {
        {"dir_table", &g_set.dir_table}, {"dir_swing", &g_set.dir_swing}, {"dir_probe1", &g_set.dir_probe1}, {"dir_probe2", &g_set.dir_probe2},
        {"steps_per_rev", &g_set.steps_per_rev},
        {"table_home_deg", &g_set.table_home_deg}, {"swing_home_deg", &g_set.swing_home_deg},
        {"home_r1_mm", &g_set.home_r1_mm}, {"home_r2_mm", &g_set.home_r2_mm},
        {"lift_touch_mm", &g_set.lift_touch_mm}, {"lift_press_mm", &g_set.lift_press_mm}, {"lift_clear_mm", &g_set.lift_clear_mm},
        {"servo_us_at_0", &g_set.servo_us_at_0}, {"servo_us_per_deg", &g_set.servo_us_per_deg},
        {"board_dx_mm", &g_set.board_dx_mm}, {"board_dy_mm", &g_set.board_dy_mm},
        {"probe1_scale", &g_set.probe1_scale}, {"probe_backlash_mm", &g_set.probe_backlash_mm},
        {NULL, NULL}};
    return t;
}

void settings_defaults(settings_t *s) {
    s->dir_table = 1; s->dir_swing = 1; s->dir_probe2 = 1;
    s->dir_probe1 = -1;           // this build's outer probe motor turns the other way: -1 makes homing pull it in
    s->steps_per_rev = 4075.77f;   // 64 x 63.684 gearbox
    s->table_home_deg = 0; s->swing_home_deg = -25;
    s->home_r1_mm = 68.1f;      // CAD: probe 2 at 59.7 + nose width 8.4
    s->home_r2_mm = 59.7f;      // CAD: nose hits the arm centre strip front
    s->lift_touch_mm = 3.0f; s->lift_press_mm = 1.0f; s->lift_clear_mm = 10.0f;
    s->servo_us_at_0 = 1000; s->servo_us_per_deg = 11.1f;
    s->board_dx_mm = 0; s->board_dy_mm = 0;
    s->probe1_scale = 1.0f;
    s->probe_backlash_mm = 1.0f;
}

bool settings_set(const char *name, float value) {
    for (const entry_t *e = table(); e->name; e++)
        if (strcmp(e->name, name) == 0) { *e->p = value; return true; }
    return false;
}

void settings_print(void) {
    printf("{\"ok\":true,\"settings\":{");
    for (const entry_t *e = table(); e->name; e++) printf("%s\"%s\":%.4f", e == table() ? "" : ",", e->name, (double)*e->p);
    printf("}}\n");
}

// ============================================================ flash storage
#define MAGIC 0x50533130u                      // "PS10"
#define LAYOUT ((uint32_t)sizeof(settings_t))   // changes whenever the struct changes, then old data is ignored
#define OFFSET (PICO_FLASH_SIZE_BYTES - FLASH_SECTOR_SIZE)

typedef struct { uint32_t magic, layout; settings_t s; uint32_t check; } blob_t;
_Static_assert(sizeof(blob_t) <= FLASH_SECTOR_SIZE, "stored data must fit one flash sector");

static uint32_t fnv(const void *v, size_t n) {
    const uint8_t *p = (const uint8_t *)v; uint32_t h = 2166136261u;
    for (size_t i = 0; i < n; i++) h = (h ^ p[i]) * 16777619u;   // FNV-1a
    return h;
}
static uint32_t sum(const blob_t *b) { return fnv(b, offsetof(blob_t, check)); }

// settings saved by the firmware before probe1_scale / probe_backlash_mm existed: keep them, new fields get defaults
typedef struct { uint32_t magic, layout; float s[SETTINGS_V1_FLOATS]; uint32_t check; } blob_v1_t;

bool persist_load(void) {
    const blob_t *b = (const blob_t *)(XIP_BASE + OFFSET);
    if (b->magic == MAGIC && b->layout == LAYOUT && b->check == sum(b)) { g_set = b->s; return true; }
    const blob_v1_t *o = (const blob_v1_t *)(XIP_BASE + OFFSET);
    if (o->magic == MAGIC && o->layout == SETTINGS_V1_FLOATS * sizeof(float) && o->check == fnv(o, offsetof(blob_v1_t, check))) {
        memcpy(&g_set, o->s, sizeof o->s);   // the rest keeps settings_defaults()
        return true;
    }
    return false;
}

void persist_save(void) {
    static uint8_t page[FLASH_SECTOR_SIZE];   // written in whole pages; the rest stays 0xFF
    memset(page, 0xFF, sizeof page);
    blob_t *b = (blob_t *)page;
    b->magic = MAGIC; b->layout = LAYOUT; b->s = g_set; b->check = sum(b);
    size_t len = (sizeof(blob_t) + FLASH_PAGE_SIZE - 1) / FLASH_PAGE_SIZE * FLASH_PAGE_SIZE;
    uint32_t irq = save_and_disable_interrupts();   // nothing may run from flash while it is written
    flash_range_erase(OFFSET, FLASH_SECTOR_SIZE);
    flash_range_program(OFFSET, page, len);
    restore_interrupts(irq);
}

// ============================================================ command loop
// PS10 bare-PCB tester. Talks to the PC over USB serial: one command per line in, one JSON line out.
// Send HELP for the command list.

#define MAXTOK 10
static char *tok[MAXTOK];
static int ntok;

static float fa(int i) { return i < ntok ? strtof(tok[i], NULL) : 0; }
static bool eq(const char *a, const char *b) { while (*a && *b) if (toupper((unsigned char)*a++) != toupper((unsigned char)*b++)) return false; return !*a && !*b; }
static void ok(void) { printf("{\"ok\":true}\n"); }
static void bad(const char *why) { printf("{\"ok\":false,\"error\":\"%s\"}\n", why); }
static bool need(int n) { if (ntok < n) { bad("missing arguments, send HELP"); return false; } return true; }

static void status(void) {
    pose_t p; motion_current(&p);
    printf("{\"ok\":true,\"fw\":\"%s\",\"homed\":%s,\"table\":%.2f,\"swing\":%.2f,\"r1\":%.2f,\"r2\":%.2f,\"lift\":%.2f,"
           "\"servo_us\":%.0f,\"lim_table\":%d,\"lim_swing\":%d,\"log\":%s,\"model\":%lu}\n",
           FW_VERSION, motion_is_homed() ? "true" : "false", (double)p.table_deg, (double)p.swing_deg, (double)p.r1_mm, (double)p.r2_mm,
           (double)lift_get(), (double)servo_get_us(), limit_table(), limit_swing(), g_log ? "true" : "false", (unsigned long)ml_model_id());
}

static void help(void) {
    printf("{\"ok\":true,\"help\":["
           "\"PING\",\"STATUS\",\"HOME\",\"HOME HERE (no limit switches: table at its mark, arm at the table centre)\",\"RELEASE\",\"NUDGE ax ay bx by (like GOTO, tips end hovering just above the board)\",\"PARK (table and arm to 0 deg, motors off: do it before power-off, then HOME HERE next time)\",\"ZERO motor [value] (this motor is at value deg/mm now: sets its origin)\",\"JOG motor(0 table,1 swing,2 probe1,3 probe2) half_steps\","
           "\"MOVE table_deg swing_deg r1_mm r2_mm\",\"LIFT mm\",\"SERVO us (raw lift pulse, for calibration)\",\"SOLVE ax ay bx by\",\"GOTO ax ay bx by\","
           "\"MEAS\",\"PAIR id ax ay bx by C|O|?\",\"LOG 0|1\",\"GET\",\"SET name value\",\"SAVE\",\"DEFAULTS\","
           "\"MLP index v1..v8\",\"MLP USE id\",\"MLP BUILTIN\"]}\n");
}

static void run(void) {
    const char *c = tok[0];
    if (eq(c, "PING")) printf("{\"ok\":true,\"fw\":\"%s\"}\n", FW_VERSION);
    else if (eq(c, "HELP")) help();
    else if (eq(c, "STATUS")) status();
    else if (eq(c, "HOME")) { if (motion_home(ntok > 1 && eq(tok[1], "HERE"))) ok(); else bad("a limit switch never closed: check wiring and dir_table / dir_swing"); }
    else if (eq(c, "RELEASE")) { motion_release(); ok(); }
    else if (eq(c, "PARK")) { if (motion_park()) ok(); else bad("not homed"); }
    else if (eq(c, "ZERO")) { if (need(2)) { motion_zero(atoi(tok[1]), fa(2)); ok(); } }   // ZERO motor [value]: it is at value now (default 0)
    else if (eq(c, "JOG")) { if (need(3)) { motion_jog(atoi(tok[1]), atoi(tok[2])); ok(); } }
    else if (eq(c, "LIFT")) { if (need(2)) { lift_set(fa(1)); ok(); } }
    else if (eq(c, "SERVO")) { if (need(2)) { servo_raw(fa(1)); printf("{\"ok\":true,\"servo_us\":%.0f}\n", (double)servo_get_us()); } }
    else if (eq(c, "MOVE")) {
        if (!need(5)) return;
        pose_t p = {fa(1), fa(2), fa(3), fa(4)};
        if (motion_goto(&p)) ok(); else bad("not homed, or outside the travel limits");
    }
    else if (eq(c, "SOLVE") || eq(c, "GOTO") || eq(c, "NUDGE")) {
        if (!need(5)) return;
        pt_t a = {fa(1) + g_set.board_dx_mm, fa(2) + g_set.board_dy_mm}, b = {fa(3) + g_set.board_dx_mm, fa(4) + g_set.board_dy_mm};
        pose_t p;
        if (!kin_solve_near(a, b, &p)) { bad("unreachable"); return; }
        if (eq(c, "GOTO") && !motion_goto(&p)) { bad("not homed"); return; }
        if (eq(c, "NUDGE") && !motion_nudge(&p)) { bad("not homed"); return; }
        printf("{\"ok\":true,\"table\":%.3f,\"swing\":%.3f,\"r1\":%.3f,\"r2\":%.3f}\n", (double)p.table_deg, (double)p.swing_deg, (double)p.r1_mm, (double)p.r2_mm);
    }
    else if (eq(c, "MEAS")) tester_here();
    else if (eq(c, "PAIR")) {
        if (!need(7)) return;
        pt_t a = {fa(2), fa(3)}, b = {fa(4), fa(5)};
        tester_pair(atoi(tok[1]), a, b, ntok > 6 ? (char)toupper((unsigned char)tok[6][0]) : '?');
    }
    else if (eq(c, "LOG")) { if (need(2)) { g_log = atoi(tok[1]) != 0; ok(); } }
    else if (eq(c, "GET")) settings_print();
    else if (eq(c, "SET")) { if (need(3)) { if (settings_set(tok[1], fa(2))) ok(); else bad("unknown setting, send GET for the list"); } }
    else if (eq(c, "SAVE")) { persist_save(); ok(); }
    else if (eq(c, "DEFAULTS")) { settings_defaults(&g_set); ok(); }
    else if (eq(c, "MLP")) {                  // new model weights from the web app, 8 numbers per line
        if (!need(2)) return;
        if (eq(tok[1], "BUILTIN")) { ml_builtin(); ok(); }
        else if (eq(tok[1], "USE")) {
            if (need(3) && ml_use((uint32_t)strtoul(tok[2], NULL, 10))) printf("{\"ok\":true,\"model\":%lu}\n", (unsigned long)ml_model_id());
            else if (ntok >= 3) bad("model incomplete: send all numbers again");
        } else {
            int i0 = atoi(tok[1]);
            for (int k = 2; k < ntok; k++) if (!ml_stage(i0 + k - 2, fa(k))) { bad("index out of range"); return; }
            ok();
        }
    }
    else bad("unknown command, send HELP");
}

int main(void) {
    stdio_init_all();
    settings_defaults(&g_set);
    bool stored = persist_load();             // calibrated settings, if saved before
    motion_init();
    servo_init();
    probe_init();
    lift_set(g_set.lift_clear_mm);
    static char line[160];
    int n = 0;
    printf("{\"ok\":true,\"boot\":\"%s\",\"stored_settings\":%s}\n", FW_VERSION, stored ? "true" : "false");
    for (;;) {
        int ch = getchar_timeout_us(100000);
        if (ch == PICO_ERROR_TIMEOUT) continue;
        if (ch == '\r' || ch == '\n') {
            line[n] = 0; n = 0;
            ntok = 0;
            for (char *t = strtok(line, " \t,"); t && ntok < MAXTOK; t = strtok(NULL, " \t,")) tok[ntok++] = t;
            if (ntok) run();
        } else if (n < (int)sizeof line - 1) line[n++] = (char)ch;
    }
}
