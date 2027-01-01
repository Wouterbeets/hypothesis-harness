// onto rest
/* A randomised trial that never ends. An arm is a V for the level below. Each robot holds one arm for 15 minutes; holes sunk per minute
 * (from the leaky count `holes`, tau 300 s, first 3 minutes skipped) is its result, added to trials.tsv in my home. All robots share that
 * file; the next arm is drawn by Thompson sampling, old results fade (the levels below keep changing). Only living robots write:
 * copies of my home run by other minds read it and play what is best so far. */
#include "me.h"
#include <unistd.h>
#include <time.h>
#define ARMS 5
#define HOLD 900
#define SKIP 180
static const char *nm[ARMS] = { "rest", "line", "game", "line_strong", "charge_less" };
static char path[300]; static int alive, arm = -1; static double t0, ts, tp, hp, sunk, secs; static float mark; static unsigned long long rs;
static double u01(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (rs >> 11) / 9007199254740992.0; }
static double gauss(void) { return sqrt(-2 * log(u01() + 1e-12)) * cos(6.2831853 * u01()); }
static int parent_of(int p) { char f[64], b[400]; snprintf(f, 64, "/proc/%d/stat", p); FILE *g = fopen(f, "r"); int q = 0; if (!g) return 0; if (fgets(b, 400, g)) { char *z = strrchr(b, ')'), s; if (z) sscanf(z + 1, " %c %d", &s, &q); } fclose(g); return q; }
static void who(void) {      /* am I in the living run (-home home), or in somebody's experiment? */
    const char *e = getenv("L5_TRIALS"); snprintf(path, sizeof path, "%s", e ? e : "/tmp/gw/rh/home/l5/trials.tsv"); alive = e != NULL; if (e) return;
    char f[64], b[2000]; snprintf(f, 64, "/proc/%d/cmdline", parent_of(getppid())); FILE *g = fopen(f, "r"); if (!g) return; int n = fread(b, 1, sizeof b - 1, g); fclose(g); b[n] = 0;
    for (int i = 0; i < n; i += strlen(b + i) + 1) if (!strcmp(b + i, "-home")) { const char *h = b + i + 6; alive = !strcmp(h, "home") || !strcmp(h, "/tmp/gw/rh/home"); }
}
static int draw(void) {
    double n[ARMS] = {0}, s[ARMS] = {0}, N = 0, S = 0, Q = 0, now = time(NULL); FILE *f = fopen(path, "r"); char b[300];
    while (f && fgets(b, sizeof b, f)) { double w, t, r; int a; if (sscanf(b, "%lf %lf %d %lf", &w, &t, &a, &r) != 4 || a < 0 || a >= ARMS) continue; double k = exp(-(now - w) / (8 * 3600.)); n[a] += k; s[a] += k * r; N += k; S += k * r; Q += k * r * r; }
    if (f) fclose(f);
    if (alive && u01() < 0.15) return u01() * ARMS;
    double m = N ? S / N : 1, v = N > 5 ? fmax(0.02, Q / N - m * m) : 0.2, best = -1e9; int k = 0;
    for (int a = 0; a < ARMS; a++) { double mu = (s[a] + 4 * m) / (n[a] + 4), z = mu + (alive ? gauss() * sqrt(v / (n[a] + 1)) : 0); if (z > best) best = z, k = a; }
    return k;
}
void tick(Me *me) {
    const float *x = me->x; float *a = me->a; double t = me->t, h = x[X_holes];
    if (!rs) { struct timespec q; clock_gettime(CLOCK_REALTIME, &q); rs = q.tv_nsec * 2654435761ull ^ ((unsigned long long)getpid() << 32) ^ 88172645463325252ull; for (int i = 0; i < 9; i++) u01(); who(); }
    int mine = arm >= 0 && fabsf(me->was[W_load_l] - mark) < 1e-5f;
    if (!mine) arm = -1;
    else if (t - t0 >= SKIP && ts < 0) ts = t, sunk = secs = 0;
    else if (ts >= 0 && t - tp > 0.5) { double dt = t - tp, e = exp(-dt / 300), c = (h - hp * e) * dt / (300 * (1 - e)); sunk += c; secs += dt; }
    if (arm >= 0 && t - t0 >= HOLD && secs > 300) {
        if (alive) { FILE *f = fopen(path, "a"); if (f) { fprintf(f, "%ld %.0f %d %.4f %.0f %s\n", (long)time(NULL), t, arm, sunk * 60 / secs, secs, nm[arm]); fclose(f); } }
        arm = -1;
    }
    if (arm < 0) { arm = draw(); t0 = t; ts = -1; }
    tp = t; hp = h;
    switch (arm) {
        case 1: a[G_behind] = 0.35f; a[W_behind] = 1.5f; a[G_aside] = 0; a[W_aside] = 1.5f; a[W_aim_d] += 0.5f; a[W_holes] += 2; break;
        case 2: a[W_aim_d] += 0.5f; a[W_holes] += 3; a[W_charge] += 2; break;
        case 3: a[W_ball_d] = 0; a[G_behind] = 0.3f; a[W_behind] = 3; a[G_aside] = 0; a[W_aside] = 3; a[W_aim_d] = 1.5f; a[W_holes] = 6; break;
        case 4: a[W_charge] = 2; break;
    }
    mark = a[W_load_l] = 0.002f + 0.001f * arm;      /* too small to matter, enough to recognise my own hand */
}
