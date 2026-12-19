#include "tester.h"
#include "hw.h"
#include "motion.h"
#include "pico/stdlib.h"
#include <stdio.h>

bool g_log = false;

static void touch(float extra_press) {
    lift_set(g_set.lift_touch_mm - g_set.lift_press_mm - extra_press);
    sleep_ms(TOUCH_SETTLE_MS);
}
static void untouch(void) { lift_set(g_set.lift_touch_mm + 1.5f); }

static void measure(features_t *f, cls_result_t *r, int id, int attempt, const char *why) {
    probe_measure(f);
    classify(f, r);
    if (g_log) {   // one line per touch: the raw material for training the classifier
        printf("{\"log\":true,\"id\":%d,\"attempt\":%d,\"after\":\"%s\",\"f\":[", id, attempt, why);
        for (int i = 0; i < FEAT_COUNT; i++) printf("%s%.5f", i ? "," : "", (double)f->f[i]);
        printf("],\"class\":\"%s\",\"conf\":%.3f}\n", CLS_NAME[r->cls], (double)r->conf);
    }
}

// Touch, then retry while the reading is doubtful (a fixed rule, not learned):
// confident (>= 0.8) and not BAD_CONTACT -> accept; BAD_CONTACT -> press 0.5 mm harder; unsure -> lift and retouch.
static void touch_and_decide(int id, char expect, uint64_t t0) {
    features_t f; cls_result_t r;
    float press = 0;
    int attempt = 0;
    const char *why = "TOUCH";
    for (;;) {
        touch(press);
        measure(&f, &r, id, attempt, why);
        if ((r.conf >= 0.8f && r.cls != CLS_BAD_CONTACT) || attempt + 1 >= MAX_ATTEMPTS) break;
        if (r.cls == CLS_BAD_CONTACT) { press += 0.5f; if (press > 2.0f) press = 2.0f; why = "PRESS"; }
        else { untouch(); why = "RETOUCH"; }
        attempt++;
    }
    untouch();
    const char *verdict = "INFO";
    if (expect == 'C') verdict = r.cls == CLS_CONNECTED ? "PASS" : "FAIL";
    if (expect == 'O') verdict = r.cls == CLS_OPEN ? "PASS" : "FAIL";
    if (r.cls == CLS_BAD_CONTACT) verdict = "RETEST";
    printf("{\"ok\":true,\"id\":%d,\"class\":\"%s\",\"conf\":%.3f,\"ohm\":%.2f,\"v\":%.4f,\"touches\":%d,\"verdict\":\"%s\",\"ms\":%lu}\n",
           id, CLS_NAME[r.cls], (double)r.conf, (double)f.r_ohm, (double)f.f[F_V_MEAN], attempt + 1, verdict,
           (unsigned long)((time_us_64() - t0) / 1000));
}

void tester_pair(int id, pt_t a, pt_t b, char expect) {
    uint64_t t0 = time_us_64();
    if (!motion_is_homed()) { printf("{\"ok\":false,\"id\":%d,\"error\":\"not homed, send HOME\"}\n", id); return; }
    a.x += g_set.board_dx_mm; a.y += g_set.board_dy_mm;       // board coordinates -> turntable coordinates
    b.x += g_set.board_dx_mm; b.y += g_set.board_dy_mm;
    pose_t p;
    if (!kin_solve_near(a, b, &p)) { printf("{\"ok\":false,\"id\":%d,\"error\":\"unreachable\",\"verdict\":\"SKIP\"}\n", id); return; }
    motion_goto(&p);
    touch_and_decide(id, expect, t0);
}

void tester_here(void) { touch_and_decide(-1, '?', time_us_64()); }
