// One test = one pad pair: move, touch, measure, classify (MLP), retry while unsure, report.
#pragma once
#include <stdbool.h>
#include "motion.h"
#include "ml.h"

extern bool g_log;     // print every touch's feature vector (LOG 1), for building a training set

// expect: 'C' connected, 'O' open, '?' unknown. Prints one JSON result line.
void tester_pair(int id, pt_t a, pt_t b, char expect);
// touch and measure where the probes are now (no move). Prints one JSON result line.
void tester_here(void);
