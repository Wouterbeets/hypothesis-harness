/* Unitree's pretrained G1 leg walker (unitree_rl_gym deploy/pre_train/g1/motion.pt, BSD-3, see LICENSE.unitree_rl_gym).
 * LSTM 64 -> 32 ELU -> 12. Call once every 10 ticks of 2 ms and hold the joint targets in between.
 * Observation, 47 numbers:
 *   0-2   pelvis angular velocity, body frame, rad/s, x0.25  (qvel[3..5])
 *   3-5   gravity direction in the pelvis frame, walker_gravity()
 *   6-8   command: vx*2, vy*2, yaw rate*0.25  (all 0 = step in place)
 *   9-20  leg joint angle - WALKER_Q0   (left: hip pitch, roll, yaw, knee, ankle pitch, roll; then right)
 *   21-32 leg joint speed x0.05
 *   33-44 the previous raw output
 *   45-46 sin, cos of 2 pi * (time mod 0.8 s) / 0.8
 * Joint target = WALKER_Q0 + 0.25 * output. */
#ifndef WALKER_H
#define WALKER_H
#include <math.h>
#include <stdio.h>
#include <string.h>
static const float WALKER_Q0[12] = { -.1f, 0, 0, .3f, -.2f, 0, -.1f, 0, 0, .3f, -.2f, 0 };
typedef struct { float Wi[256][47], Wh[256][64], bi[256], W2[32][64], b2[32], W4[12][32], b4[12]; } WalkerW;
typedef struct { float h[64], c[64], last[12]; } Walker;    /* private memory: zero it at reset */
static inline int walker_load(WalkerW *w, const char *path) {
    FILE *f = fopen(path, "rb"); if (!f) return 0;
    int ok = fread(w, sizeof *w, 1, f) == 1; fclose(f); return ok;
}
static inline void walker_gravity(const double q[4], float g[3]) {   /* q = w x y z, free joint */
    g[0] = 2 * (-q[3] * q[1] + q[0] * q[2]); g[1] = -2 * (q[3] * q[2] + q[0] * q[1]); g[2] = 1 - 2 * (q[0] * q[0] + q[3] * q[3]);
}
static inline float walker_sg(float x) { return 1 / (1 + expf(-x)); }
static inline void walker_net(const WalkerW *w, Walker *s, const float o[47], float a[12]) {
    float z[256], y[32];
    for (int i = 0; i < 256; i++) {
        float v = w->bi[i];
        for (int j = 0; j < 47; j++) v += w->Wi[i][j] * o[j];
        for (int j = 0; j < 64; j++) v += w->Wh[i][j] * s->h[j];
        z[i] = v;
    }
    for (int i = 0; i < 64; i++) {
        s->c[i] = walker_sg(z[64 + i]) * s->c[i] + walker_sg(z[i]) * tanhf(z[128 + i]);
        s->h[i] = walker_sg(z[192 + i]) * tanhf(s->c[i]);
    }
    for (int i = 0; i < 32; i++) { float v = w->b2[i]; for (int j = 0; j < 64; j++) v += w->W2[i][j] * s->h[j]; y[i] = v > 0 ? v : expm1f(v); }
    for (int i = 0; i < 12; i++) { float v = w->b4[i]; for (int j = 0; j < 32; j++) v += w->W4[i][j] * y[j]; a[i] = v; }
    memcpy(s->last, a, sizeof s->last);
}
/* Straight from MuJoCo state: qpos/qvel with the free joint first, legs next (both G1 files order them this way). target[12] = joint angles. */
static inline void walker_act(const WalkerW *w, Walker *s, const double *qpos, const double *qvel, double t, const float cmd[3], float target[12]) {
    float o[47], a[12]; double ph = fmod(t, 0.8) / 0.8 * 2 * M_PI;
    for (int i = 0; i < 3; i++) o[i] = 0.25f * qvel[3 + i];
    walker_gravity(qpos + 3, o + 3);
    o[6] = 2 * cmd[0]; o[7] = 2 * cmd[1]; o[8] = 0.25f * cmd[2];
    for (int i = 0; i < 12; i++) { o[9 + i] = qpos[7 + i] - WALKER_Q0[i]; o[21 + i] = 0.05f * qvel[6 + i]; o[33 + i] = s->last[i]; }
    o[45] = sin(ph); o[46] = cos(ph);
    walker_net(w, s, o, a);
    for (int i = 0; i < 12; i++) target[i] = WALKER_Q0[i] + 0.25f * a[i];
}
#endif
