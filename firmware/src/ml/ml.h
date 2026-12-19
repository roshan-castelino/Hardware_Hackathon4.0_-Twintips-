// Measurement classifier: a small neural network (MLP 6-12-4) trained on logged touches
// (tools/train_classifier.py writes model_weights.h). "What did the probes see?"
#pragma once
#include "hw.h"

typedef enum { CLS_CONNECTED, CLS_OPEN, CLS_RESISTIVE, CLS_BAD_CONTACT, CLS_COUNT } cls_t;
typedef struct { cls_t cls; float conf; float prob[CLS_COUNT]; } cls_result_t;

extern const char *const CLS_NAME[CLS_COUNT];

void classify(const features_t *f, cls_result_t *out);

// A new model over USB (the web app sends one after training for your board), without reflashing:
// ml_stage(i, v) for all ML_PARAMS numbers (mean, std, W1, b1, W2, b2 in that order), then ml_use(id).
#define ML_PARAMS (6 + 6 + 12 * 6 + 12 + 4 * 12 + 4)
bool ml_stage(int i, float v);
bool ml_use(uint32_t id);            // false if a number is missing: the old model stays
void ml_builtin(void);               // back to model_weights.h
uint32_t ml_model_id(void);          // 0 = built-in
