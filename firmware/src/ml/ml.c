// Measurement classifier: MLP 6-12-4 (ReLU, softmax) with weights from tools/train_classifier.py.
#include "ml.h"
#include "model_weights.h"
#include <math.h>
#include <string.h>

#if !MLP_TRAINED
#error "model_weights.h has no trained model: run tools/train_classifier.py first"
#endif
_Static_assert(MLP_IN == FEAT_COUNT && MLP_OUT == CLS_COUNT, "model_weights.h does not match the features / classes");

const char *const CLS_NAME[CLS_COUNT] = {"CONNECTED", "OPEN", "RESISTIVE", "BAD_CONTACT"};

// The model in use: the built-in one from model_weights.h, or one sent over USB (MLP command, kept until power-off).
typedef struct { float mean[MLP_IN], std[MLP_IN], w1[MLP_HID][MLP_IN], b1[MLP_HID], w2[MLP_OUT][MLP_HID], b2[MLP_OUT]; } model_t;
_Static_assert(sizeof(model_t) == ML_PARAMS * sizeof(float), "ML_PARAMS does not match the model size");
static model_t live, staged;
static uint32_t live_id, staged_mask[(ML_PARAMS + 31) / 32];
static bool ready;

void ml_builtin(void) {
    memcpy(live.mean, MLP_MEAN, sizeof live.mean); memcpy(live.std, MLP_STD, sizeof live.std);
    memcpy(live.w1, MLP_W1, sizeof live.w1); memcpy(live.b1, MLP_B1, sizeof live.b1);
    memcpy(live.w2, MLP_W2, sizeof live.w2); memcpy(live.b2, MLP_B2, sizeof live.b2);
    live_id = 0; ready = true;
}

bool ml_stage(int i, float v) {
    if (i < 0 || i >= ML_PARAMS) return false;
    if (i == 0) memset(staged_mask, 0, sizeof staged_mask);             // a new upload starts at parameter 0
    ((float *)&staged)[i] = v;
    staged_mask[i / 32] |= 1u << (i % 32);
    return true;
}

bool ml_use(uint32_t id) {
    for (int i = 0; i < ML_PARAMS; i++) if (!(staged_mask[i / 32] & (1u << (i % 32)))) return false;
    for (int i = 0; i < MLP_IN; i++) if (!(staged.std[i] > 0)) return false;
    live = staged; live_id = id; ready = true;
    return true;
}

uint32_t ml_model_id(void) { return live_id; }

void classify(const features_t *f, cls_result_t *o) {
    if (!ready) ml_builtin();
    float x[MLP_IN], h[MLP_HID], z[MLP_OUT], zmax = -1e30f, s = 0;
    for (int i = 0; i < MLP_IN; i++) x[i] = (f->f[i] - live.mean[i]) / live.std[i];
    for (int j = 0; j < MLP_HID; j++) {
        float a = live.b1[j];
        for (int i = 0; i < MLP_IN; i++) a += live.w1[j][i] * x[i];
        h[j] = a > 0 ? a : 0;                                            // ReLU
    }
    for (int k = 0; k < MLP_OUT; k++) {
        float a = live.b2[k];
        for (int j = 0; j < MLP_HID; j++) a += live.w2[k][j] * h[j];
        z[k] = a; if (a > zmax) zmax = a;
    }
    for (int k = 0; k < MLP_OUT; k++) { z[k] = expf(z[k] - zmax); s += z[k]; }   // softmax
    o->cls = CLS_CONNECTED; o->conf = 0;
    for (int k = 0; k < MLP_OUT; k++) { o->prob[k] = z[k] / s; if (o->prob[k] > o->conf) { o->conf = o->prob[k]; o->cls = (cls_t)k; } }
}
