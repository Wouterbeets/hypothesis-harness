/* The same arithmetic as race.blood, for an honest speed race. gcc -O3 -march=x86-64-v3 race.c -lm */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
enum { N = 6, IN = 13, R = 5, FORESIGHT = 8 };
typedef struct { double heed[36], feel[36], tone[6], crave[6], keep; } Gene;
typedef struct { double goal[6], want[6]; } Hormone;
typedef struct { Gene g; double *model, *cov; double trust; } Reflex;
static uint64_t st; static uint64_t nxt(void) { uint64_t z = (st += 0x9E3779B97F4A7C15ull); z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull; z = (z ^ (z >> 27)) * 0x94D049BB133111EBull; return z ^ (z >> 31); }
static double spread(double r) { double u = (double)(nxt() >> 11) / 9007199254740992.0; return (u * 2.0 - 1.0) * r; }
static double value(const Hormone *v, const double *s) { double q = 0; for (int i = 0; i < N; i++) { double d = s[i] - v->goal[i]; q -= v->want[i] * d * d; } return q; }
static Hormone release(const Gene *g, const double *s, const Hormone *v, const double *reach) {
    Hormone o = *v;
    for (int j = 0; j < N; j++) {
        double y = g->tone[j]; for (int m = 0; m < N; m++) y += g->feel[j * N + m] * s[m] + g->heed[j * N + m] * v->goal[m];
        o.goal[j] = fmin(fmax(y, -reach[j]), reach[j]); o.want[j] = g->keep * v->want[j] + g->crave[j];
    }
    return o;
}
static inline void foretell(const double *M, const double *s, const double *g, double *out) {
    double t[6];
    for (int j = 0; j < N; j++) { const double *w = M + j * IN; double d = w[12]; for (int m = 0; m < N; m++) d += w[m] * s[m] + w[N + m] * g[m]; t[j] = fmin(fmax(s[j] + d, -5.0), 5.0); }
    memcpy(out, t, sizeof t);
}
int main(void) {
    static Reflex r[R]; double reach[6] = { 0.085, 1.0, 0.45, 0, 0, 0 }, scale[6]; Hormone V = { { 0 }, { 1.0, 0.02, 0.01, 0.01, 0.03, 0.0 } };
    for (int j = 0; j < 6; j++) scale[j] = 0.001;
    for (int i = 0; i < R; i++) { r[i].g.keep = 1; r[i].model = calloc(N * IN, 8); r[i].cov = calloc(IN * IN, 8); for (int k = 0; k < IN; k++) r[i].cov[k * IN + k] = 100; r[i].trust = 0.5; }
    for (int i = 1; i < R; i++) { r[i].g.feel[0] = 3.0; r[i].g.heed[0] = -2.0; }
    r[2].g.feel[6] = -12.0; r[3].g.feel[8] = -2.0; r[3].g.feel[9] = -5.0; r[4].g.heed[2 * N + 5] = 1.0;
    st = 5ull * 0x9E3779B97F4A7C15ull + 0x1234567; for (int i = 0; i < R; i++) for (int w = 0; w < N * IN; w++) r[i].model[w] = spread(0.02);
    int chosen = 0; double sum = 0; const int rounds = 300000; struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
    for (int t = 0; t < rounds; t++) {
        double s[6], after[6]; for (int j = 0; j < N; j++) s[j] = spread(0.1);
        double now = value(&V, s), bs = -INFINITY, bg = 0; int best = 0;
        for (int i = 0; i < R; i++) {
            double d[6]; memcpy(d, s, sizeof d);
            for (int k = 0; k < FORESIGHT; k++) { Hormone h = release(&r[i].g, d, &V, reach); foretell(r[i].model, d, h.goal, d); }
            double gain = value(&V, d) - now, sc = gain > 0 ? gain * r[i].trust : gain * (2.0 - r[i].trust);
            if (i == chosen) sc += 0.0 * fabs(now);
            if (sc > bs) { best = i; bs = sc; bg = gain; }
        }
        chosen = best; Hormone h = release(&r[best].g, s, &V, reach); for (int j = 0; j < N; j++) after[j] = s[j] + spread(0.001);
        double least = INFINITY, closest[6]; memcpy(closest, s, sizeof s);
        for (int i = 0; i < R; i++) {
            double g[6], miss = 0; foretell(r[i].model, s, h.goal, g); for (int j = 0; j < N; j++) { double e = (g[j] - after[j]) / scale[j]; miss += e * e; } miss /= 6.0;
            if (miss < least) { least = miss; memcpy(closest, g, sizeof g); }
            r[i].trust = fmin(fmax(0.98 * r[i].trust + (1.0 - 0.98) / (1.0 + miss), 0.0), 1.0);
        }
        for (int j = 0; j < N; j++) scale[j] = fmax(0.999 * scale[j] + 0.001 * fabs(closest[j] - after[j]) * 2.0, 1e-6);
        double f[13], pf[13], den = 1; memcpy(f, s, 48); memcpy(f + 6, h.goal, 48); f[12] = 1; double *P = r[best].cov, *M = r[best].model;
        for (int x = 0; x < IN; x++) { double y = 0; for (int z = 0; z < IN; z++) y += P[x * IN + z] * f[z]; pf[x] = y; den += y * f[x]; }
        for (int j = 0; j < N; j++) { double e = after[j] - s[j]; for (int x = 0; x < IN; x++) e -= M[j * IN + x] * f[x]; for (int x = 0; x < IN; x++) M[j * IN + x] += pf[x] / den * e; }
        for (int x = 0; x < IN; x++) { for (int z = 0; z < IN; z++) P[x * IN + z] -= pf[x] * pf[z] / den; if (P[x * IN + x] < 100.0) P[x * IN + x] += 0.0001; }
        sum += bg;
    }
    clock_gettime(CLOCK_MONOTONIC, &b); printf("c     %d ns per choose+grade, checksum %.17g\n", (int)(((b.tv_sec - a.tv_sec) * 1e9 + b.tv_nsec - a.tv_nsec) / rounds), sum);
}
