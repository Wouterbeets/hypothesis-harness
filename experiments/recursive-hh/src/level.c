#define _GNU_SOURCE
#include "hh.h"
#include <dirent.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static double now_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e9 + t.tv_nsec; }
float rng_n(Rng *r) { float u = rng_f(r) + 1e-7f, v = rng_f(r); return sqrtf(-2 * logf(u)) * cosf(6.2831853f * v); }

/* ---- me, as a world for the level above ---- */
static const float *up_obs(World *w) { return ((Level *)w->self)->x; }
static int up_dead(World *w) { Level *l = w->self; return l->below->dead(l->below); }
static void see(Level *l) {            /* what I pass up: my world's state, and how my own loop is doing */
    const float *o = l->below->obs(l->below);
    int nb = l->below->nx - HH_META;
    memcpy(l->x, o, sizeof(float) * nb);
    float best = 0; l->oracle = 0; for (int i = 1; i < l->nr; i++) if (l->trust[i] > best) { best = l->trust[i]; l->oracle = i; }
    float v = V_of(l->Vin, l->x, l->up.nv), sw = 1e-3f;
    for (int i = 0; i < l->up.nv; i++) sw += l->Vin[l->up.nv + i];
    l->x[nb] = tanhf(l->gain); l->x[nb + 1] = best; l->x[nb + 2] = l->missrate; l->x[nb + 3] = -sqrtf(-v / sw) / (1 + sqrtf(-v / sw));
}
static void up_step(World *w, const float *V) {
    Level *l = w->self; int nv = l->up.nv;
    memcpy(l->Vin, V, sizeof(float) * l->up.na);
    float v0 = V_of(V, l->x, nv);
    for (int k = 0; k < l->c.ratio && !up_dead(w); k++) level_tick(l);
    float v1 = V_of(V, l->x, nv);
    l->gain = (v1 - v0) / (fabsf(v0) + 1e-3f);
    see(l);
}

int level_row(const Level *l) { const World *b = l->below; return b->nx + 2 * b->nv + b->na + NP(b->nx) + 2; }
static void ring_put(Ring *g, const float *x, int nx, const float *V, const float *a, int na, const float *y, int nv) {
    if (!g->cap) return;
    memcpy(g->x + (size_t)g->at * nx, x, 4 * nx); memcpy(g->V + (size_t)g->at * 2 * nv, V, 8 * nv);
    memcpy(g->a + (size_t)g->at * na, a, 4 * na); memcpy(g->y + (size_t)g->at * nv, y, 4 * nv);
    g->at = (g->at + 1) % g->cap; if (g->n < g->cap) g->n++;
}

void level_init(Level *l, World *below, Level *child, const char *name, Cfg c) {
    memset(l, 0, sizeof *l);
    l->below = below; l->child = child; if (child) child->parent = l; l->c = c; l->depth = child ? child->depth + 1 : 0;
    snprintf(l->name, sizeof l->name, "%s", name);
    int nv = below->nv;
    static __thread char (*vn)[HH_NAME];
    vn = calloc(2 * nv, HH_NAME);
    for (int i = 0; i < nv; i++) { snprintf(vn[i], HH_NAME, "g.%.20s", below->xname[i]); snprintf(vn[nv + i], HH_NAME, "w.%.20s", below->xname[i]); }
    l->up = (World){ below->nx, nv, 2 * nv, 1, below->xname, (const char (*)[HH_NAME])vn, l, up_obs, up_step, up_dead };
    Reflex *r = calloc(1, sizeof *r);
    strcpy(r->name, "rest"); r->nx = below->nx; r->nv = nv; r->na = below->na; r->is_v = below->is_v;
    l->r[0] = r; l->nr = 1;
    for (int i = 0; i < HH_MAXX; i++) l->sdx[i] = 1;
    l->ring.cap = 1024;
    l->ring.x = malloc(4ul * l->ring.cap * below->nx); l->ring.V = malloc(8ul * l->ring.cap * nv);
    l->ring.a = malloc(4ul * l->ring.cap * below->na); l->ring.y = malloc(4ul * l->ring.cap * nv);
}
static int byname(const struct dirent **a, const struct dirent **b) { return strcmp((*a)->d_name, (*b)->d_name); }
int level_load(Level *l, const char *dir) {
    snprintf(l->dir, sizeof l->dir, "%s", dir);
    struct dirent **e; int n = scandir(dir, &e, NULL, byname); if (n < 0) return 0;
    for (int i = 0; i < n; i++) {
        char *ext = strrchr(e[i]->d_name, '.');
        if (ext && !strcmp(ext, ".rfx") && l->nr < HH_MAXR) {
            char p[600]; snprintf(p, sizeof p, "%s/%s", dir, e[i]->d_name);
            Reflex *r = reflex_load(p, l->below);
            if (r) { snprintf(p, sizeof p, "%s/%s.rule", dir, r->name); if (reflex_rules(r, p, l->below) >= 0) l->r[l->nr++] = r; }
        }
        else if (ext && !strcmp(ext, ".rule") && l->nr < HH_MAXR) {      /* a rule file on its own is a reflex too: it proposes, but cannot judge */
            char p[600]; snprintf(p, sizeof p, "%s/%.*s.rfx", dir, (int)(ext - e[i]->d_name), e[i]->d_name);
            if (access(p, R_OK)) {
                Reflex *r = calloc(1, sizeof *r); *r = *l->r[0]; r->nrule = 0; snprintf(r->name, sizeof r->name, "%.*s", (int)(ext - e[i]->d_name), e[i]->d_name);
                snprintf(p, sizeof p, "%s/%s", dir, e[i]->d_name); if (reflex_rules(r, p, l->below) > 0) l->r[l->nr++] = r;
            }
        }
        free(e[i]);
    }
    free(e);
    for (int i = 1; i < l->nr; i++) if (l->r[i]->has_model) { memcpy(l->sdx, l->r[i]->sdx, 4 * NP(l->up.nx)); break; }
    return l->nr - 1;
}
void level_reset(Level *l) {
    if (l->child) level_reset(l->child);
    l->e0 = 1; l->driver = 0; l->held = 1 << 20; l->missrate = 0; l->gain = 0; l->xleft = 0; l->sincewake = 1 << 20; l->ring.n = l->ring.at = 0;
    for (int i = 0; i < l->nr; i++) { l->ein[i] = 0.5f; l->ealt[i] = 1; l->trust[i] = l->r[i]->has_model ? 0.5f : 0; if (!l->c.remember) reflex_forget(l->r[i]); }
    see(l);
}

/* ---- exploration: the level takes its own pick plus a held random offset ---- */
static void wander(Level *l, float *a) {
    World *b = l->below; int na = b->na;
    if (l->xleft-- <= 0) {
        l->xleft = (int)(-logf(rng_f(&l->rng) + 1e-6f) * l->xhold);
        for (int i = 0; i < na; i++) l->xoff[i] = rng_f(&l->rng) < l->xmask ? l->xsig * rng_n(&l->rng) : 0;
    }
    for (int i = 0; i < na; i++) a[i] += l->xoff[i];
    if (b->is_v) for (int i = 0; i < b->nv; i++) { a[i] = fminf(8, fmaxf(-8, a[i])); a[b->nv + i] = fminf(1, fmaxf(0, a[b->nv + i])); }
    else for (int i = 0; i < na; i++) a[i] = fminf(1, fmaxf(-1, a[i]));
}

static void wake(Level *l, const char *why) {
    if (l->sincewake < l->c.cooldown) return;
    l->sincewake = 0; l->wakes++; l->wake_flag = 1; snprintf(l->wake_why, sizeof l->wake_why, "%s", why);
}

/* What is a state worth? What V says about where it leads by the time my parent looks again.
 * My parent already bets on exactly that, so I borrow its world model. The top level has only V. */
static float worth(Level *l, const float *y) {
    Level *p = l->parent; int nv = l->up.nv, np = NP(l->up.nx);
    if (!l->c.far || !p || !p->oracle || p->trust[p->oracle] < 0.05f) return V_of(l->Vin, y, nv);
    float x[HH_MAXX] = {0}, z[HH_MAXX]; memcpy(x, y, 4 * np); const float *a = l->Vin;
    reflex_predict(p->r[p->oracle], x, 1, &a, z); return V_of(l->Vin, z, nv);
}

/* ---- the loop ---- */
void level_tick(Level *l) {
    double t0 = now_ns();
    World *b = l->below; int nv = b->nv, np = NP(b->nx), na = b->na, R = l->nr;
    float x0[HH_MAXX]; memcpy(x0, l->x, 4 * b->nx);

    /* everyone proposes */
    static __thread float A[HH_MAXR][HH_MAXA] __attribute__((aligned(64)));
    static __thread float P[HH_MAXR * HH_MAXX], B[HH_MAXR][3][HH_MAXX];
    const float *ap[HH_MAXR];
    for (int i = 0; i < R; i++) { ap[i] = A[i]; if (l->c.solo < 0 || i == l->c.solo) reflex_act(l->r[i], x0, l->Vin, A[i]); }

    int win = 0, second = 0;
    int J = 0, jud[16]; float jt[16];
    /* the most trusted judge */
    for (int k = 0; k < l->c.judges && k < 16; k++) {
        int bi = -1;
        for (int i = 1; i < R; i++) {
            int used = 0; for (int q = 0; q < J; q++) used |= jud[q] == i;
            if (!used && l->r[i]->has_model && l->trust[i] > 0.02f && (bi < 0 || l->trust[i] > l->trust[bi])) bi = i;
        }
        if (bi < 0) break;
        jud[J] = bi; jt[J++] = l->trust[bi];
    }
    float S[HH_MAXR]; float ens[HH_MAXX]; 
    if (l->c.solo >= 0) win = second = l->c.solo < R ? l->c.solo : 0;
    else if (J) {
        float m1[HH_MAXR] = {0}, m2[HH_MAXR] = {0}, odd[HH_MAXR] = {0}, st = 0;
        for (int j = 0; j < J; j++) {
            reflex_predict(l->r[jud[j]], x0, R, ap, P); st += jt[j];
            for (int p = 0; p < R; p++) { float v = worth(l, P + p * np); m1[p] += jt[j] * v; m2[p] += jt[j] * v * v; odd[p] += jt[j] * reflex_odd(l->r[jud[j]], x0, A[p]); }
        }
        if (l->c.nojudge) for (int p = 1; p < R; p++) { const float *o = A[p]; reflex_predict(l->r[p], x0, 1, &o, P); m1[p] = st * worth(l, P); m2[p] = m1[p] * m1[p] / st; }
        float lo = 1e30f, hi = -1e30f;
        for (int p = 0; p < R; p++) { m1[p] /= st; m2[p] = sqrtf(fmaxf(0, m2[p] / st - m1[p] * m1[p])); if (m1[p] < lo) lo = m1[p]; if (m1[p] > hi) hi = m1[p]; }
        float span = hi - lo + 1e-12f;
        for (int p = 0; p < R; p++) S[p] = (m1[p] - lo) / span - l->c.doubt * fminf(1, m2[p] / span) - l->c.local * odd[p] / st;
        for (int p = 1; p < R; p++) if (S[p] > S[win]) win = p;
        if (l->driver < R && win != l->driver && (l->held < l->c.hold || S[win] < S[l->driver] + l->c.margin)) win = l->driver;
        second = -1; for (int p = 0; p < R; p++) if (p != win && (second < 0 || S[p] > S[second])) second = p;
        if (second < 0) second = win;
    }
    if (win != l->driver) { l->switches++; l->held = 0; l->driver = win; }
    l->held++; l->drove[win]++;
    float a[HH_MAXA]; memcpy(a, A[win], 4 * na);
    if (l->explore) wander(l, a);
    memcpy(l->act, a, 4 * na);

    /* everyone bets, on the action that runs and on one that does not */
    const float *two[2] = { a, A[second] };
    for (int i = 1; i < R; i++) reflex_predict(l->r[i], x0, 2, two, B[i][0]), memmove(B[i][1], B[i][0] + np, 4 * np);
    float st = 0; memset(ens, 0, sizeof ens);
    for (int j = 0; j < J; j++) { st += jt[j]; for (int i = 0; i < np; i++) ens[i] += jt[j] * B[jud[j]][0][i]; }
    if (J) for (int i = 0; i < np; i++) ens[i] /= st; else memcpy(ens, x0, 4 * np);
    double t1 = now_ns(); double el = t1 - t0;

    b->step(b, a);

    t0 = now_ns();
    see(l);
    const float *y = l->x;
    if (l->tap.buf) {
        if (l->tap.left == 0 && rng_f(&l->rng) < l->tap.keep / 8 / (1 - l->tap.keep * 0.875f) && l->tap.n + 8 <= l->tap.cap) l->tap.left = 8;
        if (l->tap.left > 0) {
            float *q = l->tap.buf + (size_t)l->tap.n * level_row(l); l->tap.left--; l->tap.n++;
            memcpy(q, x0, 4 * b->nx); q += b->nx; memcpy(q, l->Vin, 8 * nv); q += 2 * nv; memcpy(q, a, 4 * na); q += na; memcpy(q, y, 4 * np); q += np;
            q[0] = l->tap.tag; q[1] = b->dead(b);
        }
    }
    ring_put(&l->ring, x0, b->nx, l->Vin, a, na, y, nv);
    /* everyone is graded, against "nothing changes" */
    float k = l->c.fade, e0 = 0, ee = 0, adiff = 0;
    for (int i = 0; i < np; i++) {
        float s = 1 / l->sdx[i], d = (y[i] - x0[i]) * s, q = (y[i] - ens[i]) * s;
        e0 += d * d; ee += q * q;
    }
    for (int i = 0; i < na; i++) adiff += fabsf(a[i] - A[second][i]);
    e0 /= np; ee /= np;
    l->e0 += k * (e0 - l->e0);
    for (int r = 1; r < R; r++) {
        float e = 0, f = 0;
        for (int i = 0; i < np; i++) { float s = 1 / l->sdx[i], q = (y[i] - B[r][0][i]) * s, z = (y[i] - B[r][1][i]) * s; e += q * q; f += z * z; }
        e = fminf(e / np, 1e4f); f = fminf(f / np, 1e4f);
        l->ein[r] += k * (e - l->ein[r]);
        if (adiff > 1e-3f) l->ealt[r] += k * ((f - e) / (f + e + 1e-9f) + 1 - l->ealt[r]);   /* 1 = cannot tell, 2 = always can, 0 = backwards */
        float skill = 1 - l->ein[r] / (l->e0 + 1e-6f);
        float tell = 1 - l->c.contrast + l->c.contrast * fminf(1, fmaxf(0, l->ealt[r]));
        l->trust[r] = skill > 0 ? skill * tell : 0;
    }
    if (J) {                     /* promises against results, in units of one ordinary tick of change */
        float u = 1e-9f; for (int i = 0; i < nv; i++) u += l->Vin[nv + i] * l->sdx[i] * l->sdx[i];
        float v0 = V_of(l->Vin, x0, nv); u += sqrtf(-u * v0);
        l->said += fminf(9, fmaxf(-9, (V_of(l->Vin, ens, nv) - v0) / u)); l->did += fminf(9, fmaxf(-9, (V_of(l->Vin, y, nv) - v0) / u));
    }
    /* everyone learns from the grade; whoever explained it best learns most, so specialists stay specialists */
    if (l->c.learn > 0) {
        float best = 1e30f; for (int r = 1; r < R; r++) if (l->ein[r] < best) best = l->ein[r];
        for (int r = 1; r < R; r++) reflex_learn_model(l->r[r], x0, a, y, l->c.learn * (best + 1e-6f) / (l->ein[r] + 1e-6f), k);
    }
    if (l->c.plearn > 0 && l->driver) reflex_learn_policy(l->r[l->driver], x0, l->Vin, l->c.plearn);
    /* did my own bet hold, and if not, whose fault is it? */
    int miss = J && ee > l->c.misstol * l->c.misstol && ee > 0.5f * e0;
    l->ticks++; l->misses += miss; l->sincewake++;
    l->missrate += k * (miss - l->missrate);
    if (b->dead(b) || l->missrate > l->c.wakeat) {
        const char *why = b->dead(b) ? "the world ended" : "bets keep missing";
        if (!l->child) wake(l, why);
        else if (V_of(a, y, nv) > V_of(a, x0, nv)) wake(l, "child raised V but my bet missed");
        else wake(l->child, "parent bet missed and I did not raise V");
        l->missrate = 0;
    }
    el += now_ns() - t0; l->ns_think += el; if (el > l->ns_max) l->ns_max = el;
}
