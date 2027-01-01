#include "core.h"
int vi(void) { return VI; }
void val_feats(const float *R, int n, float *out) { for (int i = 0; i < n; i++) { St s; memset(&s, 0, sizeof s); st_rec(&s, R + 142 * i, i ? R + 142 * (i - 1) : 0); val_in(&s, out + VI * i); } }
int dyn_feats(const float *R, int n, float *out) { int k = 0; for (int i = 0; i < n; i++) { St s; st_rec(&s, R + 142 * i, i ? R + 142 * (i - 1) : 0); float c[15]; for (int j = 0; j < 5; j++) memcpy(c + 3 * j, R + 142 * (i + j < n ? i + j : n - 1) + 137, 12); k = dyn_in(&s, c, out + DI * i); } return k; }
// how good is the chained belief? H steps of five ticks; out: predicted X Y yaw bx by
void chain(const float *R, int i, int H, const float *w, const float *ys, double *out) { St s; st_rec(&s, R + 142 * i, R + 142 * (i - 1)); float e[2] = { 0, 0 }, p; for (int h = 0; h < H; h++) { float c[15]; for (int j = 0; j < 5; j++) memcpy(c + 3 * j, R + 142 * (i + 5 * h + j) + 137, 12); dyn_step(&s, w, ys, c, e, &p); } out[0] = s.X; out[1] = s.Y; out[2] = s.yaw; out[3] = s.bx; out[4] = s.by; }
