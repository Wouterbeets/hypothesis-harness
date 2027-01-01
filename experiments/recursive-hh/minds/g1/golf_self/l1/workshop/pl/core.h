// what I believe about my body and the ball (dyn) and about the future (val). Shared by the reflex and by the training
#include <math.h>
#include <string.h>
enum { DI = 84, DH = 192, DO = 64, VI = 52, VH = 64, NS = 55 };
typedef struct { float S[NS], ph[2], rel[2], bv[2], cp[3]; double X, Y, yaw, bx, by, hx, hy; float ch, mode; int sunk, out; } St;
static float clf(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
#define DEC_ .17f
static void coast(const float *bv, float T, float *d, float *v) { float s = sqrtf(bv[0] * bv[0] + bv[1] * bv[1]) + 1e-9f, t = fminf(T, s / DEC_), g = (s * t - .5f * DEC_ * t * t) / s, k = fmaxf(0, s - DEC_ * T) / s; d[0] = bv[0] * g; d[1] = bv[1] * g; v[0] = bv[0] * k; v[1] = bv[1] * k; }
// 79 raw numbers (S ph rel bv, 6 commands) -> net input. Must be what dyn.py calls inp()
static int dyn_in(const St *s, const float *cmd, float *o) {
    int n = 0; for (int i = 0; i < NS; i++) o[n++] = clf(s->S[i], -4, 4); o[n++] = s->ph[0]; o[n++] = s->ph[1];
    float d = hypotf(s->rel[0], s->rel[1]), near = clf(1.6f - d, 0, 1);
    for (int f = 0; f < 2; f++) for (int k = 0; k < 2; k++) o[n++] = clf(s->rel[k] - .2f * s->S[51 + 2 * f + k], -.6f, .6f) / .2f * near;
    for (int k = 0; k < 2; k++) o[n++] = clf(s->rel[k], -.6f, .6f) / .2f * near;
    o[n++] = near; for (int k = 0; k < 2; k++) o[n++] = s->bv[k] / .5f * near;
    for (int k = 0; k < 3; k++) o[n++] = s->cp[k]; for (int k = 0; k < 15; k++) o[n++] = cmd[k]; return n;
}
static void net2(const float *w, int ni, int nh, int no, const float *x, float *y) {     // in - h - h - out, leaky
    float a[256], b[256]; const float *W = w, *B;
    for (int l = 0; l < 3; l++) {
        int in = l ? nh : ni, on = l < 2 ? nh : no; const float *u = l == 0 ? x : l == 1 ? a : b; float *o = l == 0 ? a : l == 1 ? b : y; float t[256]; B = W + in * on; memcpy(t, B, 4 * on);
        int i = 0; for (; i + 4 <= in; i += 4) { float u0 = u[i], u1 = u[i + 1], u2 = u[i + 2], u3 = u[i + 3]; const float *p = W + i * on, *q = p + on, *r = q + on, *z = r + on; for (int j = 0; j < on; j++) t[j] += u0 * p[j] + u1 * q[j] + u2 * r[j] + u3 * z[j]; }
        for (; i < in; i++) { const float *p = W + i * on; for (int j = 0; j < on; j++) t[j] += u[i] * p[j]; }
        if (l < 2) for (int j = 0; j < on; j++) o[j] = t[j] > 0 ? t[j] : .05f * t[j]; else memcpy(o, t, 4 * on); W = B + on;
    }
}
static float seg(float ax, float ay, float bx, float by) { float dx = bx - ax, dy = by - ay, t = -(ax * dx + ay * dy) / (dx * dx + dy * dy + 1e-9f); t = clf(t, 0, 1); return hypotf(ax + t * dx, ay + t * dy); }
static void val_in(const St *s, float *o) {
    int n = 0; double c = cos(s->yaw), q = sin(s->yaw); float hx0 = s->hx - s->bx, hy0 = s->hy - s->by, h[2] = { c * hx0 + q * hy0, -q * hx0 + c * hy0 }, r = hypotf(s->rel[0], s->rel[1]), go[2], z[2];
    coast(s->bv, 60, go, z); float R[2] = { s->rel[0] + go[0], s->rel[1] + go[1] }, hr[2] = { h[0] - go[0], h[1] - go[1] }, rr = hypotf(R[0], R[1]), hd = hypotf(h[0], h[1]), hrd = hypotf(hr[0], hr[1]), bs = hypotf(s->bv[0], s->bv[1]);
    o[n++] = s->rel[0] / (r + .1f); o[n++] = s->rel[1] / (r + .1f); o[n++] = logf(r + .1f); o[n++] = r / 2; float nr = expf(-r * r / .36f);
    o[n++] = nr; o[n++] = nr * s->rel[0] / .3f; o[n++] = nr * s->rel[1] / .3f; for (int f = 0; f < 2; f++) for (int k = 0; k < 2; k++) o[n++] = nr * (s->rel[k] / .2f - s->S[51 + 2 * f + k]);
    o[n++] = s->bv[0]; o[n++] = s->bv[1]; o[n++] = bs;
    o[n++] = R[0] / (rr + .1f); o[n++] = R[1] / (rr + .1f); o[n++] = logf(rr + .1f); o[n++] = rr / 2;
    o[n++] = h[0] / (hd + .1f); o[n++] = h[1] / (hd + .1f); o[n++] = hd / 2;
    o[n++] = hr[0] / (hrd + .2f); o[n++] = hr[1] / (hrd + .2f); o[n++] = hrd / 2; o[n++] = logf(hrd + .2f);
    float near = seg(h[0], h[1], h[0] - go[0], h[1] - go[1]); o[n++] = near / 2; o[n++] = 1 / (1 + expf((near - .4f) / .08f)); o[n++] = 1 / (1 + expf((near - .5f) / .3f));
    float ux = hr[0] / (hrd + .01f), uy = hr[1] / (hrd + .01f); float be = (R[0] * ux + R[1] * uy), as = (-R[0] * uy + R[1] * ux); o[n++] = clf(be, -3, 3); o[n++] = clf(fabsf(as), 0, 3); o[n++] = expf(-as * as / .02f) * (be > 0); o[n++] = expf(-as * as / .1f - (be - .5f) * (be - .5f) / .1f);
    float uy0 = h[1] / (hd + .01f), ux0 = h[0] / (hd + .01f), be0 = s->rel[0] * ux0 + s->rel[1] * uy0, as0 = -s->rel[0] * uy0 + s->rel[1] * ux0; o[n++] = clf(be0, -2, 2); o[n++] = clf(as0, -2, 2) ; 
    for (int k = 0; k < 2; k++) o[n++] = s->S[5 + k] * .3f / .5f; o[n++] = s->S[10]; o[n++] = s->S[1]; o[n++] = s->S[2]; o[n++] = s->ph[0]; o[n++] = s->ph[1];
    float pd = hypot(s->X, s->Y), px = -(c * s->X + q * s->Y), py = -(-q * s->X + c * s->Y); o[n++] = px / (pd + .3f); o[n++] = py / (pd + .3f); o[n++] = pd / 2; o[n++] = s->ch; o[n++] = clf(.5f - s->ch, 0, 1) * pd; o[n++] = s->mode; o[n++] = s->mode * pd;
    float gx = c * go[0] - q * go[1], gy = q * go[0] + c * go[1], e0 = fmax(fabs(s->bx), fabs(s->by)), e1 = fmax(fabs(s->bx + gx), fabs(s->by + gy)); o[n++] = e0 / 3; o[n++] = e1 / 3; o[n++] = 1 / (1 + expf((4.9f - e1) / .15f));
    while (n < VI) o[n++] = 0;
}
// one record of 142 floats (see rec) -> state
static void st_rec(St *s, const float *r, const float *rp) {
    const float *x = r + 1, *q = r + 115, *b = r + 122, *bv = r + 131; s->yaw = atan2(2 * (q[3] * q[6] + q[4] * q[5]), 1 - 2 * (q[5] * q[5] + q[6] * q[6])); double c = cos(s->yaw), z = sin(s->yaw);
    for (int i = 0; i < 15; i++) s->S[i] = x[i]; for (int i = 0; i < 36; i++) s->S[15 + i] = x[22 + i];
    s->X = q[0]; s->Y = q[1]; s->bx = b[0]; s->by = b[1]; double dx = s->bx - s->X, dy = s->by - s->Y; s->rel[0] = c * dx + z * dy; s->rel[1] = -z * dx + c * dy; s->bv[0] = c * bv[0] + z * bv[1]; s->bv[1] = -z * bv[0] + c * bv[1];
    for (int k = 0; k < 4; k++) s->S[51 + k] = (s->rel[k & 1] - .1f * x[91 + 13 + k]) / .2f;
    double a = r[0] * 2 * M_PI / .8; s->ph[0] = sin(a); s->ph[1] = cos(a); for (int k = 0; k < 3; k++) s->cp[k] = rp ? rp[137 + k] : 0;
    double ax = x[91 + 3], ay = x[91 + 4], ad = x[91 + 5]; s->hx = s->bx + (c * ax - z * ay) * ad; s->hy = s->by + (z * ax + c * ay) * ad; s->ch = x[91 + 11]; s->mode = r[140]; s->sunk = s->out = 0;
}
// five ticks further under 5 commands. e: two normal numbers, the luck of the kick. Returns the chance to fall; *prog gets the metres won
static float dyn_step(St *s, const float *w, const float *ys, const float *cmd, const float *e, float *prog) {
    float in[DI + 8], o[DO]; dyn_in(s, cmd, in); net2(w, DI, DH, DO, in, o); float cd[2], cv[2]; coast(s->bv, .4f, cd, cv); float sg = expf(clf(o[63], -2.5f, 1.5f)); double c = cos(s->yaw), z = sin(s->yaw);
    float db[2] = { cd[0] + .1f * (o[58] + e[0] * sg * .9f), cd[1] + .1f * (o[59] + e[1] * sg * .9f) }, nv[2] = { cv[0] + .2f * (o[60] + e[0] * sg), cv[1] + .2f * (o[61] + e[1] * sg) };
    if (hypotf(s->rel[0], s->rel[1]) > 1.3f) db[0] = cd[0], db[1] = cd[1], nv[0] = cv[0], nv[1] = cv[1];
    for (int i = 0; i < NS; i++) s->S[i] += o[i] * ys[i]; float dx = .1f * o[55] * ys[55], dy = .1f * o[56] * ys[56], da = .2f * o[57] * ys[57];
    double was = hypot(s->hx - s->bx, s->hy - s->by), nx = s->bx + c * db[0] - z * db[1], ny = s->by + z * db[0] + c * db[1]; float near = seg(s->hx - s->bx, s->hy - s->by, s->hx - nx, s->hy - ny);
    s->bx = nx; s->by = ny; if (!s->sunk && !s->out) { if (near < .4f) *prog = was - .4f, s->sunk = 1; else *prog = was - hypot(s->hx - nx, s->hy - ny); if (!s->sunk && (fabs(nx) > 5 || fabs(ny) > 5)) s->out = 1; } else *prog = 0;
    s->X += c * dx - z * dy; s->Y += z * dx + c * dy; s->yaw += da; s->ph[0] = -s->ph[0]; s->ph[1] = -s->ph[1]; for (int k = 0; k < 3; k++) s->cp[k] = cmd[12 + k];
    double wx = c * nv[0] - z * nv[1], wy = z * nv[0] + c * nv[1]; c = cos(s->yaw); z = sin(s->yaw); s->bv[0] = c * wx + z * wy; s->bv[1] = -z * wx + c * wy; double rx = s->bx - s->X, ry = s->by - s->Y; s->rel[0] = c * rx + z * ry; s->rel[1] = -z * rx + c * ry;
    return 1 / (1 + expf(-o[62])) / 3;      // it says: down within 1.2 s
}
