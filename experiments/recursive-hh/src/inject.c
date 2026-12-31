/* Reflexes injected as C code. They read the same channels as everyone else and propose like everyone else. */
#include "hh.h"
#include "../inject/walker/walker.h"
#include <stdlib.h>

/* Unitree's pretrained leg walker. It decides every 20 ms, steps in place by default, and takes a walking speed.
 * The speed comes from V: a wish for vel_x, vel_y or spin_z, scaled by how much V cares. */
static WalkerW *W; static int cv[3], cw[3], cg[3], cq[12], cd[12], nvq;
typedef struct { Walker w; float t, target[12]; int k; } Mem;
float walker_every = 2, walker_tick = 0.01f;              /* set by the ladder: ticks per decision, seconds per tick */
extern const double *g1_pose(void);
static void walker_fn(void *mem, const float *x, const float *Vin, float *a) {
    Mem *m = mem; const double *q0 = g1_pose();
    if (m->k <= 0) {
        m->k = (int)walker_every; float o[47], y[12]; double ph = fmod(m->t, 0.8) / 0.8 * 2 * M_PI;
        static const float lim[3] = { 0.8f, 0.5f, 1.0f }, unit[3] = { 0.3f, 0.3f, 1.0f }, sc[3] = { 2, 2, 0.25f };
        for (int i = 0; i < 3; i++) {
            float c = Vin[cv[i]] * Vin[nvq + cv[i]] * unit[i]; c = c > lim[i] ? lim[i] : c < -lim[i] ? -lim[i] : c;
            o[i] = 0.25f * x[cw[i]]; o[3 + i] = x[cg[i]]; o[6 + i] = sc[i] * c;
        }
        for (int i = 0; i < 12; i++) { o[9 + i] = 0.3f * x[cq[i]] + (float)q0[7 + i] - WALKER_Q0[i]; o[21 + i] = 0.05f * 3 * x[cd[i]]; o[33 + i] = m->w.last[i]; }
        o[45] = sin(ph); o[46] = cos(ph);
        walker_net(W, &m->w, o, y);
        for (int i = 0; i < 12; i++) m->target[i] = (WALKER_Q0[i] + 0.25f * y[i] - (float)q0[7 + i]) / 0.5f;
    }
    m->k--; m->t += walker_tick;
    for (int i = 0; i < 12; i++) a[i] = m->target[i];
    a[12] = a[13] = a[14] = 0;
}
static int at(const World *w, const char *n) { for (int i = 0; i < w->nx; i++) if (!strcmp(w->xname[i], n)) return i; fprintf(stderr, "walker: no channel %s\n", n); exit(1); }
Reflex *reflex_native(const char *path, const World *w) {
    const char *e = strrchr(path, '.'), *b = strrchr(path, '/'); if (!e || strcmp(e, ".walker") || w->is_v) return NULL;
#pragma omp critical
    if (!W) {
        W = malloc(sizeof *W); if (!walker_load(W, path)) { perror(path); exit(1); }
        static const char *v[3] = { "vel_x", "vel_y", "spin_z" }, *p[3] = { "pspin_x", "pspin_y", "pspin_z" }, *g[3] = { "pgrav_x", "pgrav_y", "pgrav_z" };
        for (int i = 0; i < 3; i++) { cv[i] = at(w, v[i]); cw[i] = at(w, p[i]); cg[i] = at(w, g[i]); }
        for (int i = 0; i < 12; i++) { char n[HH_NAME]; snprintf(n, sizeof n, "q.%s", w->aname[i]); cq[i] = at(w, n); snprintf(n, sizeof n, "dq.%s", w->aname[i]); cd[i] = at(w, n); }
        nvq = w->nv;
    }
    Reflex *r = calloc(1, sizeof *r); snprintf(r->name, sizeof r->name, "%.*s", (int)(e - (b ? b + 1 : path)), b ? b + 1 : path);
    r->nx = w->nx; r->nv = w->nv; r->na = w->na; r->fn = walker_fn; r->memsize = sizeof(Mem); r->mem = calloc(1, sizeof(Mem)); return r;
}
