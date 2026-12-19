// Motor check: one UF2 per motor, made from this one file (TEST_MOTOR picks the motor, see CMakeLists.txt).
// Flash it, power the motors, and watch that one motor go back and forth, again and again.
// Every move stays well inside the machine's travel (the limits in firmware/src/config.h), and starts from where the
// part is at power-on, so set it by hand first (tests/README.md). Nothing is ever homed or saved.
// The USB serial port prints what it is doing (optional, any serial monitor).
#include "pico/stdlib.h"
#include "hardware/pwm.h"
#include <stdio.h>
#include <stdlib.h>
#include "config.h"

#define T_TABLE  0
#define T_SWING  1
#define T_PROBE1 2
#define T_PROBE2 3
#define T_SERVO  4
#define T_PINS   5                                    // pin finder: every pin an input, touch 3V3 to one and see its GPIO
#ifndef TEST_MOTOR
#error "build with -DTEST_MOTOR=0..5"
#endif

#define STEPS_PER_REV  4075.77f                      // 28BYJ-48 half-steps per output turn (firmware default)
#define TABLE_DEG      90.0f                         // turntable: a quarter turn each way (it turns freely)
#define SWING_DEG      10.0f                         // arm: +-10 deg from centre, the arm can go +-25
#define PROBE_MM       15.0f                         // rack: +-15 mm from the middle, travel is 62..138 mm
#define SERVO_US_AT_0  1000.0f                       // firmware defaults: lift 0 mm = 1000 us,
#define SERVO_US_DEG   11.1f                         //                    11.1 us per servo degree

_Static_assert(SWING_DEG <= SWING_MAX_DEG / 2, "swing test must stay well inside +-25 deg");
_Static_assert(PROBE_MM <= (R_MAX_MM - R_MIN_MM) / 4, "rack test must stay well inside its travel");

static const uint8_t HALF[8][4] = {{1,0,0,0},{1,1,0,0},{0,1,0,0},{0,1,1,0},{0,0,1,0},{0,0,1,1},{0,0,0,1},{1,0,0,1}};
static const uint8_t PINS[4][4] = {
    {PIN_TABLE_IN1, PIN_TABLE_IN2, PIN_TABLE_IN3, PIN_TABLE_IN4},
    {PIN_SWING_IN1, PIN_SWING_IN2, PIN_SWING_IN3, PIN_SWING_IN4},
    {PIN_PROBE1_IN1, PIN_PROBE1_IN2, PIN_PROBE1_IN3, PIN_PROBE1_IN4},
    {PIN_PROBE2_IN1, PIN_PROBE2_IN2, PIN_PROBE2_IN3, PIN_PROBE2_IN4},
};
static const char *NAME[6] = {"TABLE motor", "SWING motor", "PROBE 1 motor", "PROBE 2 motor", "LIFT servo", "PIN FINDER"};

static int phase = 0, pos = 0;                        // half-step phase and position since power-on

static void coils(int m, bool on) { for (int i = 0; i < 4; i++) gpio_put(PINS[m][i], on ? HALF[phase][i] : 0); }

static bool switch_hit(void) {                       // the arm's own limit switch, if it is wired: stop at once
    return TEST_MOTOR == T_SWING && !gpio_get(PIN_LIM_SWING);
}

// move to an absolute position in half-steps with the firmware's speed ramp; false if a limit switch stopped it
static bool move_to(int m, int target) {
    int n = abs(target - pos), d = target > pos ? 1 : -1;
    coils(m, true);
    for (int k = 0; k < n; k++) {
        if (switch_hit()) { coils(m, false); return false; }
        phase = (phase + 8 + d) & 7; pos += d; coils(m, true);
        int edge = k < n - k ? k : n - k;
        sleep_us(edge >= RAMP_STEPS ? STEP_US_FAST : STEP_US_SLOW - (STEP_US_SLOW - STEP_US_FAST) * edge / RAMP_STEPS);
    }
    coils(m, false);                                  // no holding current: the 28BYJ-48 stays cool
    return true;
}

static void servo_us(float us) {
    pwm_set_gpio_level(PIN_SERVO, (uint16_t)us);
}

static void stepper_test(int m) {
    int amp;
    const char *plus, *unit;
    float size;
    if (m == T_TABLE)      { size = TABLE_DEG; unit = "deg"; plus = "anticlockwise, seen from above";
                             amp = (int)(TABLE_DEG / 360.0f * STEPS_PER_REV / TABLE_RATIO); }
    else if (m == T_SWING) { size = SWING_DEG; unit = "deg"; plus = "anticlockwise, seen from above";
                             amp = (int)(SWING_DEG / 360.0f * STEPS_PER_REV / SWING_RATIO); }
    else                   { size = PROBE_MM; unit = "mm"; plus = "probe tip AWAY from the arm pivot";
                             amp = (int)(PROBE_MM / RACK_MM_PER_REV * STEPS_PER_REV); }
    for (int cycle = 1;; cycle++) {
        printf("%s, cycle %d: +%.0f %s (should go %s)\n", NAME[m], cycle, (double)size, unit, plus);
        if (!move_to(m, amp)) break;
        sleep_ms(700);
        printf("%s, cycle %d: back through the start to -%.0f %s\n", NAME[m], cycle, (double)size, unit);
        if (!move_to(m, -amp)) break;
        sleep_ms(700);
        printf("%s, cycle %d: back to the start\n", NAME[m], cycle);
        if (!move_to(m, 0)) break;
        sleep_ms(2000);
    }
    printf("STOPPED: the swing limit switch reads pressed. If the arm is not on it, the switch is wired to NC: use COM + NO. Centre the arm by hand and power up again.\n");
    for (;;) sleep_ms(1000);
}

static void servo_test(void) {
    gpio_set_function(PIN_SERVO, GPIO_FUNC_PWM);
    uint slice = pwm_gpio_to_slice_num(PIN_SERVO);
    pwm_set_clkdiv(slice, 125.0f);                    // 1 count = 1 us
    pwm_set_wrap(slice, 19999);                       // 50 Hz
    float mid = LIFT_MAX_MM / 2;
    #define US(mm) (SERVO_US_AT_0 + (mm) / LIFT_MM_PER_DEG * SERVO_US_DEG)
    servo_us(US(mid));                                // first pulse already at mid-lift: the servo starts there
    pwm_set_enabled(slice, true);
    printf("LIFT servo: holding mid-lift (%.1f mm, %.0f us)\n", (double)mid, (double)US(mid));
    sleep_ms(1500);
    for (int i = 0; i < 2; i++) {                     // a small move first, then the whole range
        printf("LIFT servo: small move, %.1f..%.1f mm\n", (double)(mid - 2), (double)(mid + 2));
        for (float mm = mid; mm <= mid + 2; mm += 0.25f) { servo_us(US(mm)); sleep_ms(60); }
        for (float mm = mid + 2; mm >= mid - 2; mm -= 0.25f) { servo_us(US(mm)); sleep_ms(60); }
        for (float mm = mid - 2; mm <= mid; mm += 0.25f) { servo_us(US(mm)); sleep_ms(60); }
        sleep_ms(800);
    }
    for (int cycle = 1;; cycle++) {                   // whole range 0..10 mm, slowly, pausing at each end
        printf("LIFT servo, cycle %d: down to 0 mm (%.0f us)\n", cycle, (double)US(0));
        for (float mm = mid; mm >= 0; mm -= 0.25f) { servo_us(US(mm)); sleep_ms(50); }
        sleep_ms(1500);
        printf("LIFT servo, cycle %d: up to %.0f mm (%.0f us)\n", cycle, (double)LIFT_MAX_MM, (double)US(LIFT_MAX_MM));
        for (float mm = 0; mm <= LIFT_MAX_MM; mm += 0.25f) { servo_us(US(mm)); sleep_ms(50); }
        sleep_ms(1500);
        for (float mm = LIFT_MAX_MM; mm >= mid; mm -= 0.25f) { servo_us(US(mm)); sleep_ms(50); }
        printf("LIFT servo, cycle %d: back at mid-lift\n", cycle);
        sleep_ms(2000);
    }
}

// Pin finder (touch tester). Every Glyph pin is an input with a pull-down, so nothing is driven and nothing moves.
// Touch the Glyph's 3V3 pin to a pin with a jumper wire: the screen names the GPIO that went high, and the driver LED on
// that pin's line lights if the signal gets through to the driver. GPIO26 (probe sense, pulled up on the PCB) is skipped.
static const char *label(int g) {
    switch (g) {
        case 0: return "D0 (servo)"; case 1: return "D1"; case 2: return "D2";
        case 3: return "D3 = swing IN4, LED D"; case 4: return "MI = table IN3"; case 5: return "D5 = swing IN2, LED B";
        case 6: return "SCK = swing IN1, LED A"; case 7: return "MO = table IN4"; case 8: return "D8 = swing IN3, LED C";
        case 12: return "TX = table IN1"; case 13: return "RX = table IN2"; case 20: return "SDA = probe1 IN2";
        case 21: return "SCL = probe1 IN1"; case 23: return "D23 = probe2 IN4"; case 24: return "D24 = probe2 IN3";
        case 25: return "D25 = probe2 IN2"; case 27: return "A1 = probe2 IN1"; case 28: return "A2 = probe1 IN4";
        case 29: return "A3 = probe1 IN3";
        default: return "not a pin the PCB uses";
    }
}
static void inputs(bool up) { for (int g = 0; g <= 29; g++) if (g != PIN_SENSE) { gpio_init(g); gpio_set_dir(g, GPIO_IN); if (up) gpio_pull_up(g); else gpio_pull_down(g); } }
static uint32_t levels(void) { sleep_ms(5); return gpio_get_all() & 0x3FFFFFFFu & ~(1u << PIN_SENSE); }

// Self-check, no touching needed. A ULN2003 input is ~13k to GND even unpowered, so a pin wired to a driver reads LOW
// against the weak internal pull-up, and a pin wired to nothing reads HIGH.
static void self_check(void) {
    static const char *MOT[4] = {"table ", "swing ", "probe1", "probe2"};
    uint32_t used = 0;
    for (int m = 0; m < 4; m++) for (int i = 0; i < 4; i++) used |= 1u << PINS[m][i];

    printf("\nCHECK 1: is each driver input really wired to its Glyph pin?\n");
    inputs(true);
    uint32_t hi = levels();
    for (int m = 0; m < 4; m++) {
        printf("  %s", MOT[m]);
        for (int i = 0; i < 4; i++) printf("  IN%d GPIO%-2d %-14s", i + 1, PINS[m][i], hi & (1u << PINS[m][i]) ? "NOT CONNECTED" : "ok");
        printf("\n");
    }
    printf("  other pins that something pulls down:");
    int n = 0;
    for (int g = 0; g <= 29; g++) if (g != PIN_SENSE && !(used & (1u << g)) && !(hi & (1u << g))) { printf(" GPIO%d", g); n++; }
    printf(n ? "\n" : " none\n");

    printf("CHECK 2: drive each driver input high on its own: does it go high, and does anything else follow?\n");
    int bad = 0;
    for (int m = 0; m < 4; m++) for (int i = 0; i < 4; i++) {
        int g = PINS[m][i];
        inputs(false);
        gpio_set_dir(g, GPIO_OUT); gpio_put(g, 1);
        uint32_t now = levels();
        gpio_put(g, 0); gpio_set_dir(g, GPIO_IN);
        if (!(now & (1u << g))) { printf("  %s IN%d GPIO%d: driven high but reads LOW: shorted to GND, or the pin is damaged\n", MOT[m], i + 1, g); bad++; }
        uint32_t other = now & ~(1u << g);
        if (other) {
            printf("  %s IN%d GPIO%d: also pulled up", MOT[m], i + 1, g);
            for (int k = 0; k <= 29; k++) if (other & (1u << k)) printf(" GPIO%d", k);
            printf(" -> solder bridge or touching wires\n"); bad++;
        }
    }
    if (!bad) printf("  all 16 driver inputs go high on their own, no shorts or bridges\n");
}

static void pin_finder(void) {
    while (!stdio_usb_connected()) sleep_ms(100);    // wait for the serial monitor, so the report is not lost
    sleep_ms(500);
    self_check();
    inputs(false);
    printf("\nTouch 3V3 to a Glyph pin. Waiting...\n");
    uint32_t was = 0;
    for (;;) {
        uint32_t now = gpio_get_all() & 0x3FFFFFFFu & ~(1u << PIN_SENSE);
        for (int g = 0; g <= 29; g++) {
            uint32_t m = 1u << g;
            if ((now & m) && !(was & m)) printf("  GPIO%-2d HIGH   firmware expects this to be the Glyph pin %s\n", g, label(g));
            if (!(now & m) && (was & m)) printf("  GPIO%-2d low again\n", g);
        }
        was = now;
        sleep_ms(20);
    }
}

int main(void) {
    stdio_init_all();
    // every stepper input low first, so no other motor is ever energised
    if (TEST_MOTOR != T_PINS)
        for (int m = 0; m < 4; m++) for (int i = 0; i < 4; i++) { gpio_init(PINS[m][i]); gpio_set_dir(PINS[m][i], GPIO_OUT); gpio_put(PINS[m][i], 0); }
    gpio_init(PIN_LIM_SWING); gpio_pull_up(PIN_LIM_SWING);
    gpio_init(PIN_LIM_TABLE); gpio_pull_up(PIN_LIM_TABLE);
    // GPIO0 (servo) stays an input in the stepper tests: no pulses, so the servo stays limp
    sleep_ms(3000);                                   // time to let go of the machine after plugging in
    printf("PS10 motor check: %s\n", NAME[TEST_MOTOR]);
    if (TEST_MOTOR == T_PINS) pin_finder();
    else if (TEST_MOTOR == T_SERVO) servo_test();
    else stepper_test(TEST_MOTOR);
}
