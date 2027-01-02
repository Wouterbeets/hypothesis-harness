#define _GNU_SOURCE
#include "hh.h"
#include <dirent.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "skills.h"
/* V over the channels and, in its tail, over the extra sensors */
float V_all(const Level *l, const float *V, const float *x) { int nv = l->up.nv, n = l->up.naux; const float *t = V + NVA(nv); float s = V_of(V, x, nv); for (int i = 0; i < n; i++) if (t[n + i] != 0) s -= t[n + i] * miss_of(x[l->up.nx + i] - t[i]); return s; }
#include "live.h"

static double now_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e9 + t.tv_nsec; }
float rng_n(Rng *r) { float u = rng_f(r) + 1e-7f, v = rng_f(r); return sqrtf(-2 * logf(u)) * cosf(6.2831853f * v); }

/* ---- me, as a world for the level above ---- */
static const float *up_obs(World *w) { return ((Level *)w->self)->x; }
static void up_raw(const World *w, double *q, double *v, int *nq, int *nqv, double *t) { const World *b = ((const Level *)w->self)->below; if (b->raw) b->raw(b, q, v, nq, nqv, t); else { if (nq) *nq = *nqv = 0; if (t) *t = 0; } }
static int up_dead(World *w) { Level *l = w->self; return l->below->dead(l->below); }
static void see(Level *l) {            /* what I pass up: my world's state, and how my own loop is doing */
    const float *o = l->below->obs(l->below);
    int nb = l->below->nx - HH_META;
    memcpy(l->x, o, sizeof(float) * nb); if (l->below->naux) memcpy(l->x + l->below->nx, o + l->below->nx, sizeof(float) * l->below->naux);
    float best = 0; l->oracle = 0; for (int i = 1; i < l->nr; i++) if (l->trust[i] > best) { best = l->trust[i]; l->oracle = i; }
    float v = V_all(l, l->Vin, l->x), sw = 1e-3f;
    for (int i = 0; i < l->up.nv; i++) sw += l->Vin[l->up.nv + i];
    for (int i = 0; i < l->up.naux; i++) sw += l->Vin[NVA(l->up.nv) + l->up.naux + i];
    l->x[nb] = tanhf(l->gain); l->x[nb + 1] = best; l->x[nb + 2] = l->missrate; l->x[nb + 3] = -sqrtf(fmaxf(0, -v) / sw) / (1 + sqrtf(fmaxf(0, -v) / sw));
}
static void up_step(World *w, const float *V) {
    Level *l = w->self;
    memcpy(l->Vin, V, sizeof(float) * (l->up.na + NTAIL(&l->up))); if (l->c.deaf) memset(l->Vin + l->up.na - 4, 0, 16);
    memcpy(l->price, V + l->up.na - 4, 16); if (l->c.skills) memset(l->Vin + l->up.na - 4, 0, 16);       /* skills are not told why they are wanted */
    float v0 = V_all(l, V, l->x);
    l->cut_up = 0;
    for (int k = 0; k < l->c.ratio && !up_dead(w); k++) {
        level_tick(l);
        if (l->surprised && k + 1 < l->c.ratio && l->c.alarm && l->ticks - l->lastcut >= l->c.alarm) { l->lastcut = l->ticks; l->cuts++; l->cut_up = 1; break; }
    }
    float v1 = V_all(l, V, l->x);
    l->gain = (v1 - v0) / (fabsf(v0) + 1e-3f);
    see(l);
}

int level_row(const Level *l) { const World *b = l->below; return b->nx + NVA(b->nv) + b->na + NP(b->nx) + l->nlean * b->na + 2; }
static const float *leans(const Level *l, const Reflex *r) {       /* the proposal this reflex adds to */
    if (!l->below->is_v) for (int k = 0; k < l->nlean; k++) if (r->who[k] > 0.5f) return l->lean + k * l->below->na;
    return NULL;
}
static int first_pass(const Reflex *r) { if (r->fn) return 1; if (r->has_model || r->mind) return 0; for (int k = 0; k < HH_SLOT; k++) if (r->who[k]) return 0; return 1; }
static void ring_put(Ring *g, const float *x, int nx, const float *V, const float *a, int na, const float *y, int nv) {
    if (!g->cap) return;
    memcpy(g->x + (size_t)g->at * nx, x, 4 * nx); memcpy(g->V + (size_t)g->at * NVA(nv), V, 4 * NVA(nv));
    memcpy(g->a + (size_t)g->at * na, a, 4 * na); memcpy(g->y + (size_t)g->at * nv, y, 4 * nv);
    g->at = (g->at + 1) % g->cap; if (g->n < g->cap) g->n++;
}

void level_init(Level *l, World *below, Level *child, const char *name, Cfg c) {
    memset(l, 0, sizeof *l);
    l->below = below; l->child = child; if (child) child->parent = l; l->c = c; l->depth = child ? child->depth + 1 : 0;
    snprintf(l->name, sizeof l->name, "%s", name);
    int nv = below->nv;
    static __thread char (*vn)[HH_NAME];
    vn = calloc(NVA(nv) + 2 * below->naux, HH_NAME); for (int i = 0; i < below->naux; i++) snprintf(vn[NVA(nv) + i], HH_NAME, "g.%.20s", below->xname[below->nx + i]), snprintf(vn[NVA(nv) + below->naux + i], HH_NAME, "w.%.20s", below->xname[below->nx + i]); for (int i = 0; i < HH_SLOT; i++) snprintf(vn[2 * nv + i], HH_NAME, "who.%d", i);
    for (int i = 0; i < nv; i++) { snprintf(vn[i], HH_NAME, "g.%.20s", below->xname[i]); snprintf(vn[nv + i], HH_NAME, "w.%.20s", below->xname[i]); }
    l->up = (World){ below->nx, nv, NVA(nv), 1, below->xname, (const char (*)[HH_NAME])vn, l, up_obs, up_step, up_dead }; l->up.raw = up_raw; l->up.xml = below->xml;
    l->up.naux = below->naux; if (hh_words) for (int i = 0; i < 4; i++) snprintf(vn[2 * nv + HH_SLOT - 4 + i], HH_NAME, "say.%d", i);
    Reflex *r = calloc(1, sizeof *r);
    l->slip = 0.05f; strcpy(r->name, "rest"); r->nx = below->nx; r->nv = nv; r->na = below->na; r->is_v = below->is_v; r->nt = NTAIL(below);
    l->r[0] = r; l->nr = 1;
    for (int i = 0; i < HH_MAXX; i++) l->sdx[i] = 1;
    l->ring.cap = 1024;
    l->ring.x = malloc(4ul * l->ring.cap * below->nx); l->ring.V = malloc(4ul * l->ring.cap * NVA(nv));
    l->ring.a = malloc(4ul * l->ring.cap * below->na); l->ring.y = malloc(4ul * l->ring.cap * nv);
}
static int byname(const struct dirent **a, const struct dirent **b) { return strcmp((*a)->d_name, (*b)->d_name); }
/* a mind's reflex in C: `// onto NAME` says whose proposal it starts from, `// back NAME` who acts when it cannot (default: the same) */
static Reflex *in_c(Level *l, const char *path) {
    Cell *k = cell_open(path, l->below); if (!k) return NULL;
    Reflex *r = calloc(1, sizeof *r); *r = *l->r[0]; r->mind = 1; r->nrule = 0; r->cell = k; r->out = 0; r->back = -1; r->ontoname[0] = 0; const char *s = strrchr(path, '/'); snprintf(r->name, sizeof r->name, "%.60s", s ? s + 1 : path); *strrchr(r->name, '.') = 0;
    FILE *f = fopen(path, "r"); char b[400]; while (f && fgets(b, sizeof b, f)) { sscanf(b, "// onto %63s", r->ontoname); sscanf(b, "// skill %31s", hh_skill); } if (f) fclose(f);
    return r;
}
int level_load(Level *l, const char *dir) {
    snprintf(l->dir, sizeof l->dir, "%s", dir);
    struct dirent **e = NULL; int n = scandir(dir, &e, NULL, byname);
    for (int i = 0; i < n; i++) {
        char *ext = strrchr(e[i]->d_name, '.');
        if (ext && !strcmp(ext, ".rfx") && l->nr < HH_MAXR) {
            char p[600]; snprintf(p, sizeof p, "%s/%s", dir, e[i]->d_name);
            Reflex *r = reflex_load(p, l->below);
            if (r) { snprintf(p, sizeof p, "%s/%s.rule", dir, r->name); if (reflex_rules(r, p, l->below) >= 0) l->r[l->nr++] = r; }
        }
        else if (ext && !strcmp(ext, ".walker") && l->nr < HH_MAXR) { char p[600]; snprintf(p, sizeof p, "%s/%s", dir, e[i]->d_name); Reflex *r = reflex_native(p, l->below); if (r) l->r[l->nr++] = r; }
        else if (ext && !strcmp(ext, ".mind") && l->nr < HH_MAXR) {      /* a mind's reflex: rules on top of another reflex's proposal */
            char p[600]; snprintf(p, sizeof p, "%s/%s", dir, e[i]->d_name);
            Reflex *r = calloc(1, sizeof *r); *r = *l->r[0]; r->mind = 1; snprintf(r->name, sizeof r->name, "%.*s", (int)(ext - e[i]->d_name), e[i]->d_name); if (reflex_rules(r, p, l->below) > 0) l->r[l->nr++] = r;
        }
        else if (ext && !strcmp(ext, ".c") && l->nr < HH_MAXR) { char p[600]; snprintf(p, sizeof p, "%s/%s", dir, e[i]->d_name); Reflex *r = in_c(l, p); if (r) l->r[l->nr++] = r; }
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
    for (int k = 0; k < l->below->slots && l->nr < HH_MAXR; k++) {          /* for everyone a V below may name, a reflex that backs them */
        Reflex *r = calloc(1, sizeof *r); *r = *l->r[0]; r->who[k] = 1; snprintf(r->name, sizeof r->name, "+%.60s", l->below->slot[k]); l->r[l->nr++] = r;
    }
    for (int i = 1; i < l->nr; i++) if (!l->r[i]->has_model && !l->r[i]->mind && l->up.slots < HH_SLOT) { l->slotof[l->up.slots] = i; snprintf(l->up.slot[l->up.slots++], 64, "%s", l->r[i]->name); }
    if (!l->below->is_v) l->nlean = l->up.slots;
    for (int i = 1; i < l->nr; i++) if (l->r[i]->has_model) { memcpy(l->sdx, l->r[i]->sdx, 4 * NP(l->up.nx)); break; }
    char p[600], nm[64]; snprintf(p, sizeof p, "%s/first.txt", dir); FILE *f = fopen(p, "r");
    for (int i = l->nr - 1; i > 0; i--) if (l->r[i]->has_model) l->first = i;      /* before any audition: something that tries, rather than something that does nothing */
    if (f) { float pr = l->c.proof; if (fscanf(f, "%63s %f", nm, &pr) >= 1) for (int i = 0; i < l->nr; i++) if (!strcmp(l->r[i]->name, nm)) l->first = i; l->c.proof = pr; fclose(f); }
    for (int i = 1; i < l->nr; i++) if (l->r[i]->mind) for (int j = 0; j < l->nr; j++) if (!l->r[j]->mind && !strcmp(l->r[j]->name, l->r[i]->ontoname)) l->r[i]->onto = j;
    for (int i = 1; i < l->nr; i++) if (l->r[i]->cell) l->r[i]->back = l->first != i && !l->r[l->first]->cell ? l->first : l->r[i]->onto;
    l->driver = l->first; return l->nr - 1;
}
void level_look(Level *l) { if (l->child) level_look(l->child); see(l); }      /* the world changed between ticks: look again */
void level_reset(Level *l) {
    if (l->child) level_reset(l->child);
    memset(l->act, 0, sizeof l->act); l->e0 = 1; l->driver = l->first; l->held = 1 << 20; l->missrate = 0; l->gain = 0; l->xleft = 0; l->sincewake = 1 << 20; l->ring.n = l->ring.at = 0;
    for (int i = 0; i < l->nr; i++) { l->ein[i] = 0.5f; l->ealt[i] = 1; l->trust[i] = l->r[i]->has_model ? 0.5f : 0; if (!l->c.remember) reflex_forget(l->r[i]); if (l->r[i]->mem) memset(l->r[i]->mem, 0, l->r[i]->memsize); }
    for (int i = 1; i < l->nr; i++) if (l->r[i]->cell) cell_life(l->r[i]->cell, l->tick);
    if (l->wire && !l->c.remember) { free(l->wire); l->wire = NULL; }
    if (l->c.skills) sk_reset(l);
    if (l->c.live) lv_reset(l);
    see(l);
}

/* ---- exploration: the level takes its own pick plus a held random offset ---- */
static void wander(Level *l, float *a) {
    World *b = l->below; int na = b->na;
    if (l->xleft-- <= 0) {
        l->xleft = (int)(-logf(rng_f(&l->rng) + 1e-6f) * l->xhold);
        l->xwho = b->is_v && rng_f(&l->rng) < 0.7f ? (int)(rng_u64(&l->rng) % (b->slots + 1)) : -1;
        for (int i = 0; i < na; i++) l->xoff[i] = rng_f(&l->rng) < l->xmask ? l->xsig * rng_n(&l->rng) : 0;
    }
    for (int i = 0; i < (b->is_v ? 2 * b->nv : na); i++) a[i] += l->xoff[i];
    if (b->is_v && l->xwho >= 0) { memset(a + 2 * b->nv, 0, 4 * HH_SLOT); if (l->xwho < b->slots) a[2 * b->nv + l->xwho] = 1; }
    if (b->is_v) for (int i = 0; i < b->nv; i++) { a[i] = fminf(8, fmaxf(-8, a[i])); a[b->nv + i] = fminf(1, fmaxf(0, a[b->nv + i])); }
    else for (int i = 0; i < na; i++) a[i] = fminf(1, fmaxf(-1, a[i]));
}

static void wake(Level *l, const char *why) {
    if (l->sincewake < l->c.cooldown) return;
    l->sincewake = 0; l->wakes++; l->wake_flag = 1; snprintf(l->wake_why, sizeof l->wake_why, "%s", why);
}

/* Whose mind should look at this? From the level whose bet broke, downwards:
 *   the level below had warned that it could not hold V: I asked for something out of reach, so me;
 *   it kept its word (at the bottom: until the very tick of the fall), and still my bet broke: my V was wrong, so me;
 *   it promised to hold V and fell short: ask the same question there. */
Level *level_blame(Level *l, const char *what, char *why, int n) {
    for (; l->child; l = l->child) {
        Level *k = l->child; if (!k->oracle) continue;
        if (k->got < 0 && k->vow < 0.5f * k->got) { snprintf(why, n, "%s, and the level below had warned it could not hold the V I gave: out of reach", what); return l; }
        if (k->child ? k->vow - k->got < 0.1f : k->lapsed < 3) { snprintf(why, n, "%s although the level below kept its word: my V was wrong", what); return l; }
    }
    snprintf(why, n, "%s: I promised to hold V and fell short", what); return l;
}

/* What is a state worth? What V says about it, about where it leads by the time my parent looks again, by
 * the time its parent does, and so on up. Those are bets the levels above already make, so I borrow their
 * world models. Each level thus sees one tick of its own and one of everybody above: a horizon on a log scale. */
static float worth(Level *l, const float *y) {
    int nv = l->up.nv, np = NP(l->up.nx); float n = 1, s = V_of(l->Vin, y, nv);
    if (!l->c.far) return s;
    float x[HH_MAXX] = {0}, z[HH_MAXX]; memcpy(x, y, 4 * np); const float *a = l->Vin;
    for (Level *p = l->parent; p && p->oracle && p->trust[p->oracle] > 0.05f; p = p->parent) { reflex_predict(p->r[p->oracle], x, 1, &a, z); memcpy(x, z, 4 * np); float t = p->trust[p->oracle]; t *= t; s += t * V_of(l->Vin, x, nv); n += t; }
    return s / n;
}

/* ---- same intent, different body ----
 * My models say what an action should do. If something between me and the world has changed, the outcomes look as if a
 * different action had been sent: h * a + o instead of a. Find that h and o by least squares, using my own model's
 * sensitivity to each action, and where the evidence is strong send the action that arrives as the one I meant. */
#define ADN 32
typedef struct { short echo[HH_MAXX], miss[HH_MAXX]; double A[2 * ADN][2 * ADN], b[2 * ADN], s2; float h[ADN], o[ADN], J[ADN][HH_MAXX]; long n; } Wire;
static void adapt_action(Level *l, float *a) {
    Wire *w = l->wire; if (!w) return;
    for (int j = 0; j < l->below->na; j++) if (w->h[j] != 1 || w->o[j]) a[j] = fminf(1, fmaxf(-1, (a[j] - w->o[j]) * w->h[j] / fmaxf(w->h[j] * w->h[j], 0.16f)));
}
static void adapt_arrive(const Level *l, float *a) { const Wire *w = l->wire; if (w) for (int j = 0; j < l->below->na; j++) a[j] = w->h[j] * a[j] + w->o[j]; }
static void adapt_learn(Level *l, const Reflex *m, const Reflex *m2, const float *x, const float *a, const float *y) {
    int na = l->below->na, np = NP(l->below->nx), D = 2 * na; if (na > ADN) return;
    Wire *w = l->wire; if (!w) { w = l->wire = calloc(1, sizeof *w); for (int j = 0; j < ADN; j++) w->h[j] = 1; }
    /* what I believe arrived, and how sensitive the outcome is around it */
    static __thread float Ab[ADN + 1][HH_MAXA], Y[(ADN + 1) * HH_MAXX], Y2[(ADN + 1) * HH_MAXX], K[ADN][HH_MAXX]; const float *ap[ADN + 1]; const float d = 0.1f; float got[HH_MAXA];
    /* a channel that merely repeats what I sent says nothing about what arrived */
    if (w->n < 100) for (int i = 0; i < np; i++) if (!w->miss[i]) { int hit = 0; for (int j = 0; j < na && !hit; j++) if (y[i] == a[j] && a[j] != 0) hit = j + 1; if (hit && (!w->echo[i] || w->echo[i] == hit)) w->echo[i] = hit; else w->miss[i] = 1, w->echo[i] = 0; }
    for (int j = 0; j < na; j++) got[j] = w->h[j] * a[j] + w->o[j];
    for (int j = 0; j <= na; j++) { memcpy(Ab[j], got, 4 * na); if (j < na) Ab[j][j] += d; ap[j] = Ab[j]; }
    reflex_predict(m, x, na + 1, ap, Y); reflex_predict(m2, x, na + 1, ap, Y2);     /* two models, so that one's mistakes about sensitivity do not pass for certainty (instrumental variables) */
    double F = l->c.amem, u[2 * ADN], ss = 0; float r[HH_MAXX];
    for (int i = 0; i < np; i++) { r[i] = fminf(20, fmaxf(-20, (y[i] - 0.5f * (Y[na * np + i] + Y2[na * np + i])) / l->sdx[i])); if (w->echo[i]) r[i] = 0; ss += r[i] * r[i]; }
    for (int j = 0; j < na; j++) for (int i = 0; i < np; i++) w->J[j][i] = (Y[j * np + i] - Y[na * np + i]) / d / l->sdx[i], K[j][i] = (Y2[j * np + i] - Y2[na * np + i]) / d / l->sdx[i];
    for (int i = 0; i < np; i++) if (w->echo[i]) for (int j = 0; j < na; j++) w->J[j][i] = K[j][i] = 0;
    w->s2 += 0.01 * (ss / np - w->s2); w->n++;
    for (int j = 0; j < na; j++) { double q = 0; for (int i = 0; i < np; i++) q += w->J[j][i] * (r[i]); for (int k = 0; k < na; k++) { double g = 0; for (int i = 0; i < np; i++) g += w->J[j][i] * K[k][i]; u[k] = g; q += g * (got[k] - a[k]); }
        w->b[j] = F * w->b[j] + q * a[j]; w->b[na + j] = F * w->b[na + j] + q * 0.3;      /* regress on (arrived - a) = (h-1) a + o */
        for (int k = 0; k < na; k++) { double g = u[k]; w->A[j][k] = F * w->A[j][k] + g * a[j] * a[k]; w->A[j][na + k] = F * w->A[j][na + k] + g * a[j] * 0.3; w->A[na + j][k] = F * w->A[na + j][k] + g * 0.3 * a[k]; w->A[na + j][na + k] = F * w->A[na + j][na + k] + g * 0.09; } }
    if (w->n % 5 || w->n < 20) return;
    static __thread double H[2 * ADN][2 * ADN + 1]; double z[2 * ADN];
    for (int j = 0; j < D; j++) { for (int k = 0; k < D; k++) H[j][k] = w->A[j][k]; H[j][j] += l->c.adapt; H[j][D] = w->b[j]; }
    for (int j = 0; j < D; j++) for (int k = j + 1; k < D; k++) { double f = H[k][j] / H[j][j]; if (f) for (int i = j; i <= D; i++) H[k][i] -= f * H[j][i]; }
    for (int j = D - 1; j >= 0; j--) { double v = H[j][D]; for (int k = j + 1; k < D; k++) v -= H[j][k] * z[k]; z[j] = v / H[j][j]; }
    for (int j = 0; j < na; j++) {
        double t = z[j] * z[j] * w->A[j][j] / (w->s2 + 1e-6), q = z[na + j] * z[na + j] * w->A[na + j][na + j] / (w->s2 + 1e-6);
        int on = isfinite(t) && t > l->c.agate * (w->h[j] != 1 ? 0.5 : 1), oo = isfinite(q) && q > l->c.agate * (w->o[j] != 0 ? 0.5 : 1);
        w->h[j] = on ? fmaxf(-2, fminf(2, 1 + z[j])) : 1; w->o[j] = oo ? fmaxf(-0.5f, fminf(0.5f, 0.3f * z[na + j])) : 0;
    }
}
float level_wire(const Level *l, int j, float *o) { const Wire *w = l->wire; *o = w ? w->o[j] : 0; return w ? w->h[j] : 1; }
void level_wire_copy(Level *l, const Level *from) { if (!from->wire) return; if (!l->wire) l->wire = malloc(sizeof(Wire)); memcpy(l->wire, from->wire, sizeof(Wire)); }

/* a mind's reflex proposes. If it is C and it crashed or is late, the one it stood in for does */
static __thread char did[HH_MAXR];       /* who has proposed this tick: a reflex may stand on another mind's */
static void mind_act(Level *l, int i, const float *x, float (*A)[HH_MAXA]) {
    if (did[i]) return; did[i] = 1; if (l->r[i]->mind && l->r[l->r[i]->onto]->mind) mind_act(l, l->r[i]->onto, x, A);
    float base[HH_MAXA]; int me = i;
    for (int hop = 0; hop < 8; hop++) {
        const Reflex *r = l->r[me], *on = r->mind ? l->r[r->onto] : r;
        if (r->mind && on->mind && did[r->onto] && r->onto != i) memcpy(base, A[r->onto], sizeof base); else if (first_pass(on)) memcpy(base, A[r->mind ? r->onto : me], sizeof base); else reflex_act(on, x, l->Vin, leans(l, on), base);
        if (!r->mind) { memcpy(A[i], base, sizeof base); return; }
        if (!r->cell) { reflex_act(r, x, l->Vin, base, A[i]); return; }
        memcpy(A[i], base, sizeof base); if (cell_act(r->cell, x, l->Vin, l->act, A[i])) { reflex_clamp(r, A[i]); return; }
        l->stood_in++; if (r->back < 0 || r->back == me) { memcpy(A[i], base, sizeof base); return; } me = r->back;
    }
}

/* ---- a black box: HH_BOX=PREFIX writes the last ticks of the bottom level before every fall to PREFIX-SEED.bin (float64 rows: t, stood_in, qpos true(22), qvel true(21), act(15), meant(15), h(15), o(15), V g.vel_x.. ) ---- */
#define BOXN 3000
#define BOXW 128
typedef struct { double r[BOXN][BOXW]; long n; } Box;
static __thread Box *box;
static int box_on(void) { static int z = -1; if (z < 0) z = getenv("HH_BOX") != NULL; return z; }
extern int body_true(const World *w, double *q, double *v, uint64_t *seed);
static void box_note(Level *l, const float *meant) {
    if (l->below->is_v) return; if (!box) box = calloc(1, sizeof *box);
    double *r = box->r[box->n++ % BOXN], q[64], v[64], t = 0; uint64_t sd; int na = l->below->na, nv = l->up.nv; int nq = body_true(l->below, q, v, &sd); if (!nq) return;
    l->below->raw(l->below, r + 30, r + 60, NULL, NULL, &t); int k = 0; r[k++] = t; r[k++] = l->stood_in; memcpy(r + k, q, 8 * 22); k += 22; memcpy(r + k, v, 8 * 21); k += 21;
    for (int j = 0; j < na; j++) r[k++] = l->act[j];
    for (int j = 0; j < na; j++) r[k++] = meant[j];
    for (int j = 0; j < na; j++) { float o; r[k++] = level_wire(l, j, &o); }
    for (int j = 0; j < na; j++) { float o; level_wire(l, j, &o); r[k++] = o; }
    for (int i = 0; i < 20; i++) if (k < BOXW) { if (i == 5 || i == 6 || i == 10 || i == 17 || i == 18) { r[k++] = l->Vin[i]; if (k < BOXW) r[k++] = l->Vin[nv + i]; } }
    for (int i = 17; i < 20; i++) r[k++] = l->x[i];
}
static void box_dump(Level *l) {
    if (!box) return; double q[64], v[64]; uint64_t sd; body_true(l->below, q, v, &sd); char p[400]; snprintf(p, sizeof p, "%s-%lu.bin", getenv("HH_BOX"), sd); FILE *f = fopen(p, "wb"); if (!f) return;
    long n = box->n < BOXN ? box->n : BOXN; for (long i = box->n - n; i < box->n; i++) fwrite(box->r[i % BOXN], 8, BOXW, f); fclose(f); box->n = 0;
}

/* ---- the loop ---- */
void level_tick(Level *l) {
    double t0 = now_ns();
    World *b = l->below; int nv = b->nv, np = NP(b->nx), na = b->na, R = l->nr;
    float x0[HH_MAXX]; memcpy(x0, l->x, 4 * (b->nx + b->naux)); hh_was = l->act;
    l->surprised = 0;
    if (l->c.skills) l->first = sk_pick(l, x0);
    if (l->c.live) l->first = lv_pick(l, x0);
    int live_miss = l->surprised;

    /* everyone proposes */
    static __thread float A[HH_MAXR][HH_MAXA] __attribute__((aligned(64)));
    static __thread float P[HH_MAXR * HH_MAXX], B[HH_MAXR][3][HH_MAXX];
    const float *ap[HH_MAXR]; int fixed = l->c.quick && (l->c.solo >= 0 || l->c.proof > 1e8f), who = l->c.solo >= 0 && l->c.solo < R ? l->c.solo : l->first;   /* quick: the driver is already known, so nobody else needs to think */
    for (int i = 0; i < R; i++) { ap[i] = A[i]; if (first_pass(l->r[i])) reflex_act(l->r[i], x0, l->Vin, NULL, A[i]); }
    int nt = NTAIL(b); for (int k = 0; k < l->nlean; k++) memcpy(l->lean + k * na, A[l->slotof[k]], 4 * na);
    for (int i = 0; i < R; i++) if (!first_pass(l->r[i]) && !l->r[i]->mind && (!fixed || i == who || i == l->first || (l->r[who]->mind && i == l->r[who]->onto) || (l->r[l->first]->mind && i == l->r[l->first]->onto))) reflex_act(l->r[i], x0, l->Vin, leans(l, l->r[i]), A[i]);
    memset(did, 0, sizeof did);
    for (int i = 0; i < R; i++) if (l->r[i]->mind && (!fixed || i == who || i == l->first)) mind_act(l, i, x0, A);

    int win = l->first, second = l->first;
    int J = 0, jud[16]; float jt[16];
    /* the most trusted judge */
    for (int k = 0; k < (l->c.quick ? 2 : l->c.judges) && k < 16; k++) {
        int bi = -1;
        for (int i = 1; i < R; i++) {
            int used = 0; for (int q = 0; q < J; q++) used |= jud[q] == i;
            if (!used && l->r[i]->has_model && l->trust[i] > 0.02f && (bi < 0 || l->trust[i] > l->trust[bi])) bi = i;
        }
        if (bi < 0) break;
        jud[J] = bi; jt[J++] = l->trust[bi];
    }
    float S[HH_MAXR], vow[HH_MAXR] = {0}, wx = 0, unit = 0; float ens[HH_MAXX]; 
    if (l->c.solo >= 0) win = second = l->c.solo < R ? l->c.solo : 0;
    else if (l->c.proof > 1e8f || (l->c.far && l->parent && (!l->parent->oracle || l->parent->trust[l->parent->oracle] < 0.05f))) win = second = l->first;   /* nobody can say where this leads: stay with the incumbent */
    else if (J) {
        /* every judge scores every proposal; only the lead over the incumbent counts, so errors a judge makes about all of them cancel */
        float m1[HH_MAXR] = {0}, m2[HH_MAXR] = {0}, odd[HH_MAXR] = {0}, m0 = 0, st = 0, v[HH_MAXR]; int f = l->first < R ? l->first : 0;
        for (int j = 0; j < J; j++) {
            reflex_predict(l->r[jud[j]], x0, R, ap, P); st += jt[j];
            for (int p = 0; p < R; p++) v[p] = worth(l, P + p * np);
            for (int p = 0; p < R; p++) { float d = v[p] - v[f]; m1[p] += jt[j] * d; m2[p] += jt[j] * d * d; odd[p] += jt[j] * reflex_odd(l->r[jud[j]], x0, A[p]); }
            m0 += jt[j] * v[f];
        }
        m0 /= st; wx = worth(l, x0); unit = fabsf(wx) + 1e-3f;
        if (l->c.nojudge) for (int p = 1; p < R; p++) if (l->r[p]->has_model) { const float *o = A[p]; reflex_predict(l->r[p], x0, 1, &o, P); m1[p] = st * (worth(l, P) - m0); m2[p] = m1[p] * m1[p] / st; }
        for (int p = 0; p < R; p++) {
            m1[p] /= st; float sd = sqrtf(fmaxf(0, m2[p] / st - m1[p] * m1[p]));
            vow[p] = (m0 + m1[p] - wx) / unit;
            S[p] = p == f ? 0 : m1[p] - l->c.doubt * sd - unit * (l->c.honest * fmaxf(0, l->debt[p] - l->debt[f]) + l->c.proof * l->slip * (p == l->driver ? 0.5f : 1) + l->c.local * l->slip * odd[p] / st);
        }
        win = f; for (int p = 0; p < R; p++) if (S[p] > S[win]) win = p;
        if (l->driver < R && l->driver != f && l->held < l->c.hold) win = l->driver;
        if (l->c.audit > 0 && l->driver < R && l->held < l->c.audit) win = l->driver;
        else if (l->c.audit > 0 && rng_f(&l->rng) < 0.05f) win = rng_u64(&l->rng) % R;      /* while learning, everyone gets a turn now and then */
        second = -1; for (int p = 0; p < R; p++) if (p != win && (second < 0 || S[p] > S[second])) second = p;
        if (second < 0) second = win;
    }
    if (l->c.solo < 0) for (int k = 0; k < l->up.slots; k++) if (l->Vin[2 * nv + k] > 0.5f) {     /* my parent bet on a driver: my incumbent if it backs the same one, for it has learned to do that better */
        int q = l->slotof[k]; win = (b->is_v ? !memcmp(l->r[q]->who, l->r[l->first]->who, sizeof l->r[q]->who) : l->r[l->first]->who[k] > 0.5f) ? l->first : q;
    }
    if (win != l->driver) { l->switches++; l->held = 0; l->driver = win; }
    l->held++; l->drove[win]++;
    float a[HH_MAXA]; memcpy(a, A[win], 4 * (na + nt));
    if (l->explore) wander(l, a);
    float meant[HH_MAXA]; memcpy(meant, a, 4 * na); float got[HH_MAXA]; if (l->c.adapt > 0 && !b->is_v) adapt_action(l, a); memcpy(got, a, 4 * na); if (l->c.adapt > 0 && !b->is_v) adapt_arrive(l, got);     /* bets are about what arrives */
    memcpy(l->act, a, 4 * (na + nt)); if (box_on()) box_note(l, meant);

    /* everyone bets, on the action that runs and on one that does not */
    const float *two[2] = { got, A[second] };
    char bets[HH_MAXR]; memset(bets, !fixed, sizeof bets); if (fixed) for (int j = 0; j < J; j++) bets[jud[j]] = 1;
    for (int i = 1; i < R; i++) if (bets[i]) reflex_predict(l->r[i], x0, 2, two, B[i][0]), memmove(B[i][1], B[i][0] + np, 4 * np);
    float st = 0; memset(ens, 0, sizeof ens);
    for (int j = 0; j < J; j++) { st += jt[j]; for (int i = 0; i < np; i++) ens[i] += jt[j] * B[jud[j]][0][i]; }
    if (J) for (int i = 0; i < np; i++) ens[i] /= st; else memcpy(ens, x0, 4 * np);
    double t1 = now_ns(); double el = t1 - t0;

    b->step(b, a);
    if (box_on() && !b->is_v && b->dead(b)) box_dump(l);
    int cut = l->child && l->child->cut_up; /* my child's bet broke and it came back early: nothing to grade, but news to pass on */

    t0 = now_ns();
    see(l);
    const float *y = l->x; float yraw[HH_MAXX]; memcpy(yraw, y, 4 * np);
    if (l->wire) for (int i = 0; i < np; i++) if (((Wire *)l->wire)->echo[i]) l->x[i] = meant[((Wire *)l->wire)->echo[i] - 1];   /* remember what I meant, not what it took */
    if (l->tap.buf) {
        if (l->tap.mute) l->tap.n -= l->tap.left > 0 ? 8 - l->tap.left : 0, l->tap.left = 0;   /* drop a run the coach cut short */
        if (!l->tap.mute && l->tap.left == 0 && rng_f(&l->rng) < l->tap.keep / 8 / (1 - l->tap.keep * 0.875f) && l->tap.n + 8 <= l->tap.cap) l->tap.left = 8;
        if (l->tap.left > 0) {
            float *q = l->tap.buf + (size_t)l->tap.n * level_row(l); l->tap.left--; l->tap.n++;
            memcpy(q, x0, 4 * b->nx); q += b->nx; memcpy(q, l->Vin, 4 * NVA(nv)); q += NVA(nv); memcpy(q, a, 4 * na); q += na; memcpy(q, y, 4 * np); q += np; memcpy(q, l->lean, 4 * l->nlean * na); q += l->nlean * na;
            q[0] = l->tap.tag; q[1] = b->dead(b);
        }
    }
    if (cut && !b->dead(b)) { l->ticks++; l->sincewake++; l->surprised = 1; l->ns_think += el; return; }
    ring_put(&l->ring, x0, b->nx, l->Vin, a, na, y, nv);
    if (l->c.adapt > 0 && !b->is_v && J) adapt_learn(l, l->r[jud[0]], l->r[jud[J > 1]], x0, a, yraw);
    /* everyone is graded, against "nothing changes" */
    float k = l->c.fade, e0 = 0, ee = 0, adiff = 0;
    for (int i = 0; i < np; i++) {
        float s = 1 / l->sdx[i], d = (y[i] - x0[i]) * s, q = (y[i] - ens[i]) * s;
        e0 += d * d; ee += q * q;
    }
    for (int i = 0; i < na; i++) adiff += fabsf(a[i] - A[second][i]);
    e0 /= np; ee /= np;
    l->e0 += k * (e0 - l->e0);
    for (int r = 1; r < R; r++) if (bets[r]) {
        float e = 0, f = 0;
        for (int i = 0; i < np; i++) { float s = 1 / l->sdx[i], q = (y[i] - B[r][0][i]) * s, z = (y[i] - B[r][1][i]) * s; e += q * q; f += z * z; }
        e = fminf(e / np, 1e4f); f = fminf(f / np, 1e4f);
        l->ein[r] += k * (e - l->ein[r]);
        if (adiff > 1e-3f) l->ealt[r] += k * ((f - e) / (f + e + 1e-9f) + 1 - l->ealt[r]);   /* 1 = cannot tell, 2 = always can, 0 = backwards */
        float skill = 1 - l->ein[r] / (l->e0 + 1e-6f);
        float tell = 1 - l->c.contrast + l->c.contrast * fminf(1, fmaxf(0, l->ealt[r]));
        l->trust[r] = skill > 0 ? skill * tell : 0;
    }
    if (unit > 0 && !l->explore) {  /* a promise not kept is a debt; it outlives the episode */
        float short_ = vow[win] - fmaxf(-10, (worth(l, y) - wx) / unit); long n = ++l->owned[win];
        l->slip += 0.005f * (fminf(5, fabsf(short_)) - l->slip);
        l->debt[win] += fmaxf(1.0f / n, 0.002f) * (short_ - l->debt[win]);
    }
    if (J) {                     /* promises against results, in units of one ordinary tick of change */
        float u = 1e-9f; for (int i = 0; i < nv; i++) u += l->Vin[nv + i] * l->sdx[i] * l->sdx[i];
        for (int i = 0; i < l->up.naux; i++) u += l->Vin[NVA(nv) + l->up.naux + i];
        float v0 = V_all(l, l->Vin, x0); u += sqrtf(fmaxf(0, -u * v0));
        l->said += l->vow = fminf(9, fmaxf(-9, (V_all(l, l->Vin, ens) - v0) / u)); l->did += l->got = fminf(9, fmaxf(-9, (V_all(l, l->Vin, y) - v0) / u));
    }
    /* everyone learns from the grade; whoever explained it best learns most, so specialists stay specialists */
    if (l->c.learn > 0) {
        float best = 1e30f; for (int r = 1; r < R; r++) if (l->ein[r] < best) best = l->ein[r];
        for (int r = 1; r < R; r++) reflex_learn_model(l->r[r], x0, a, y, l->c.learn * (best + 1e-6f) / (l->ein[r] + 1e-6f), k);
    }
    if (l->c.plearn > 0 && l->driver) reflex_learn_policy(l->r[l->driver], x0, l->Vin, leans(l, l->r[l->driver]), l->c.plearn);
    if (J) {                     /* how far results fell short of my word, in units of my usual slack; the worst of about the last second */
        float d = l->vow - l->got; l->slack += 0.01f * (fminf(d * d, 25 * l->slack + 1) - l->slack); l->lapsed = l->lapse; l->lapse = fmaxf(l->lapse * l->fadeout, d / sqrtf(l->slack + 1e-4f));
    }
    /* did my own bet hold, and if not, whose fault is it? */
    int miss = live_miss || (J && ee > l->c.misstol * l->c.misstol && ee > 0.5f * e0);
    l->surprised = miss; l->ticks++; l->misses += miss; l->sincewake++;
    l->missrate += k * (miss - l->missrate);
    /* one culprit per event. Live forecast surprise wakes this level directly; falls blame downwards from top */
    if (live_miss) {
        char why[128]; snprintf(why, sizeof why, "live V forecast surprised (pred %.2f vs got %.2f, err %.2f)", l->live_surp.vpred, l->live_surp.vact, l->live_surp.err);
        wake(l, why);
    } else if ((b->dead(b) && !l->parent) || l->missrate > l->c.wakeat) {
        char why[128]; Level *q = level_blame(l, b->dead(b) ? "it fell" : "bets kept missing", why, sizeof why); wake(q, why); l->missrate = 0;
    }
    el += now_ns() - t0; l->ns_think += el; if (el > l->ns_max) l->ns_max = el;
}

/* ---- the mind at a level: a letter out, a reflex back. The loop never waits for either. ---- */
void level_letter(const Level *l, double tick, FILE *f) {
    const World *b = l->below; int nx = b->nx, nv = b->nv, na = b->na; const Ring *g = &l->ring;
    fprintf(f, "# Level %s woke its mind\nwhy: %s\none tick is %.3f s\n", l->name, l->wake_why, tick);
    fprintf(f, "my action is %s\n\n", b->is_v ? "a goal for the level below: g.CHANNEL (target) and w.CHANNEL (weight, 0..1)" : "motor commands in -1..1; 0 holds the starting pose, 1 moves a joint target by 0.5 rad");
    const Level *q = l; while (q->child) q = q->child; if (q->below->about) fprintf(f, "## The body\n%s\n\n", q->below->about);
    fprintf(f, "## The goal I was given (channel target weight)\n"); for (int i = 0; i < nv; i++) if (l->Vin[nv + i] > 0.05f) fprintf(f, "%s %.2f %.2f\n", b->xname[i], l->Vin[i], l->Vin[nv + i]);
    fprintf(f, "\n## Reflexes (trust, share of driving)\n"); for (int i = 0; i < l->nr; i++) if (i < 1 || l->drove[i] * 100 > l->ticks) fprintf(f, "%s %.2f %.0f%%\n", l->r[i]->name, l->trust[i], 100.0 * l->drove[i] / (l->ticks + 1));
    /* the channels that moved most, over the last ticks */
    int n = g->n < 16 ? g->n : 16, pick[12], np = 0; float sc[HH_MAXX];
    for (int i = 0; i < nx; i++) { sc[i] = 0; for (int t = 0; t < n; t++) sc[i] = fmaxf(sc[i], fabsf(g->x[(size_t)((g->at - 1 - t + g->cap) % g->cap) * nx + i])); }
    for (; np < 12 && np < nx; np++) { int b0 = 0; for (int i = 1; i < nx; i++) if (sc[i] > sc[b0]) b0 = i; pick[np] = b0; sc[b0] = -1; }
    fprintf(f, "\n## The last %d ticks, channels that moved most\n", n); for (int k = 0; k < np; k++) fprintf(f, "%s ", b->xname[pick[k]]);
    fprintf(f, "| largest parts of my action\n");
    for (int t = n - 1; t >= 0; t--) {
        size_t j = (g->at - 1 - t + g->cap) % g->cap; const float *x = g->x + j * nx, *a = g->a + j * na;
        for (int k = 0; k < np; k++) fprintf(f, "%.2f ", x[pick[k]]);
        fprintf(f, "|"); int used[4] = { -1, -1, -1, -1 };
        for (int k = 0; k < 4; k++) { int m = -1; for (int i = 0; i < na; i++) if (i != used[0] && i != used[1] && i != used[2] && (m < 0 || fabsf(a[i]) > fabsf(a[m]))) m = i; used[k] = m; if (m >= 0) fprintf(f, " %s=%.2f", b->aname[m], a[m]); }
        fprintf(f, "\n");
    }
    fprintf(f, "\n## Channels I can read\n"); for (int i = 0; i < nx; i++) fprintf(f, "%s ", b->xname[i]); for (int i = 0; i < b->naux; i++) fprintf(f, "%s ", b->xname[nx + i]);
    fprintf(f, "\nand what my parent asks of me: my.g.CHANNEL, my.w.CHANNEL, my.say.0 to my.say.3; and what I did last tick: was.OUT\n\n## Outputs I can write\n"); for (int i = 0; i < na; i++) fprintf(f, "%s ", b->aname[i]);
    fprintf(f, "\n\n## Reply with a reflex: up to 160 lines of\nOUT += c * A [* B] [+ c0] [if G > t [and G2 < t2 [and G3 > t3]]]\n Terms add up on top of doing nothing (or of passing my goal straight down).\n");
}
int level_mind(Level *l, const char *path) {
    if (l->nr >= HH_MAXR) return -1;
    Reflex *r = calloc(1, sizeof *r); *r = *l->r[0]; r->nrule = 0; r->mind = 1; r->ontoname[0] = 0; r->out = 0; r->onto = l->r[l->first]->mind ? l->r[l->first]->onto : l->first;
    const char *s = strrchr(path, '/'); snprintf(r->name, sizeof r->name, "%.60s", s ? s + 1 : path); char *d = strrchr(r->name, '.'); if (d) *d = 0;
    if (d && !strcmp(strrchr(path, '.'), ".c")) { int on = r->onto; free(r); r = in_c(l, path); if (!r) return -1; r->onto = on; r->back = l->first; cell_life(r->cell, l->tick); }
    else if (reflex_rules(r, path, l->below) <= 0) { free(r); return -1; }
    if (r->ontoname[0]) { int hit = 0; for (int i = 0; i < l->nr; i++) { size_t n = strlen(r->ontoname); if ((!l->r[i]->out || !i) && !strncmp(l->r[i]->name, r->ontoname, n) && (!l->r[i]->name[n] || l->r[i]->name[n] == '@')) r->onto = i, hit = 1; } if (!hit) { snprintf(hh_err, sizeof hh_err, "no reflex called %.40s to stand on", r->ontoname); reflex_free(r); return -1; } }
    int k = l->nr; l->r[k] = r; l->trust[k] = 0; l->ein[k] = 1; l->ealt[k] = 1; l->debt[k] = 0; l->owned[k] = 0; l->drove[k] = 0; l->nr++; return k;
}
int level_admit(Level *l, const char *path, char *why, int n) {
    if (l->nr >= HH_MAXR) { snprintf(why, n, "no room"); return 0; }
    Reflex *r = calloc(1, sizeof *r); *r = *l->r[0]; r->nrule = 0; r->mind = 1; r->onto = l->r[l->first]->mind ? l->r[l->first]->onto : l->first;
    const char *s = strrchr(path, '/'); snprintf(r->name, sizeof r->name, "%.60s", s ? s + 1 : path); char *d = strrchr(r->name, '.'); if (d) *d = 0;
    if (reflex_rules(r, path, l->below) <= 0) { snprintf(why, n, "could not be read"); free(r); return 0; }
    const World *b = l->below; int nx = b->nx, nv = b->nv, na = b->na, R = l->nr, wins = 0, seen = 0; int o = l->oracle; float keep[HH_MAXA]; memcpy(keep, l->Vin, 4 * l->up.na);
    if (!o) { snprintf(why, n, "nobody here is trusted enough to judge it"); free(r); return 0; }
    for (int t = 0; t < l->ring.n; t += 1 + l->ring.n / 256) {             /* would it have been picked, on the states we just lived through? */
        const float *x = l->ring.x + (size_t)t * nx; float a[HH_MAXA], p[HH_MAXX]; memcpy(l->Vin, l->ring.V + (size_t)t * NVA(nv), 4 * NVA(nv));
        float base[HH_MAXA]; const Reflex *on = l->r[r->onto]; if (on->fn) memcpy(base, l->ring.a + (size_t)t * na, 4 * na); else reflex_act(on, x, l->Vin, leans(l, on), base);
        const float *q = a; reflex_act(r, x, l->Vin, base, a); reflex_predict(l->r[o], x, 1, &q, p); float mine = worth(l, p), best = -1e30f;
        for (int i = 0; i < R; i++) if (!l->r[i]->fn && !l->r[i]->mind) { reflex_act(l->r[i], x, l->Vin, leans(l, l->r[i]), base); q = base; reflex_predict(l->r[o], x, 1, &q, p); best = fmaxf(best, worth(l, p)); }
        for (int i = 0; i < na; i++) if (!isfinite(a[i])) { snprintf(why, n, "produced a number that is not finite"); memcpy(l->Vin, keep, 4 * l->up.na); free(r); return 0; }
        wins += mine > best; seen++;
    }
    memcpy(l->Vin, keep, 4 * l->up.na);
    snprintf(why, n, "judged best on %d of %d saved states", wins, seen);
    if (wins * 50 < seen || !seen) { free(r); return 0; }
    l->r[l->nr] = r; l->trust[l->nr] = 0; l->ein[l->nr] = 1; l->ealt[l->nr] = 1; l->nr++; return 1;
}
