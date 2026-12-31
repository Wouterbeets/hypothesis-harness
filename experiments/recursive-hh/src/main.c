/* hh LADDER collect ...   record what the top level sees while it wanders
 * hh LADDER push ...      push the body and count who stays up
 * hh LADDER run ...       one episode, per-level report, optional pose trace
 * hh LADDER names         print the channel names
 */
#include "hh.h"
#include <math.h>
#include <omp.h>
#include <stdlib.h>
#include <string.h>

typedef struct { Body *b; int n; Level lv[12]; float root[HH_MAXA]; double tick[12]; } Stack;
static const Cfg dflt = { .ratio = 8, .far = 1, .judges = 5, .hold = 4, .margin = 0.05f, .fade = 0.1f, .doubt = 0.5f, .local = 0.2f,
    .misstol = 2.0f, .wakeat = 0.5f, .contrast = 0.5f, .cooldown = 500, .solo = -1, .nojudge = 0 };

static int setkey(Cfg *c, const char *k, float v) {
#define I(n) if (!strcmp(k, #n)) { c->n = (int)v; return 1; }
#define F(n) if (!strcmp(k, #n)) { c->n = v; return 1; }
    I(ratio) I(far) I(judges) I(hold) F(margin) F(fade) F(doubt) F(local) F(misstol) F(wakeat) F(contrast) F(learn) F(plearn) I(remember) I(cooldown) I(solo) I(nojudge)
    return 0;
}

/* A ladder file:
 *   body NAME
 *   set KEY VALUE ...            defaults for every level that follows
 *   level NAME DIR [KEY VALUE]*  bottom first; each stands on the one before
 *   root CHANNEL GOAL WEIGHT     the V handed to the top level                       */
static void stack_open(Stack *s, const char *path, int depth, char **over, int nover) {
    memset(s, 0, sizeof *s);
    FILE *f = fopen(path, "r"); if (!f) { perror(path); exit(1); }
    char line[512]; Cfg c = dflt; World *w = NULL;
    while (fgets(line, sizeof line, f)) {
        char *h = strchr(line, '#'); if (h) *h = 0;
        char *sv, *t = strtok_r(line, " \t\n", &sv); if (!t) continue;
        if (!strcmp(t, "body")) { s->b = body_open(strtok_r(NULL, " \t\n", &sv)); if (!s->b) exit(1); w = &s->b->w; }
        else if (!strcmp(t, "set")) { char *k, *v; while ((k = strtok_r(NULL, " \t\n", &sv)) && (v = strtok_r(NULL, " \t\n", &sv))) if (!setkey(&c, k, atof(v))) { fprintf(stderr, "unknown setting %s\n", k); exit(1); } }
        else if (!strcmp(t, "level")) {
            if (depth && s->n >= depth) continue;
            char *nm = strtok_r(NULL, " \t\n", &sv), *dir = strtok_r(NULL, " \t\n", &sv), *k, *v; Cfg q = c;
            if (!s->n) q.ratio = 1;
            while ((k = strtok_r(NULL, " \t\n", &sv)) && (v = strtok_r(NULL, " \t\n", &sv))) if (!setkey(&q, k, atof(v))) { fprintf(stderr, "unknown setting %s\n", k); exit(1); }
            for (int i = 0; i + 1 < nover; i += 2) {   /* command line: KEY VALUE, or LEVEL.KEY VALUE */
                char *d = strchr(over[i], '.');
                if (!d) setkey(&q, over[i], atof(over[i + 1]));
                else if (!strncmp(over[i], nm, d - over[i]) && !nm[d - over[i]]) setkey(&q, d + 1, atof(over[i + 1]));
            }
            /* a level runs its own ticks; how many of them make one of my parent's is my parent's ratio */
            level_init(&s->lv[s->n], w, s->n ? &s->lv[s->n - 1] : NULL, nm, q);
            level_load(&s->lv[s->n], dir);
            w = &s->lv[s->n].up; s->n++;
        }
        else if (!strcmp(t, "root")) {
            char *ch = strtok_r(NULL, " \t\n", &sv); float g = atof(strtok_r(NULL, " \t\n", &sv)), wt = atof(strtok_r(NULL, " \t\n", &sv)); int hit = 0; const World *bw = &s->b->w;
            size_t n = strlen(ch); int wild = ch[n - 1] == '*'; if (wild) n--;          /* q.* means every channel that starts with q. */
            for (int i = 0; i < bw->nv; i++) if (wild ? !strncmp(bw->xname[i], ch, n) : !strcmp(bw->xname[i], ch)) { s->root[i] = g; s->root[bw->nv + i] = wt; hit = 1; }
            if (!hit) { fprintf(stderr, "root: no channel %s\n", ch); exit(1); }
        }
    }
    fclose(f);
    /* the file gives each level its own ratio to the level below; a level as a world runs parent-ratio ticks */
    double t = s->b->tick; int r[12]; for (int i = 0; i < s->n; i++) r[i] = s->lv[i].c.ratio;
    for (int i = 0; i < s->n; i++) { t *= i ? r[i] : 1; s->tick[i] = t; s->lv[i].c.ratio = i + 1 < s->n ? r[i + 1] : 1; }
}
static void stack_reset(Stack *s, uint64_t seed, float noise) { s->b->reset(s->b, seed, noise); level_reset(&s->lv[s->n - 1]); }

static const char *opt(int c, char **v, const char *k, const char *d) { for (int i = 0; i + 1 < c; i++) if (v[i][0] == '-' && !strcmp(v[i] + 1, k)) return v[i + 1]; return d; }
static float optf(int c, char **v, const char *k, float d) { const char *s = opt(c, v, k, NULL); return s ? atof(s) : d; }

/* a random V near the root, so a level learns to serve more than one goal */
static void random_V(Rng *r, const Stack *s, const float *x, float *V) {
    int nv = s->b->w.nv; float u = rng_f(r);
    memcpy(V, s->root, 8 * nv);
    if (u < 0.35f) return;
    float wide = powf(10, -1.2f + 1.5f * rng_f(r)), keep = 0.1f + 0.9f * rng_f(r) * rng_f(r);
    for (int i = 0; i < nv; i++) {
        float base = rng_f(r) < 0.5f ? s->root[i] : x[i];
        V[i] = base + wide * rng_n(r);
        if (rng_f(r) < keep) V[nv + i] = powf(10, -2 + 2 * rng_f(r)); else if (u < 0.65f) V[nv + i] = 0;
    }
}

static void collect(Stack *all, int c, char **v) {
    long want = optf(c, v, "n", 100000); const char *out = opt(c, v, "o", "data.bin");
    float sig = optf(c, v, "sig", 0.5f), pushmax = optf(c, v, "push", 10), noise = optf(c, v, "noise", 1), secs = optf(c, v, "secs", 6);
    uint64_t seed = optf(c, v, "seed", 1); float vmix = optf(c, v, "vmix", 1);
    FILE *f = fopen(out, "wb"); World *w = all[0].lv[all[0].n - 1].below; int nx = w->nx, nv = w->nv, na = w->na;
    int np = NP(nx), row = nx + 2 * nv + na + np + 2; long got = 0, eps = 0, falls = 0;
    fprintf(f, "HHD3 %d %d %d %d\n", nx, nv, na, w->is_v);
#pragma omp parallel
    {
        Stack *s = &all[omp_get_thread_num()]; Level *top = &s->lv[s->n - 1]; Body *b = s->b;
        int cap = 4096, n = 0; float *buf = malloc(4ul * cap * row);
        while (1) {
            long e;
#pragma omp atomic capture
            e = eps++;
            if (got >= want) break;
            Rng r = { seed * 1000003ull + e * 7919 }; rng_u64(&r);
            stack_reset(s, rng_u64(&r), noise * 2 * rng_f(&r));
            top->explore = rng_f(&r) < 0.85f; top->rng = r; rng_u64(&r);
            top->xsig = sig * powf(10, -1.5f + 1.5f * rng_f(&r)); top->xhold = powf(10, 1.7f * rng_f(&r)) - 1; top->xmask = powf(10, -1.2f + 1.2f * rng_f(&r));
            float T = secs * (0.3f + rng_f(&r)), nextpush = rng_f(&r) * 3, nextV = 0, V[HH_MAXA], tick = s->tick[s->n - 1];
            while (b->time < T && !b->w.dead(&b->w)) {
                if (b->time >= nextpush && pushmax > 0) { float j = pushmax * rng_f(&r), th = 6.2832f * rng_f(&r); b->push(b, j * cosf(th), j * sinf(th), 0.1f); nextpush = b->time + 1 + 2 * rng_f(&r); }
                if (b->time >= nextV) { if (vmix > 0) random_V(&r, s, top->x, V); else memcpy(V, s->root, 8 * nv); nextV = b->time + tick * (1 + 16 * rng_f(&r)); }
                float *q = buf + (long)n * row;
                memcpy(top->Vin, V, 8 * nv);
                memcpy(q, top->x, 4 * nx); memcpy(q + nx, V, 8 * nv);
                level_tick(top);
                memcpy(q + nx + 2 * nv, top->act, 4 * na); memcpy(q + nx + 2 * nv + na, top->x, 4 * np);
                q[row - 2] = (float)(e % 1000003); q[row - 1] = b->w.dead(&b->w);
                if (++n == cap) {
#pragma omp critical
                    { fwrite(buf, 4 * row, n, f); got += n; } 
                    n = 0;
                }
            }
            if (b->w.dead(&b->w)) {
#pragma omp atomic
                falls++;
            }
            if (n) {
#pragma omp critical
                { fwrite(buf, 4 * row, n, f); got += n; }
                n = 0;
            }
        }
        free(buf);
    }
    fclose(f); printf("%s: %ld rows of %d, %ld episodes, %ld falls\n", out, got, row, eps, falls);
}

/* Learn on the job: the whole ladder runs, some levels wander a little, and every level keeps rows. */
static void live(Stack *all, int c, char **v) {
    const char *dir = opt(c, v, "o", "/tmp/hhlive"); float mins = optf(c, v, "secs", 6), pushmax = optf(c, v, "push", 20), noise = optf(c, v, "noise", 1), sig = optf(c, v, "sig", 0.5f), wand = optf(c, v, "wander", 0.5f), sense = optf(c, v, "sense", 0);
    long rows = optf(c, v, "n", 100000); int E = optf(c, v, "eps", 400), L = all[0].n; uint64_t seed = optf(c, v, "seed", 1); FILE *f[12]; long got[12] = {0}; double life = 0, seen = 0.7, lived = 0.5 * mins; int up = 0;
    seen = 1;
    for (int l = 0; l < L; l++) { char p[512]; snprintf(p, sizeof p, "%s/l%d.bin", dir, l); f[l] = fopen(p, "wb"); if (!f[l]) { perror(p); exit(1); } World *w = all[0].lv[l].below; fprintf(f[l], "HHD3 %d %d %d %d\n", w->nx, w->nv, w->na, w->is_v); }
#pragma omp parallel for schedule(dynamic) reduction(+:life,up)
    for (int e = 0; e < E; e++) {
        Stack *s = &all[omp_get_thread_num()]; Body *b = s->b; Level *top = &s->lv[s->n - 1]; Rng r = { seed * 1000003ull + e * 7919 }; rng_u64(&r); b->sense = sense * rng_f(&r);
        stack_reset(s, rng_u64(&r), noise * 1.5f * rng_f(&r));
        float expect = lived / seen;
        for (int l = 0; l < L; l++) {
            Level *q = &s->lv[l]; q->rng.s = rng_u64(&r); q->explore = rng_f(&r) < wand / (l + 1 < L ? 2 : 1); q->xsig = sig * powf(10, -1.5f + 1.5f * rng_f(&r)); q->xhold = powf(10, 1.5f * rng_f(&r)) - 1; q->xmask = powf(10, -1.2f + 1.2f * rng_f(&r));
            q->tap.cap = 8192; if (!q->tap.buf) q->tap.buf = malloc(4ul * q->tap.cap * level_row(q));
            q->tap.n = q->tap.left = 0; q->tap.tag = e; q->tap.keep = fminf(1, rows * s->tick[l] / (E * expect));
        }
        float next = rng_f(&r) * 2;
        while (b->time < mins && !b->w.dead(&b->w)) {
            if (b->time >= next) { float j = pushmax * rng_f(&r), th = 6.2832f * rng_f(&r); b->push(b, j * cosf(th), j * sinf(th), 0.1f); next = b->time + 1.5f + 2 * rng_f(&r); }
            top->up.step(&top->up, s->root);
        }
        life += b->time; up += !b->w.dead(&b->w);
#pragma omp critical
        { lived += b->time; seen++; for (int l = 0; l < L; l++) { fwrite(s->lv[l].tap.buf, 4 * level_row(&s->lv[l]), s->lv[l].tap.n, f[l]); got[l] += s->lv[l].tap.n; } }
    }
    printf("live: %d/%d up, mean life %.2f of %.0f s, rows", up, E, life / E, mins); for (int l = 0; l < L; l++) { fclose(f[l]); printf(" %ld", got[l]); } printf("\n");
}

static void push(Stack *all, int c, char **v) {
    int N = optf(c, v, "n", 40); float secs = optf(c, v, "secs", 6), noise = optf(c, v, "noise", 0.5f), at = 1.0f, sense = optf(c, v, "sense", 0); uint64_t seed = optf(c, v, "seed", 9001);
    char list[256]; snprintf(list, sizeof list, "%s", opt(c, v, "j", "0,5,10,15,20,25,30")); float J[32]; int nj = 0;
    for (char *t = strtok(list, ","); t; t = strtok(NULL, ",")) J[nj++] = atof(t);
    float area = 0;
    for (int k = 0; k < nj; k++) {
        int up = 0; double life = 0, cost = 0; long wk[12] = {0};
#pragma omp parallel for schedule(dynamic) reduction(+:up,life,cost)
        for (int i = 0; i < N; i++) {
            Stack *s = &all[omp_get_thread_num()]; Body *b = s->b; Level *top = &s->lv[s->n - 1]; b->sense = sense;
            stack_reset(s, seed + i, noise); int pushed = 0; double w0[12]; long wks[12]; for (int l = 0; l < s->n; l++) wks[l] = s->lv[l].wakes; (void)w0;
            while (b->time < at + secs && !b->w.dead(&b->w)) {
                if (!pushed && b->time >= at) { float th = 6.2831853f * (i + 0.5f) / N; b->push(b, J[k] * cosf(th), J[k] * sinf(th), 0.1f); pushed = 1; }
                top->up.step(&top->up, s->root);
                float v = V_of(s->root, top->x, b->w.nv); cost -= v * s->tick[s->n - 1];
            }
            up += !b->w.dead(&b->w); life += b->time;
#pragma omp critical
            for (int l = 0; l < s->n; l++) wk[l] += s->lv[l].wakes - wks[l];
        }
        printf("push %5.1f N s  up %3d/%d  mean life %.2f s  cost/s %.3f  wakes", J[k], up, N, life / N, cost / life);
        for (int l = 0; l < all[0].n; l++) printf(" %ld", wk[l]);
        printf("\n"); fflush(stdout); area += (float)up / N;
    }
    printf("score %.3f\n", area / nj);
}

static void report(Stack *all, int nt) {
    for (int l = all[0].n - 1; l >= 0; l--) {
        long tk = 0, ms = 0, wk = 0, sw = 0; double ns = 0, mx = 0, said = 0, did = 0; int R = all[0].lv[l].nr; long dr[HH_MAXR] = {0};
        for (int t = 0; t < nt; t++) { Level *q = &all[t].lv[l]; tk += q->ticks; ms += q->misses; wk += q->wakes; sw += q->switches; ns += q->ns_think; said += q->said; did += q->did; if (q->ns_max > mx) mx = q->ns_max; for (int i = 0; i < R; i++) dr[i] += q->drove[i]; }
        if (!tk) continue;
        Level *q = &all[0].lv[l];
        printf("%-6s tick %7.3f s  think %6.1f us  missed %.1f%%  switches %.1f%%  wakes %ld  V promised %+.3f got %+.3f ", q->name, all[0].tick[l], ns / tk / 1e3, 100.0 * ms / tk, 100.0 * sw / tk, wk, said / tk, did / tk);
        int shown = 0; for (int i = 0; i < R && shown < 8; i++) if (dr[i] * 50 > tk) { printf(" %s:%.0f%%(t%.2f)", q->r[i]->name, 100.0 * dr[i] / tk, q->trust[i]); shown++; }
        printf("\n");
    }
}

static void run(Stack *s, int c, char **v) {
    float secs = optf(c, v, "secs", 5), j = optf(c, v, "j", 0), th = optf(c, v, "dir", 0) * 0.0174533f, at = optf(c, v, "at", 1), every = optf(c, v, "every", 0.25f); uint64_t seed = optf(c, v, "seed", 1);
    const char *tr = opt(c, v, "trace", NULL); FILE *f = tr ? fopen(tr, "wb") : NULL; Level *top = &s->lv[s->n - 1]; Body *b = s->b; float next = 0, nt = 0; int pushed = 0;
    int full = optf(c, v, "full", 0), nv = b->w.nv; stack_reset(s, seed, optf(c, v, "noise", 0.5f));
    while (b->time < secs && !b->w.dead(&b->w)) {
        if (!pushed && b->time >= at) { b->push(b, j * cosf(th), j * sinf(th), 0.1f); pushed = 1; }
        top->up.step(&top->up, s->root);
        if (f && b->trace && b->time >= nt) { b->trace(b, f); nt = b->time + 0.02f; }
        if (b->time >= next) {
            next = b->time + every; printf("%6.3f V %8.3f ", b->time, V_of(s->root, top->x, nv));
            int m = full ? nv : nv < 11 ? nv : 11; for (int i = 0; i < m; i++) printf(" %s %.2f", b->w.xname[i], top->x[i]);
            for (int l = 0; l < s->n; l++) printf(" | %s", s->lv[l].r[s->lv[l].driver]->name);
            printf("\n");
        }
    }
    printf("%s at %.2f s\n", b->w.dead(&b->w) ? "DOWN" : "UP", b->time); if (f) fclose(f);
}

int main(int c, char **v) {
    if (c < 3) { fprintf(stderr, "usage: hh LADDER collect|push|run|names [-depth N] [-n ..] [with KEY VALUE ...]\n"); return 2; }
    int nt = omp_get_max_threads(), depth = optf(c, v, "depth", 0), wi = c; for (int i = 3; i < c; i++) if (!strcmp(v[i], "with")) wi = i;
    Stack *all = calloc(nt, sizeof *all); for (int i = 0; i < nt; i++) stack_open(&all[i], v[1], depth, v + wi + 1, wi < c ? c - wi - 1 : 0);
    if (!strcmp(v[2], "collect")) collect(all, c, v);
    else if (!strcmp(v[2], "live")) live(all, c, v);
    else if (!strcmp(v[2], "push")) push(all, c, v);
    else if (!strcmp(v[2], "run")) run(&all[0], c, v);
    else if (!strcmp(v[2], "names")) { World *w = &all[0].b->w; for (int i = 0; i < w->nx; i++) printf("%d %s%s\n", i, w->xname[i], i < w->nv ? " v" : ""); for (int i = 0; i < w->na; i++) printf("a %s\n", w->aname[i]); return 0; }
    else return 2;
    report(all, nt); return 0;
}
