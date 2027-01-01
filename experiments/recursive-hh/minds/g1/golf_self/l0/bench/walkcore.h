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
