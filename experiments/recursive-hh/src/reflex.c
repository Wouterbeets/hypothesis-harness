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
char hh_skill[32]; char hh_err[200]; int hh_words; __thread const float *hh_was;
#define BUF(name, n) float name[n] __attribute__((aligned(64)))

static void net_tail(const Net *n, const float *D, float *h1, float *h2, float *out) { /* h1: first layer before activation; out holds the skip */
    hswish(h1, pad(n->h));
    memcpy(h2, n->b2, sizeof(float) * pad(n->h));
    affine(n->W2, h1, n->h, n->h, h2);
    hswish(h2, pad(n->h));
    affine(n->W3, h2, n->h, n->out, out);
    if (D) affine(D, h2, n->h, n->out, out);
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

/* A V is shown to a net as pull = w*(g-x), w, the driver bet, and the bare wish w*g. A motor command is shown as it is. */
static void enc_v(const float *V, const float *x, int nv, float *e) {
    for (int i = 0; i < nv; i++) { e[i] = V[nv + i] * (V[i] - x[i]); e[nv + i] = V[nv + i]; }
    for (int i = 0; i < HH_SLOT; i++) e[2 * nv + i] = hh_words && i >= HH_SLOT - 4 ? 0 : V[2 * nv + i];      /* free words are not physics */
    for (int i = 0; i < nv; i++) e[2 * nv + HH_SLOT + i] = V[nv + i] * V[i];
}

Reflex *reflex_load(const char *path, const World *w) {
    FILE *f = fopen(path, "rb"); if (!f) return NULL;
    Reflex *r = calloc(1, sizeof *r); int hp, hm;
    char line[256];
    if (!fgets(line, sizeof line, f) || sscanf(line, "HHR5 %d %d %d %d %d %d", &r->nx, &r->nv, &r->na, &r->is_v, &hp, &hm) != 6) goto bad;
    if (r->nx != w->nx || r->nv != w->nv || r->na != w->na || r->is_v != w->is_v || hp > 512 || hm > 512) { fprintf(stderr, "%s: wrong shape for this world\n", path); goto bad; }
    r->nev = NEV(r->nv); r->nea = r->is_v ? NEV(r->nv) : r->na;
    r->sdx = fvec(NP(r->nx)); r->ascale = fvec(r->na); r->amu = fvec(r->nea); r->asd = fvec(r->nea);
    if (!rd(f, r->sdx, NP(r->nx)) || !rd(f, r->ascale, r->na) || !rd(f, r->amu, r->nea) || !rd(f, r->asd, r->nea) || !rd(f, r->who, HH_SLOT)
        || !rd_net(f, &r->pi, r->nx + r->nev, hp, r->na) || !rd_net(f, &r->f, r->nx + r->nea, hm, NP(r->nx))) { fprintf(stderr, "%s: short file\n", path); goto bad; }
    r->has_model = 1; r->nt = NTAIL(w);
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
/* A mind can patch a reflex in words, one line per term ('#' starts a comment):
 *     OUT += c * A [* B] [+ c0] [if G > t [and G2 < t2 [and G3 > t3]]]        or   OUT += c0 [if ...]
 * A, B and G are channels, sensors, my.g.X / my.w.X / my.say.K (what my parent asked) or was.OUT (what I did last tick). */
static int source(const World *w, const char *s) {
    int i = find(w->xname, w->nx + w->naux, s); if (i >= 0) return i;
    int nv = w->nv; if (!strncmp(s, "my.g.", 5)) { if ((i = find(w->xname, nv, s + 5)) >= 0) return HH_MY + i; i = find(w->xname + w->nx, w->naux, s + 5); return i < 0 ? -1 : HH_MY + NVA(nv) + i; }
    if (!strncmp(s, "my.w.", 5)) { if ((i = find(w->xname, nv, s + 5)) >= 0) return HH_MY + nv + i; i = find(w->xname + w->nx, w->naux, s + 5); return i < 0 ? -1 : HH_MY + NVA(nv) + w->naux + i; }
    if (!strncmp(s, "my.say.", 7) && s[7] >= '0' && s[7] < '4') return HH_MY + 2 * nv + HH_SLOT - 4 + s[7] - '0';
    if (!strncmp(s, "was.", 4)) return (i = find(w->aname, w->na + NTAIL(w), s + 4)) < 0 ? -1 : HH_WAS + i;
    return -1;
}
static int number(const char *s, float *v) { char *e; *v = strtof(s, &e); return e != s && !*e && isfinite(*v); }
int reflex_rules(Reflex *r, const char *path, const World *w) {
    FILE *f = fopen(path, "r"); if (!f) return 0;
    char line[400]; int ln = 0; hh_skill[0] = 0; static __thread char al[40][24];
    while (fgets(line, sizeof line, f)) {
        ln++; char *h = strchr(line, '#'); if (h) *h = 0;
        char *t[40], *sv; int n = 0; for (char *k = strtok_r(line, " \t\r\n", &sv); k && n < 40; k = strtok_r(NULL, " \t\r\n", &sv)) t[n++] = k;
        if (!n) continue;
        if (n == 2 && !strcmp(t[0], "skill")) { snprintf(hh_skill, sizeof hh_skill, "%.20s", t[1]); continue; }
        if (hh_words) for (int i = 0; i < n; i++) { char *z = strstr(t[i], "price."); if (!z || z - t[i] > 4) continue; const char *q = z + 6; int k = !strcmp(q, "battery") ? 3 : !strcmp(q, "hole") ? 2 : !strcmp(q, "near") ? 1 : -1; if (k > 0) { snprintf(al[i], 24, "%.*ssay.%d", (int)(z - t[i]), t[i], k); t[i] = al[i]; } }     /* prices are the free slots under their one fixed meaning */
        if (n == 2 && !strcmp(t[0], "onto")) { snprintf(r->ontoname, sizeof r->ontoname, "%s", t[1]); continue; }
        Rule q = { find(w->aname, w->na + NTAIL(w), t[0]), 0, -1, 0, 0, 0, 1, -1, -1, -1, 0, 0, 0, 0 }; const char *bad = NULL; int i = 3;
        if (r->nrule == HH_RULES) bad = "too many rules"; else if (n < 3 || strcmp(t[1], "+=")) bad = "expected OUT += ..."; else if (q.out < 0) bad = t[0]; else if (!number(t[2], &q.c)) bad = t[2];
        if (!bad && (n == 3 || strcmp(t[3], "*"))) { q.c0 = q.c; q.c = 0; }
        else if (!bad) {
            if (n < 5 || (q.in = source(w, t[4])) < 0) bad = n < 5 ? "expected a channel after *" : t[4]; i = 5;
            if (!bad && i + 1 < n && !strcmp(t[i], "*")) { if ((q.by = source(w, t[i + 1])) < 0) bad = t[i + 1]; i += 2; }
            if (!bad && i + 1 < n && (!strcmp(t[i], "+") || !strcmp(t[i], "-"))) { if (!number(t[i + 1], &q.c0)) bad = t[i + 1]; if (t[i][0] == '-') q.c0 = -q.c0; i += 2; }
        }
        for (int g = 0; !bad && i < n; g++, i += 4) {
            if (g > 2 || i + 3 >= n || strcmp(t[i], g ? "and" : "if") || (strcmp(t[i + 2], ">") && strcmp(t[i + 2], "<"))) { bad = t[i]; break; }
            int at = source(w, t[i + 1]); float v, s = t[i + 2][0] == '<' ? -1 : 1; if (at < 0) { bad = t[i + 1]; break; } if (!number(t[i + 3], &v)) { bad = t[i + 3]; break; }
            if (g == 0) q.gate = at, q.t = v, q.sign = s; else if (g == 1) q.gate2 = at, q.t2 = v, q.s2 = s; else q.gate3 = at, q.t3 = v, q.s3 = s;
        }
        if (bad) { snprintf(hh_err, sizeof hh_err, "line %d, near \"%s\"", ln, bad); fprintf(stderr, "%s:%d: cannot read \"%s\"\n", path, ln, bad); fclose(f); return -1; }
        r->rule[r->nrule++] = q;
    }
    fclose(f); return r->nrule;
}

static void enc_a(const Reflex *r, const float *x, const float *a, float *e);
static void rest(const Reflex *r, const float *Vin, const float *base, float *a) {
    if (r->mind && base) { memcpy(a, base, sizeof(float) * (r->na + r->nt)); return; }
    if (r->nt) memcpy(a + r->na, Vin + r->na, sizeof(float) * r->nt);
    if (r->is_v) { memcpy(a, Vin, 8 * r->nv); memcpy(a + 2 * r->nv, r->who, 4 * HH_SLOT); if (hh_words) memcpy(a + 2 * r->nv + HH_SLOT - 4, Vin + 2 * r->nv + HH_SLOT - 4, 16); } else if (base) memcpy(a, base, sizeof(float) * r->na); else memset(a, 0, sizeof(float) * r->na);
}

void reflex_act(const Reflex *r, const float *x, const float *Vin, const float *base, float *a) {
    rest(r, Vin, base, a);
    if (r->fn) r->fn(r->mem, x, Vin, a);
    if (r->has_model) {
        BUF(in, 2 * HH_MAXX + HH_MAXA); BUF(h, 512); BUF(o, HH_MAXA + 16);
        memcpy(in, x, sizeof(float) * r->nx); enc_v(Vin, x, r->nv, in + r->nx);
        memcpy(h, r->pi.b1, sizeof(float) * pad(r->pi.h)); memcpy(o, r->pi.b3, sizeof(float) * pad(r->na));
        affine(r->pi.W1, in, r->pi.in, r->pi.h, h); affine(r->pi.S, in, r->pi.in, r->na, o);
        { BUF(h2, 512); net_tail(&r->pi, r->Dp, h, h2, o); if (r->bp) for (int i = 0; i < r->na; i++) o[i] += r->bp[i]; }
        for (int i = 0; i < r->na; i++) a[i] += r->ascale[i] * tanhf(o[i]);
    }
    for (int k = 0; k < r->nrule; k++) {
        const Rule *q = &r->rule[k];
#define SRC(i) ((i) < HH_MY ? x[i] : (i) < HH_WAS ? Vin[(i) - HH_MY] : hh_was ? hh_was[(i) - HH_WAS] : 0)
        if (q->gate >= 0 && !(q->sign * (SRC(q->gate) - q->t) > 0)) continue;
        if (q->gate2 >= 0 && !(q->s2 * (SRC(q->gate2) - q->t2) > 0)) continue;
        if (q->gate3 >= 0 && !(q->s3 * (SRC(q->gate3) - q->t3) > 0)) continue;
        a[q->out] += (q->c ? q->c * SRC(q->in) * (q->by >= 0 ? SRC(q->by) : 1) : 0) + q->c0;
    }
    reflex_clamp(r, a);
}
void reflex_free(Reflex *r) { cell_close(r->cell); free(r); }
void reflex_clamp(const Reflex *r, float *a) {
    for (int i = r->nt / 2; i < r->nt; i++) a[r->na + i] = fminf(10, fmaxf(0, a[r->na + i]));
    if (r->is_v) for (int i = 0; i < r->nv; i++) {
        a[i] = fminf(8, fmaxf(-8, a[i])); a[r->nv + i] = fminf(1, fmaxf(0, a[r->nv + i]));
        if (hh_words && i < 4) { float *z = a + 2 * r->nv + HH_SLOT - 4 + i; *z = fminf(8, fmaxf(-8, *z)); }
    } else for (int i = 0; i < r->na; i++) a[i] = fminf(1, fmaxf(-1, a[i]));
}

static void enc_a(const Reflex *r, const float *x, const float *a, float *e) {
    if (r->is_v) enc_v(a, x, r->nv, e); else memcpy(e, a, sizeof(float) * r->na);
}

void reflex_predict(const Reflex *r, const float *x, int n, const float *const *a, float *out) {
    int np = NP(r->nx);
    if (!r->has_model) { for (int k = 0; k < n; k++) memcpy(out + k * np, x, 4ul * np); return; }
    BUF(h0, 512); BUF(o0, HH_MAXX + 16); BUF(h, 512); BUF(h2, 512); BUF(o, HH_MAXX + 16); BUF(e, HH_MAXA + 16);
    int H = r->f.h, s = pad(H), so = pad(np);
    memcpy(h0, r->f.b1, 4 * s); memcpy(o0, r->f.b3, 4 * so);
    affine(r->f.W1, x, np, H, h0); affine(r->f.S, x, np, np, o0);   /* the harness's own channels stay out of the physics */
    for (int k = 0; k < n; k++) {
        enc_a(r, x, a[k], e);
        memcpy(h, h0, 4 * s); memcpy(o, o0, 4 * so);
        affine(r->f.W1 + (size_t)r->nx * s, e, r->nea, H, h); affine(r->f.S + (size_t)r->nx * so, e, r->nea, np, o);
        net_tail(&r->f, r->Df, h, h2, o); if (r->bf) for (int i = 0; i < np; i++) o[i] += r->bf[i];
        for (int i = 0; i < np; i++) out[k * np + i] = x[i] + r->sdx[i] * o[i];
    }
}

float reflex_odd(const Reflex *r, const float *x, const float *a) {
    if (!r->has_model) return 0;
    float e[HH_MAXA], s = 0; enc_a(r, x, a, e);
    for (int i = 0; i < r->nea; i++) { float d = fabsf(e[i] - r->amu[i]) / (r->asd[i] + 1e-3f) - 2; if (d > 0) s += d > 4 ? 4 : d; }
    return s / r->nea;
}

/* ---- learning on the job ---- */
void reflex_forget(Reflex *r) {
    if (!r->Df) return;
    memset(r->Df, 0, 4ul * r->f.h * pad(NP(r->nx))); memset(r->bf, 0, 4ul * pad(NP(r->nx)));
    memset(r->Dp, 0, 4ul * r->pi.h * pad(r->na)); memset(r->bp, 0, 4ul * pad(r->na)); r->elive = r->ebase = 0;
}
static void grow(Reflex *r) {
    if (r->Df) return;
    r->Df = fvec(r->f.h * pad(NP(r->nx))); r->bf = fvec(NP(r->nx)); r->Dp = fvec(r->pi.h * pad(r->na)); r->bp = fvec(r->na);
}
/* normalised LMS on the last layer; h is the input to it, err the wanted change of its output */
static void nlms(float *D, float *b, const float *h, int H, const float *err, int out, float rate) {
    float p = 1; for (int i = 0; i < H; i++) p += h[i] * h[i];
    int s = pad(out); float k = rate / p;
    for (int j = 0; j < H; j++) { float c = k * h[j]; if (c == 0) continue; float *d = D + (size_t)j * s; for (int i = 0; i < out; i++) d[i] += c * err[i]; }
    for (int i = 0; i < out; i++) b[i] += k * err[i];
}
static void model_fwd(const Reflex *r, const float *x, const float *a, float *z1, float *z2, float *h2, float *o) {
    BUF(in, HH_MAXX + HH_MAXA + 16); BUF(h1, 512); int H = r->f.h;
    memset(in, 0, 4 * r->nx); memcpy(in, x, 4 * NP(r->nx)); enc_a(r, x, a, in + r->nx);
    memcpy(z1, r->f.b1, 4 * pad(H)); affine(r->f.W1, in, r->f.in, H, z1); memcpy(h1, z1, 4 * pad(H)); hswish(h1, pad(H));
    memcpy(z2, r->f.b2, 4 * pad(H)); affine(r->f.W2, h1, H, H, z2); memcpy(h2, z2, 4 * pad(H)); hswish(h2, pad(H));
    memcpy(o, r->f.b3, 4 * pad(NP(r->nx))); affine(r->f.S, in, r->f.in, NP(r->nx), o); affine(r->f.W3, h2, H, NP(r->nx), o);
}
void reflex_learn_model(Reflex *r, const float *x, const float *a, const float *y, float rate, float fade) {
    if (!r->has_model) return;
    grow(r);
    BUF(z1, 512); BUF(z2, 512); BUF(h2, 512); BUF(o, HH_MAXX + 16); BUF(c, HH_MAXX + 16); float e[HH_MAXX], eb = 0, el = 0;
    model_fwd(r, x, a, z1, z2, h2, o); memcpy(c, r->bf, 4 * pad(NP(r->nx))); affine(r->Df, h2, r->f.h, NP(r->nx), c);
    for (int i = 0; i < NP(r->nx); i++) {
        float t = (y[i] - x[i]) / r->sdx[i], b = t - o[i], l = b - c[i];
        eb += fminf(b * b, 100); el += fminf(l * l, 100); e[i] = fminf(2, fmaxf(-2, l));
    }
    r->ebase += fade * (eb / NP(r->nx) - r->ebase); r->elive += fade * (el / NP(r->nx) - r->elive);
    if (r->elive > 1.2f * r->ebase + 1e-4f) { r->relapses++; memset(r->Df, 0, 4ul * r->f.h * pad(NP(r->nx))); memset(r->bf, 0, 4ul * pad(NP(r->nx))); r->elive = r->ebase; return; }
    nlms(r->Df, r->bf, h2, r->f.h, e, NP(r->nx), rate);
}
static inline float dhs(float z) { return z <= -3 ? 0 : z >= 3 ? 1 : z / 3 + 0.5f; }
static void back(const float *W, const float *g, int in, int out, float *gi) {
    int s = pad(out);
    for (int j = 0; j < in; j++) { float t = 0; const float *w = W + (size_t)j * s; for (int i = 0; i < out; i++) t += w[i] * g[i]; gi[j] += t; }
}
void reflex_learn_policy(Reflex *r, const float *x, const float *Vin, const float *base, float rate) {
    if (!r->has_model) return;
    grow(r);
    int nv = r->nv, na = r->na, H = r->pi.h; const float *V = Vin;
    BUF(in, 2 * HH_MAXX + HH_MAXA); BUF(h1, 512); BUF(ph2, 512); BUF(u, HH_MAXA + 16); float a[HH_MAXA], n2 = 1e-12f;
    memcpy(in, x, 4 * r->nx); enc_v(Vin, x, nv, in + r->nx);
    memcpy(h1, r->pi.b1, 4 * pad(H)); memcpy(u, r->pi.b3, 4 * pad(na));
    affine(r->pi.W1, in, r->pi.in, H, h1); affine(r->pi.S, in, r->pi.in, na, u); net_tail(&r->pi, r->Dp, h1, ph2, u);
    rest(r, Vin, base, a); for (int i = 0; i < na; i++) { u[i] += r->bp[i]; a[i] += r->ascale[i] * tanhf(u[i]); }
    if (r->is_v) for (int i = 0; i < nv; i++) { a[i] = fminf(8, fmaxf(-8, a[i])); a[nv + i] = fminf(1, fmaxf(0, a[nv + i])); }
    /* forward, then dV/da back through the model */
    BUF(z1, 512); BUF(z2, 512); BUF(h2, 512); BUF(o, HH_MAXX + 16); float gy[HH_MAXX] = {0}, g2[512] = {0}, g1[512] = {0}, ge[HH_MAXA] = {0}, ga[HH_MAXA];
    model_fwd(r, x, a, z1, z2, h2, o); affine(r->Df, h2, r->f.h, NP(r->nx), o);
    for (int i = 0; i < nv; i++) { float y = x[i] + r->sdx[i] * (o[i] + r->bf[i]); gy[i] = -2 * V[nv + i] * (y - V[i]) / sqrtf(1 + (y - V[i]) * (y - V[i])) * r->sdx[i]; }
    int M = r->f.h; back(r->f.W3, gy, M, NP(r->nx), g2); back(r->Df, gy, M, NP(r->nx), g2); for (int i = 0; i < M; i++) g2[i] *= dhs(z2[i]);
    back(r->f.W2, g2, M, M, g1); for (int i = 0; i < M; i++) g1[i] *= dhs(z1[i]);
    back(r->f.W1 + (size_t)r->nx * pad(M), g1, r->nea, M, ge); back(r->f.S + (size_t)r->nx * pad(NP(r->nx)), gy, r->nea, NP(r->nx), ge);
    if (r->is_v) for (int i = 0; i < nv; i++) { float gw = ge[2 * nv + HH_SLOT + i]; ga[i] = (ge[i] + gw) * a[nv + i]; ga[nv + i] = ge[i] * (a[i] - x[i]) + ge[nv + i] + gw * a[i]; }
    else memcpy(ga, ge, 4 * na);
    for (int i = 0; i < na; i++) { float t = tanhf(u[i]); ga[i] *= r->ascale[i] * (1 - t * t); n2 += ga[i] * ga[i]; }
    float k = 1 / sqrtf(n2 / na); for (int i = 0; i < na; i++) ga[i] = fminf(3, fmaxf(-3, ga[i] * k)) * 0.1f;   /* direction only: V has no fixed unit */
    nlms(r->Dp, r->bp, ph2, H, ga, na, rate);
}
