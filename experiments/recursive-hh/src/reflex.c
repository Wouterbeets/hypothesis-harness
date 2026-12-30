#include "hh.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

/* W is stored column-major: for each input, its weights to every output, padded to 16. */
static int pad(int n) { return (n + 15) & ~15; }
static float *fvec(int n) { float *p = aligned_alloc(64, sizeof(float) * pad(n)); memset(p, 0, sizeof(float) * pad(n)); return p; }

static inline void affine(const float *restrict W, const float *restrict x, int in, int out, float *restrict y) {
    int s = pad(out);
    W = __builtin_assume_aligned(W, 64); y = __builtin_assume_aligned(y, 64);
    int j = 0;
    for (; j + 4 <= in; j += 4) {
        const float a = x[j], b = x[j+1], c = x[j+2], d = x[j+3];
        const float *restrict w0 = W + (size_t)j * s, *restrict w1 = w0 + s, *restrict w2 = w1 + s, *restrict w3 = w2 + s;
        for (int i = 0; i < s; i++) y[i] += a * w0[i] + b * w1[i] + c * w2[i] + d * w3[i];
    }
    for (; j < in; j++) { const float a = x[j]; const float *restrict w = W + (size_t)j * s; for (int i = 0; i < s; i++) y[i] += a * w[i]; }
}
static inline void hswish(float *restrict y, int n) {
    for (int i = 0; i < n; i++) { float t = y[i] * (1 / 6.0f) + 0.5f; t = t < 0 ? 0 : t > 1 ? 1 : t; y[i] *= t; }
}
#define BUF(name, n) float name[n] __attribute__((aligned(64)))

static void net_tail(const Net *n, float *h1, float *out) {       /* h1: first layer before activation; out holds the skip */
    BUF(h2, 512);
    hswish(h1, pad(n->h));
    memcpy(h2, n->b2, sizeof(float) * pad(n->h));
    affine(n->W2, h1, n->h, n->h, h2);
    hswish(h2, pad(n->h));
    affine(n->W3, h2, n->h, n->out, out);
}

static int rd(FILE *f, float *dst, int n) { return fread(dst, 4, n, f) == (size_t)n; }
static int rd_mat(FILE *f, float **W, int in, int out) {
    int s = pad(out); *W = fvec(in * s);
    for (int j = 0; j < in; j++) if (!rd(f, *W + (size_t)j * s, out)) return 0;
    return 1;
}
static int rd_net(FILE *f, Net *n, int in, int h, int out) {
    n->in = in; n->h = h; n->out = out;
    n->b1 = fvec(h); n->b2 = fvec(h); n->b3 = fvec(out);
    return rd_mat(f, &n->W1, in, h) && rd(f, n->b1, h) && rd_mat(f, &n->W2, h, h) && rd(f, n->b2, h)
        && rd_mat(f, &n->W3, h, out) && rd(f, n->b3, out) && rd_mat(f, &n->S, in, out);
}

/* A V is shown to a net as pull = w*(g-x) and w. A motor command is shown as it is. */
static void enc_v(const float *V, const float *x, int nv, float *e) {
    for (int i = 0; i < nv; i++) { e[i] = V[nv + i] * (V[i] - x[i]); e[nv + i] = V[nv + i]; }
}

Reflex *reflex_load(const char *path, const World *w) {
    FILE *f = fopen(path, "rb"); if (!f) return NULL;
    Reflex *r = calloc(1, sizeof *r); int hp, hm;
    char line[256];
    if (!fgets(line, sizeof line, f) || sscanf(line, "HHR2 %d %d %d %d %d %d", &r->nx, &r->nv, &r->na, &r->is_v, &hp, &hm) != 6) goto bad;
    if (r->nx != w->nx || r->nv != w->nv || r->na != w->na || r->is_v != w->is_v || hp > 512 || hm > 512) { fprintf(stderr, "%s: wrong shape for this world\n", path); goto bad; }
    r->nev = 2 * r->nv; r->nea = r->na;
    r->sdx = fvec(r->nv); r->ascale = fvec(r->na); r->amu = fvec(r->nea); r->asd = fvec(r->nea);
    if (!rd(f, r->sdx, r->nv) || !rd(f, r->ascale, r->na) || !rd(f, r->amu, r->nea) || !rd(f, r->asd, r->nea)
        || !rd_net(f, &r->pi, r->nx + r->nev, hp, r->na) || !rd_net(f, &r->f, r->nx + r->nea, hm, r->nv)) { fprintf(stderr, "%s: short file\n", path); goto bad; }
    r->has_model = 1;
    const char *b = strrchr(path, '/'); snprintf(r->name, sizeof r->name, "%s", b ? b + 1 : path);
    char *dot = strrchr(r->name, '.'); if (dot) *dot = 0;
    fclose(f); return r;
bad:
    fclose(f); free(r); return NULL;
}

static int find(const char (*names)[HH_NAME], int n, const char *s) {
    for (int i = 0; i < n; i++) if (!strcmp(names[i], s)) return i;
    return -1;
}
/* A mind can patch a reflex in words:   OUT += c * IN + c0 [if GATE > t]     ('#' starts a comment) */
int reflex_rules(Reflex *r, const char *path, const World *w) {
    FILE *f = fopen(path, "r"); if (!f) return 0;
    char line[256]; int ln = 0;
    while (fgets(line, sizeof line, f)) {
        ln++; char *h = strchr(line, '#'); if (h) *h = 0;
        char o[HH_NAME], in[HH_NAME], g[HH_NAME], op; float c, c0 = 0, t = 0;
        int n = sscanf(line, " %23s += %f * %23s + %f if %23s %c %f", o, &c, in, &c0, g, &op, &t);
        if (n <= 0) continue;
        if (n < 4 || (n > 4 && n < 7) || r->nrule == 64) { fprintf(stderr, "%s:%d: cannot read rule\n", path, ln); fclose(f); return -1; }
        Rule q = { find(w->aname, w->na, o), find(w->xname, w->nx, in), -1, c, c0, t, 1 };
        if (n == 7) { q.gate = find(w->xname, w->nx, g); q.sign = op == '<' ? -1 : 1; if (q.gate < 0) q.out = -1; }
        if (q.out < 0 || q.in < 0 || !isfinite(c) || !isfinite(c0)) { fprintf(stderr, "%s:%d: unknown channel\n", path, ln); fclose(f); return -1; }
        r->rule[r->nrule++] = q;
    }
    fclose(f); return r->nrule;
}

static void rest(const Reflex *r, const float *Vin, float *a) {
    if (r->is_v) memcpy(a, Vin, sizeof(float) * r->na); else memset(a, 0, sizeof(float) * r->na);
}

void reflex_act(const Reflex *r, const float *x, const float *Vin, float *a) {
    rest(r, Vin, a);
    if (r->has_model) {
        BUF(in, 2 * HH_MAXX + HH_MAXA); BUF(h, 512); BUF(o, HH_MAXA + 16);
        memcpy(in, x, sizeof(float) * r->nx); enc_v(Vin, x, r->nv, in + r->nx);
        memcpy(h, r->pi.b1, sizeof(float) * pad(r->pi.h)); memcpy(o, r->pi.b3, sizeof(float) * pad(r->na));
        affine(r->pi.W1, in, r->pi.in, r->pi.h, h); affine(r->pi.S, in, r->pi.in, r->na, o);
        net_tail(&r->pi, h, o);
        for (int i = 0; i < r->na; i++) a[i] += r->ascale[i] * tanhf(o[i]);
    }
    for (int k = 0; k < r->nrule; k++) {
        const Rule *q = &r->rule[k];
        if (q->gate < 0 || q->sign * (x[q->gate] - q->t) > 0) a[q->out] += q->c * x[q->in] + q->c0;
    }
    if (r->is_v) for (int i = 0; i < r->nv; i++) {
        a[i] = fminf(8, fmaxf(-8, a[i])); a[r->nv + i] = fminf(1, fmaxf(0, a[r->nv + i]));
    } else for (int i = 0; i < r->na; i++) a[i] = fminf(1, fmaxf(-1, a[i]));
}

static void enc_a(const Reflex *r, const float *x, const float *a, float *e) {
    if (r->is_v) enc_v(a, x, r->nv, e); else memcpy(e, a, sizeof(float) * r->na);
}

void reflex_predict(const Reflex *r, const float *x, int n, const float *const *a, float *out) {
    int nv = r->nv;
    if (!r->has_model) { for (int k = 0; k < n; k++) memcpy(out + k * nv, x, sizeof(float) * nv); return; }
    BUF(h0, 512); BUF(o0, HH_MAXX + 16); BUF(h, 512); BUF(o, HH_MAXX + 16); BUF(e, HH_MAXA + 16);
    int H = r->f.h, s = pad(H), so = pad(nv);
    memcpy(h0, r->f.b1, 4 * s); memcpy(o0, r->f.b3, 4 * so);
    affine(r->f.W1, x, r->nx, H, h0); affine(r->f.S, x, r->nx, nv, o0);
    for (int k = 0; k < n; k++) {
        enc_a(r, x, a[k], e);
        memcpy(h, h0, 4 * s); memcpy(o, o0, 4 * so);
        affine(r->f.W1 + (size_t)r->nx * s, e, r->nea, H, h); affine(r->f.S + (size_t)r->nx * so, e, r->nea, nv, o);
        net_tail(&r->f, h, o);
        for (int i = 0; i < nv; i++) out[k * nv + i] = x[i] + r->sdx[i] * o[i];
    }
}

float reflex_odd(const Reflex *r, const float *x, const float *a) {
    if (!r->has_model) return 0;
    float e[HH_MAXA], s = 0; enc_a(r, x, a, e);
    for (int i = 0; i < r->nea; i++) { float d = fabsf(e[i] - r->amu[i]) / (r->asd[i] + 1e-3f) - 2; if (d > 0) s += d > 4 ? 4 : d; }
    return s / r->nea;
}
