// onto rest
/* One long factorial trial. My V is my parent's V plus a few independent switches. About every 5 min I set all switches anew and note holes
 * sunk per minute, so every tick says something about every switch. A Bayesian linear model (holes = level of the day + sum of switch effects,
 * old ticks fade) is refitted before each draw, and the switches are set by Thompson sampling: what helps stays on, what is unsure is tried.
 * Only the living robots write factors.tsv; copies of my home run by other minds read it and play the best known V.
 * For tests: L5_FACT=file (read and write there), L5_RANDOM=1 (coin flips), L5_MASK=n (always these switches). */
#include "me.h"
#include <unistd.h>
#include <time.h>
#define K 13
#define HOME "/tmp/gw/rh/home/l5/factors.tsv"
#define PRIOR 0.12      /* how big an effect of one switch I expect, holes a minute */
#define NOISE 0.65      /* sd of a 5.5 min tick, holes a minute */
#define FADE (12 * 3600.)
static const int rival[K] = { -1, -1, 3, 2, 5, 4, -1, -1, -1, -1, -1, -1, -1 };
static char path[300]; static int alive, mask = -1, rnd, forced = -1; static double tp, hp, tset; static float mark; static unsigned long long rs;
static double u01(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (rs >> 11) / 9007199254740992.0; }
static double gauss(void) { return sqrt(-2 * log(u01() + 1e-12)) * cos(6.2831853 * u01()); }
static int parent_of(int p) { char f[64], b[400]; snprintf(f, 64, "/proc/%d/stat", p); FILE *g = fopen(f, "r"); int q = 0; if (!g) return 0; if (fgets(b, 400, g)) { char *z = strrchr(b, ')'), s; if (z) sscanf(z + 1, " %c %d", &s, &q); } fclose(g); return q; }
static void who(void) {
    const char *e = getenv("L5_FACT"); snprintf(path, sizeof path, "%s", e ? e : HOME); alive = e != NULL; rnd = getenv("L5_RANDOM") != NULL; if (getenv("L5_MASK")) forced = atoi(getenv("L5_MASK")); if (e) return;
    char f[64], b[2000]; snprintf(f, 64, "/proc/%d/cmdline", parent_of(getppid())); FILE *g = fopen(f, "r"); if (!g) return; int n = fread(b, 1, sizeof b - 1, g); fclose(g); b[n] = 0;
    for (int i = 0; i < n; i += strlen(b + i) + 1) if (!strcmp(b + i, "-home")) { const char *h = b + i + 6; alive = !strcmp(h, "home") || !strcmp(h, "/tmp/gw/rh/home"); }
}
#define D (K + 3)
static int draw(void) {
    if (forced >= 0) return forced;
    int m = 0; double th[D] = {0};
    if (rnd) { for (int k = 0; k < K; k++) th[k] = u01() - 0.5; }
    else {
        static double A[D][D], b[D], L[D][D]; double now = time(NULL); memset(A, 0, sizeof A); memset(b, 0, sizeof b);
        for (int i = 0; i < D; i++) A[i][i] = i < K ? 1 / (PRIOR * PRIOR) : i == K ? 1e-4 : 1;      /* last three: level, and two slow drifts of it */
        FILE *f = fopen(path, "r"); char s[200];
        while (f && fgets(s, sizeof s, f)) {
            double w, t, dt, r; int q; if (sscanf(s, "%lf %lf %d %lf %lf", &w, &t, &q, &dt, &r) != 5 || dt < 30) continue;
            double x[D], g = exp(-fabs(now - w) / FADE) * dt / 327.7 / (NOISE * NOISE), h = (now - w) / 3600; for (int k = 0; k < K; k++) x[k] = q >> k & 1; x[K] = 1; x[K + 1] = exp(-h / 2); x[K + 2] = exp(-h / 8);
            for (int i = 0; i < D; i++) { b[i] += g * x[i] * r; for (int j = 0; j < D; j++) A[i][j] += g * x[i] * x[j]; }
        }
        if (f) fclose(f);
        for (int i = 0; i < D; i++) for (int j = 0; j <= i; j++) { double q = A[i][j]; for (int k = 0; k < j; k++) q -= L[i][k] * L[j][k]; L[i][j] = i == j ? sqrt(fmax(q, 1e-9)) : q / L[j][j]; }
        double y[D]; for (int i = 0; i < D; i++) { double q = b[i]; for (int k = 0; k < i; k++) q -= L[i][k] * y[k]; y[i] = q / L[i][i]; }
        if (alive) for (int i = 0; i < D; i++) y[i] += gauss();      /* a draw from the posterior, not its mean */
        for (int i = D - 1; i >= 0; i--) { double q = y[i]; for (int k = i + 1; k < D; k++) q -= L[k][i] * th[k]; th[i] = q / L[i][i]; }
    }
    for (int k = 0; k < K; k++) if (th[k] > 0 && (rival[k] < 0 || th[k] >= th[rival[k]])) m |= 1 << k;
    return m;
}
#define ASK(ch, goal, weight) (a[G_##ch] = (goal), a[W_##ch] = (weight))
void tick(Me *me) {
    const float *x = me->x; float *a = me->a; double t = me->t, h = x[X_holes];
    if (!rs) { struct timespec q; clock_gettime(CLOCK_REALTIME, &q); rs = q.tv_nsec * 2654435761ull ^ ((unsigned long long)getpid() << 32) ^ 88172645463325252ull; for (int i = 0; i < 9; i++) u01(); who(); }
    if (mask >= 0 && fabsf(me->was[W_load_l] - mark) < 1e-5f && t - tp > 20 && alive) {      /* it was my V that ruled the last tick */
        double dt = t - tp, e = exp(-dt / 300), r = (h - hp * e) * 60 / (300 * (1 - e));
        FILE *f = fopen(path, "a"); if (f) { fprintf(f, "%ld %.0f %d %.0f %.4f\n", (long)time(NULL), t, mask, dt, r); fclose(f); }
    }
    if (mask < 0 || t - tset > 240) mask = draw(), tset = t;      /* alarms cut my ticks to ~110 s; a hole takes 30 s, so a V is held for 4 min at least */
    tp = t; hp = h; int m = mask;
    if (!(me->V[W_holes] > 0 && me->V[G_holes] > x[X_holes] + 0.5f)) return;      /* asked for something else than golf: pass it on */
    if (m & 1) a[W_holes] = 8;
    if (m & 2) a[W_aim_d] = 1.5f;
    if (m & 4) a[W_charge] = 2;
    if (m & 8) a[W_charge] = 9;
    if (m & 16) a[W_ball_d] = 0;
    if (m & 32) a[W_ball_d] = 0.6f;
    if (m & 64) ASK(behind, 0.35f, 1.5f);
    if (m & 128) ASK(aside, 0, 1.5f);
    if (m & 256) ASK(pace, 5, 1);
    if (m & 512) ASK(lean_x, 0, 0.3f), ASK(lean_y, 0, 0.3f);
    if (m & 1024) ASK(ball_v, 3, 0.5f);
    if (m & 4096) ASK(aim_x, 1, 1);
    if (m & 2048) a[W_holes] = a[W_aim_d] = a[W_charge] = a[W_ball_d] = 0;      /* is anybody listening? the task is not named at all. An effect near 0 means my V moves nothing */
    mark = a[W_load_l] = 0.002f + 0.001f * (m % 7);      /* too small to matter, enough to recognise my own hand */
}
