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
#include <time.h>

typedef struct { Body *b; int n; Level lv[12]; float root[HH_MAXA]; double tick[12]; } Stack;
static const Cfg dflt = { .ratio = 8, .far = 1, .judges = 5, .hold = 4, .margin = 0.05f, .fade = 0.1f, .doubt = 0.5f, .local = 0.2f,
    .misstol = 2.0f, .wakeat = 0.5f, .contrast = 0.5f, .honest = 1, .proof = 1, .alarm = 4, .adapt = 0.1f, .amem = 0.9f, .agate = 50, .cooldown = 500, .solo = -1, .nojudge = 0, .lambda = 0.5f, .ahead = 64, .swap = 0.3f };

static int setkey(Cfg *c, const char *k, float v) {
#define I(n) if (!strcmp(k, #n)) { c->n = (int)v; return 1; }
#define F(n) if (!strcmp(k, #n)) { c->n = v; return 1; }
    I(ratio) I(far) I(judges) I(hold) F(margin) F(fade) F(doubt) F(local) F(misstol) F(wakeat) F(contrast) F(honest) F(proof) I(audit) I(alarm) F(adapt) F(amem) F(agate) F(learn) F(plearn) I(remember) I(cooldown) I(solo) I(quick) I(nojudge) I(skills) I(calib) F(lambda) I(live) I(ahead) F(swap)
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
            for (int i = 0; i < bw->naux; i++) if (!strcmp(bw->xname[bw->nx + i], ch)) { s->root[NVA(bw->nv) + i] = g; s->root[NVA(bw->nv) + bw->naux + i] = wt; hit = 1; }
            if (!hit) { fprintf(stderr, "root: no channel %s\n", ch); exit(1); }
        }
    }
    fclose(f);
    /* the file gives each level its own ratio to the level below; a level as a world runs parent-ratio ticks */
    int r[12]; for (int i = 0; i < s->n; i++) r[i] = s->lv[i].c.ratio;
    s->b->sub = r[0]; double t = s->b->tick * r[0]; extern float walker_every, walker_tick; walker_tick = t; walker_every = fmax(1, round(0.02 / t));
    for (int i = 0; i < s->n; i++) { t *= i ? r[i] : 1; s->tick[i] = t; s->lv[i].tick = t; s->lv[i].fadeout = expf(-t); s->lv[i].slack = 1; s->lv[i].c.ratio = i + 1 < s->n ? r[i + 1] : 1; }
}
static void stack_reset(Stack *s, uint64_t seed, float noise) { s->b->reset(s->b, seed, noise); level_reset(&s->lv[s->n - 1]); }

static void set_goal(Stack *s, float dx, float dy, float yaw) { if (s->b->goal) { s->b->goal(s->b, dx, dy, yaw); level_look(&s->lv[s->n - 1]); } }
static const char *opt(int c, char **v, const char *k, const char *d) { for (int i = 0; i + 1 < c; i++) if (v[i][0] == '-' && !strcmp(v[i] + 1, k)) return v[i + 1]; return d; }
static float optf(int c, char **v, const char *k, float d) { const char *s = opt(c, v, k, NULL); return s ? atof(s) : d; }

/* a random V near the root, so a level learns to serve more than one goal */
static void random_V(Rng *r, const Stack *s, const float *x, float *V) {
    int nv = s->b->w.nv; float u = rng_f(r);
    memcpy(V, s->root, 4 * NVA(nv));
    if (u < 0.35f) return;
    float wide = powf(10, -1.2f + 1.5f * rng_f(r)), keep = 0.1f + 0.9f * rng_f(r) * rng_f(r);
    for (int i = 0; i < nv; i++) {
        float base = rng_f(r) < 0.5f ? s->root[i] : x[i];
        V[i] = base + wide * rng_n(r);
        if (rng_f(r) < keep) V[nv + i] = powf(10, -2 + 2 * rng_f(r)); else if (u < 0.65f) V[nv + i] = 0;
    }
}

/* A coach: any reflex that came with rules but no model of its own can take the wheel for a while,
 * so the learners meet good states and not only their own falls. Levels above keep no rows meanwhile. */
typedef struct { float p, until; int on, lvl, idx, n, all[8]; } Coach;
static void coach_init(Coach *k, Stack *s, float p) { *k = (Coach){ p, 0, 0, -1, 0, 0, {0} }; for (int l = 0; l < s->n && k->lvl < 0; l++) for (int i = 1; i < s->lv[l].nr; i++) if (!s->lv[l].r[i]->has_model && k->n < 8) { k->lvl = l; k->idx = i; k->all[k->n++] = i; } }
static void coach_tick(Coach *k, Stack *s, Rng *r) {
    if (k->p <= 0 || k->lvl < 0) return;
    Level *q = &s->lv[k->lvl]; float t = s->b->time; const float *x = q->x;
    int trouble = !k->on && V_of(s->root, x, s->b->w.nv) < -0.6f && rng_f(r) < 0.7f * s->tick[s->n - 1] / 0.05f;
    if (t >= k->until || trouble) {
        k->on = trouble || rng_f(r) < k->p; k->until = t + (k->on ? 0.3f + 0.7f * rng_f(r) : 0.1f + 0.9f * rng_f(r) * rng_f(r) * 2);
        if (k->on) k->idx = k->all[rng_u64(r) % k->n]; q->c.solo = k->on ? k->idx : -1;
    }

}

static void collect(Stack *all, int c, char **v) {
    long want = optf(c, v, "n", 100000); const char *out = opt(c, v, "o", "data.bin");
    float sig = optf(c, v, "sig", 0.5f), pushmax = optf(c, v, "push", 10), noise = optf(c, v, "noise", 1), secs = optf(c, v, "secs", 6);
    uint64_t seed = optf(c, v, "seed", 1); float vmix = optf(c, v, "vmix", 1), coach = optf(c, v, "coach", 0), goal = optf(c, v, "goal", 0);
    FILE *f = fopen(out, "wb"); World *w = all[0].lv[all[0].n - 1].below; int nx = w->nx, nv = w->nv, na = w->na;
    int np = NP(nx), ns = all[0].lv[all[0].n - 1].nlean, row = nx + NVA(nv) + na + np + ns * na + 2; long got = 0, eps = 0, falls = 0;
    fprintf(f, "HHD5 %d %d %d %d %d\n", nx, nv, na, w->is_v, ns);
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
            float T = secs * (0.3f + rng_f(&r)), nextV = 0, ngoal = 0, V[HH_MAXA], tick = s->tick[s->n - 1]; Coach k; coach_init(&k, s, coach);
            b->rain = pushmax; b->rat = rng_f(&r) * 3; b->rmin = 1; b->rspan = 2; b->rrng.s = rng_u64(&r);
            while (b->time < T && !b->w.dead(&b->w)) {
                if (goal > 0 && b->goal && b->time >= ngoal) { float d = goal * rng_f(&r), th = 6.2832f * rng_f(&r); set_goal(s, d * cosf(th), d * sinf(th), rng_f(&r) < 0.5f ? 0 : rng_n(&r)); ngoal = b->time + 3 + 5 * rng_f(&r); }
                coach_tick(&k, s, &r);
                if (b->time >= nextV) { if (rng_f(&r) < vmix) random_V(&r, s, top->x, V); else memcpy(V, s->root, 4 * NVA(nv)); nextV = b->time + tick * (1 + 16 * rng_f(&r)); }
                float *q = buf + (long)n * row;
                memcpy(top->Vin, V, 4 * NVA(nv));
                memcpy(q, top->x, 4 * nx); memcpy(q + nx, V, 4 * NVA(nv));
                level_tick(top);
                memcpy(q + nx + NVA(nv), top->act, 4 * na); memcpy(q + nx + NVA(nv) + na, top->x, 4 * np); memcpy(q + nx + NVA(nv) + na + np, top->lean, 4 * ns * na);
                q[row - 2] = (float)(e % 1000003); q[row - 1] = b->w.dead(&b->w);
                if (!top->tap.mute && !(top->child && top->child->cut_up && !b->w.dead(&b->w)) && ++n == cap) {
#pragma omp critical
                    { fwrite(buf, 4 * row, n, f); got += n; } 
                    n = 0;
                }
            }
            if (k.lvl >= 0 && coach > 0) s->lv[k.lvl].c.solo = -1;
            top->tap.mute = 0;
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
static int boss(const Level *q, Rng *r);
static void live(Stack *all, int c, char **v) {
    const char *dir = opt(c, v, "o", "/tmp/hhlive"); float mins = optf(c, v, "secs", 6), pushmax = optf(c, v, "push", 20), noise = optf(c, v, "noise", 1), sig = optf(c, v, "sig", 0.5f), wand = optf(c, v, "wander", 0.5f), sense = optf(c, v, "sense", 0), coach = optf(c, v, "coach", 0), goal = optf(c, v, "goal", 0), tour = optf(c, v, "tour", 0);
    long rows = optf(c, v, "n", 100000); int E = optf(c, v, "eps", 400), L = all[0].n; uint64_t seed = optf(c, v, "seed", 1); FILE *f[12]; long got[12] = {0}; double life = 0, seen = 0.7, lived = 0.5 * mins; int up = 0;
    seen = 1; long treach = 0, tfall = 0;
    for (int l = 0; l < L; l++) { char p[512]; snprintf(p, sizeof p, "%s/l%d.bin", dir, l); f[l] = fopen(p, "wb"); if (!f[l]) { perror(p); exit(1); } World *w = all[0].lv[l].below; fprintf(f[l], "HHD5 %d %d %d %d %d\n", w->nx, w->nv, w->na, w->is_v, all[0].lv[l].nlean); }
#pragma omp parallel for schedule(dynamic) reduction(+:life,up)
    for (int e = 0; e < E; e++) {
        Stack *s = &all[omp_get_thread_num()]; Body *b = s->b; Level *top = &s->lv[s->n - 1]; Rng r = { seed * 1000003ull + e * 7919 }; rng_u64(&r); b->sense = sense * rng_f(&r);
        stack_reset(s, rng_u64(&r), noise * 1.5f * rng_f(&r));
        float expect = lived / seen;
        for (int l = 0; l < L; l++) {
            Level *q = &s->lv[l]; q->rng.s = rng_u64(&r); q->explore = rng_f(&r) < wand / (l + 1 < L ? 2 : 1); q->xsig = sig * powf(10, -1.5f + 1.5f * rng_f(&r)); q->xhold = powf(10, 1.5f * rng_f(&r)) - 1; q->xmask = powf(10, -1.2f + 1.2f * rng_f(&r));
            q->c.solo = rng_f(&r) < 0.25f ? boss(q, &r) : -1; q->tap.cap = 8192; if (!q->tap.buf) q->tap.buf = malloc(4ul * q->tap.cap * level_row(q));
            q->tap.n = q->tap.left = 0; q->tap.tag = e; q->tap.keep = fminf(1, rows * s->tick[l] / (E * expect));
        }
        float ngoal = 0; b->rain = pushmax; b->rat = rng_f(&r) * 2; b->rmin = 1.5f; b->rspan = 2; b->rrng.s = rng_u64(&r); Coach k; coach_init(&k, s, coach);
        if (tour > 0) { b->tour = tour; b->trng.s = rng_u64(&r); set_goal(s, 0.1f, 0, 0); b->hurtat = rng_f(&r) < 0.5f ? 1e9f : mins * rng_f(&r); }
        while (b->time < mins && (tour > 0 || !b->w.dead(&b->w))) {
            if (b->w.dead(&b->w)) { b->revive(b); level_look(top); }
            if (goal > 0 && b->goal && b->time >= ngoal) { float d = goal * rng_f(&r), th = 6.2832f * rng_f(&r); set_goal(s, d * cosf(th), d * sinf(th), rng_f(&r) < 0.5f ? 0 : rng_n(&r)); ngoal = b->time + 3 + 5 * rng_f(&r); }
            coach_tick(&k, s, &r);
            top->up.step(&top->up, s->root);
        }
        if (k.lvl >= 0 && coach > 0) { s->lv[k.lvl].c.solo = -1; for (int l = 0; l < L; l++) s->lv[l].tap.mute = 0; }
        for (int l = 0; l < L; l++) s->lv[l].c.solo = -1;
        life += b->time; up += tour > 0 ? b->falls == 0 : !b->w.dead(&b->w);
#pragma omp critical
        { treach += b->reached; tfall += b->falls; lived += b->time; seen++; for (int l = 0; l < L; l++) { fwrite(s->lv[l].tap.buf, 4 * level_row(&s->lv[l]), s->lv[l].tap.n, f[l]); got[l] += s->lv[l].tap.n; } }
    }
    if (tour > 0) printf("tour: %.2f targets and %.2f falls a minute\n", treach * 60 / life, tfall * 60 / life);
    printf("live: %d/%d up, mean life %.2f of %.0f s, rows", up, E, life / E, mins); for (int l = 0; l < L; l++) { fclose(f[l]); printf(" %ld", got[l]); } printf("\n");
}

static void push(Stack *all, int c, char **v) {
    int N = optf(c, v, "n", 40); float secs = optf(c, v, "secs", 6), noise = optf(c, v, "noise", 0.5f), at = 1.0f, sense = optf(c, v, "sense", 0); uint64_t seed = optf(c, v, "seed", 9001);
    char list[256]; snprintf(list, sizeof list, "%s", opt(c, v, "j", "0,5,10,15,20,25,30")); float J[32]; int nj = 0;
    for (char *t = strtok(list, ","); t; t = strtok(NULL, ",")) J[nj++] = atof(t);
    float area = 0; int bill = optf(c, v, "bill", 0);
    for (int k = 0; k < nj; k++) {
        double owed[HH_MAXX] = {0}; int up = 0, there = 0; double life = 0, cost = 0, dist = 0; long wk[12] = {0}; float goal = optf(c, v, "goal", 0); int gx = -1; for (int i = 0; i < all[0].b->w.nv; i++) if (!strcmp(all[0].b->w.xname[i], "goal_x")) gx = i;
#pragma omp parallel for schedule(dynamic) reduction(+:up,life,cost,there,dist)
        for (int i = 0; i < N; i++) {
            Stack *s = &all[omp_get_thread_num()]; Body *b = s->b; Level *top = &s->lv[s->n - 1]; b->sense = sense;
            stack_reset(s, seed + i, noise); int pushed = 0; double w0[12]; long wks[12]; for (int l = 0; l < s->n; l++) wks[l] = s->lv[l].wakes; (void)w0;
            if (goal > 0 && b->goal) { float g = 6.2831853f * ((i * 0.618034f) - floorf(i * 0.618034f)); set_goal(s, goal * cosf(g), goal * sinf(g), 0); }
            while (b->time < at + secs && !b->w.dead(&b->w)) {
                if (!pushed) { float th = 6.2831853f * (i + 0.5f) / N; float J_[2] = { J[k] * cosf(th), J[k] * sinf(th) }; b->pat = at; b->pjx = J_[0]; b->pjy = J_[1]; pushed = 1; }
                float t0 = b->time; top->up.step(&top->up, s->root);
                float v = V_of(s->root, top->x, b->w.nv); cost -= v * (b->time - t0);
                if (bill) for (int z = 0; z < b->w.nv; z++) { float d = top->x[z] - s->root[z], q = s->root[b->w.nv + z] * miss_of(d) * (b->time - t0);
#pragma omp atomic
                    owed[z] += q; }
            }
            up += !b->w.dead(&b->w); life += b->time;
            if (gx >= 0) { float d = 0.4f * hypotf(top->x[gx], top->x[gx + 1]); dist += b->w.dead(&b->w) ? 2 : d; there += !b->w.dead(&b->w) && d < 0.25f; }
#pragma omp critical
            for (int l = 0; l < s->n; l++) wk[l] += s->lv[l].wakes - wks[l];
        }
        printf("push %5.1f N s  up %3d/%d  mean life %.2f s  cost/s %.3f  wakes", J[k], up, N, life / N, cost / life);
        for (int l = 0; l < all[0].n; l++) printf(" %ld", wk[l]);
        if (gx >= 0) printf("  within 25 cm of the target %d, mean distance %.2f m", there, dist / N);
        if (bill) { printf("\n   "); for (int z = 0; z < all[0].b->w.nv; z++) if (owed[z] / life > 0.02) printf(" %s %.2f", all[0].b->w.xname[z], owed[z] / life); }
        printf("\n"); fflush(stdout); area += (float)up / N;
    }
    printf("score %.3f\n", area / nj);
}

/* Auditions: at each level, bottom first, every reflex drives alone through the same lives, and the best becomes the
 * incumbent. Then the level's own arbiter auditions too: is it any better at picking a driver than just keeping the
 * incumbent? If not it keeps its hands off. So learning can add skill to a level but cannot quietly take it away. */
/* same lives, two drivers: is b better than a beyond luck? */
static int better(const float *b, const float *a, int N) {
    double m = 0, q = 0; for (int i = 0; i < N; i++) { double d = b[i] - a[i]; m += d; q += d * d; }
    m /= N; double se = sqrt(fmax(1e-12, q / N - m * m) / N); return m > 2 * se && m > 0.01;
}
/* any reflex of a level that does not hand the wheel below to somebody other than the incumbent would */
static int boss(const Level *q, Rng *r) { for (int t = 0; t < 40; t++) { int i = rng_u64(r) % q->nr, any = 0; for (int k = 0; k < HH_SLOT; k++) any |= q->r[i]->who[k] > 0.5f; if (!any || !memcmp(q->r[i]->who, q->r[q->first]->who, sizeof q->r[i]->who)) return i; } return q->first; }
static float lives(Stack *all, int l, int solo, float proof, int N, int c, char **v, float *up, float *each, const float *rival) {
    float jmax = optf(c, v, "j", 30), secs = optf(c, v, "secs", 6), goal = optf(c, v, "goal", 0); uint64_t seed = optf(c, v, "seed", 777); int L = all[0].n; double life = 0, cost = 0; int done = 0;
    for (int lo = 0; lo < N; lo = done) {
    int hi = rival ? (lo + (N + 3) / 4 < N ? lo + (N + 3) / 4 : N) : N; done = hi;
#pragma omp parallel for schedule(dynamic) reduction(+:life,cost)
    for (int e = lo; e < hi; e++) {
        Stack *s = &all[omp_get_thread_num()]; Body *b = s->b; Level *top = &s->lv[L - 1]; Rng r = { seed * 7919 + e }; if (l >= 0) { s->lv[l].c.solo = solo; s->lv[l].c.proof = proof; }
        stack_reset(s, rng_u64(&r), 0.5f); float at = 0.7f + rng_f(&r), th = 6.2831853f * rng_f(&r), j = jmax * fmodf(0.5f + e * 0.618034f, 1), gd = goal * rng_f(&r), gt = 6.2831853f * rng_f(&r); int pushed = 0; double k = 0;
        int *bs = l >= 0 && l + 1 < L && rng_f(&r) < 0.5f ? &s->lv[l + 1].c.solo : NULL; if (bs) *bs = boss(&s->lv[l + 1], &r);     /* half the lives under another boss: a level has to serve whoever is above, not only today's incumbent */
        if (goal > 0 && b->goal) set_goal(s, gd * cosf(gt), gd * sinf(gt), 0);
        while (b->time < secs && !b->w.dead(&b->w)) {
            if (!pushed) { float J_[2] = { j * cosf(th), j * sinf(th) }; b->pat = at; b->pjx = J_[0]; b->pjy = J_[1]; pushed = 1; }
            float t0 = b->time; top->up.step(&top->up, s->root); k -= fmax(-30, V_of(s->root, top->x, b->w.nv)) * (b->time - t0);
        }
        life += fmin(1, b->time / secs); { float q = (k + 25 * fmax(0, secs - b->time)) / secs; cost += q; each[e] = -q; } if (l >= 0) s->lv[l].c.solo = -1; if (bs) *bs = -1;
    }
    if (rival && done < N && better(rival, each, done)) break;     /* already lost: do not waste more lives on it */
    }
    *up = life / done; return -cost / done;
}
static void crown(Level *q, int best, float proof) {
        char p[700], name[64]; snprintf(name, sizeof name, "%s", q->r[best]->name);
        if (q->r[best]->has_model && strcmp(name, "champ")) {   /* keep its weights safe from the next round of training */
            snprintf(p, sizeof p, "cp %s/%s.rfx %s/champ.rfx", q->dir, name, q->dir); if (!system(p)) snprintf(name, sizeof name, "champ");
        }
        snprintf(p, sizeof p, "%s/first.txt", q->dir); FILE *f = fopen(p, "w"); if (f) { int k = -1; for (int i = 0; i < HH_SLOT; i++) if (q->r[best]->who[i] > 0.5f || (i < q->nlean && q->slotof[i] == best)) k = i;
            if (q->r[best]->mind) for (int i = 0; i < HH_SLOT; i++) if (q->r[q->r[best]->onto]->who[i] > 0.5f || (i < q->nlean && q->slotof[i] == q->r[best]->onto)) k = i;
            fprintf(f, "%s %g %d\n", name, proof, k); fclose(f); }
}
static void audition(Stack *all, int nt, int c, char **v) {
    for (int t = 0; t < nt; t++) for (int l = 0; l < all[0].n; l++) all[t].lv[l].c.quick = 1;
    int N = optf(c, v, "n", 48), only = optf(c, v, "at", -1), L = all[0].n;
    for (int l = 0; l < L; l++) {
        if (only >= 0 && l != only) continue;
        Level *q = &all[0].lv[l]; int R = q->nr, was = q->first, best = was; float hands_off = 1e9f, proof = hands_off, bs, up, s, *E = malloc(4 * N), *F = malloc(4 * N);
        bs = lives(all, l, was, hands_off, N, c, v, &up, E, NULL); printf("audition %s %-14s score %.3f  life %.2f  (incumbent)\n", q->name, q->r[was]->name, bs, up);
        for (int i = 0; i < R; i++) if (i != was) { s = lives(all, l, i, hands_off, N, c, v, &up, F, E); printf("audition %s %-14s score %.3f  life %.2f\n", q->name, q->r[i]->name, s, up); if (s > bs && better(F, E, N)) { bs = s; best = i; memcpy(E, F, 4 * N); } }
        for (int t = 0; t < nt; t++) all[t].lv[l].first = best;
        static const float try[3] = { 0.5f, 2, 8 };
        for (int i = 0; i < 3 && R > 2; i++) { s = lives(all, l, -1, try[i], N, c, v, &up, F, E); printf("audition %s arbiter@%-6.1f score %.3f  life %.2f\n", q->name, try[i], s, up); if (s > bs && better(F, E, N)) { bs = s; proof = try[i]; memcpy(E, F, 4 * N); } }
        for (int t = 0; t < nt; t++) all[t].lv[l].c.proof = proof;
        crown(q, best, proof); free(E); free(F);
        printf("incumbent at %s: %s, arbiter %s, score %.3f\n", q->name, q->r[best]->name, proof < 1e8 ? "on" : "off", bs); fflush(stdout);
    }
    /* Levels tuned one at a time can get stuck as a team: a walker that ignores orders and a boss who gives none.
     * So whole teams audition too, a random pick at each level, and a winner has to win again on fresh lives. */
    int T = optf(c, v, "teams", only >= 0 ? 0 : 24); float *E = malloc(4 * N), *F = malloc(4 * N), up, bs = 0; Rng r = { (uint64_t)optf(c, v, "teamseed", 1) * 77 + time(NULL) }; char sd[32], *w[64]; int cw = 0; for (int i = 0; i < c && i < 60; i++) w[cw++] = v[i];
    if (T) bs = lives(all, -1, 0, 0, N, c, v, &up, E, NULL);
    for (int t = 0; t < T; t++) {
        int was[12], pick[12], diff = 0; float pr[12];
        for (int l = 0; l < L; l++) { Level *q = &all[0].lv[l]; was[l] = q->first; pr[l] = q->c.proof; pick[l] = rng_f(&r) < 0.4f ? q->first : boss(q, &r); diff += pick[l] != was[l]; }
        if (diff < 2) { t -= rng_f(&r) < 0.9f; continue; }
        for (int i = 0; i < nt; i++) for (int l = 0; l < L; l++) if (pick[l] != was[l]) { all[i].lv[l].first = pick[l]; all[i].lv[l].c.proof = 1e9f; }
        float s = lives(all, -1, 0, 0, N, c, v, &up, F, E); int win = s > bs && better(F, E, N);
        if (win) {
            float *G = malloc(4 * N), *H = malloc(4 * N), a, b; snprintf(sd, sizeof sd, "%ld", 5000 + (long)(rng_u64(&r) % 100000)); w[cw] = "-seed"; w[cw + 1] = sd; a = lives(all, -1, 0, 0, N, cw + 2, w, &up, G, NULL);
            for (int i = 0; i < nt; i++) for (int l = 0; l < L; l++) { all[i].lv[l].first = was[l]; all[i].lv[l].c.proof = pr[l]; }
            b = lives(all, -1, 0, 0, N, cw + 2, w, &up, H, NULL); win = better(G, H, N); free(G); free(H);
            printf("team"); for (int l = 0; l < L; l++) printf(" %s", all[0].lv[l].r[pick[l]]->name); printf("  score %.3f against %.3f, again on fresh lives %.3f against %.3f: %s\n", s, bs, a, b, win ? "takes over" : "luck"); fflush(stdout);
        }
        for (int i = 0; i < nt; i++) for (int l = 0; l < L; l++) if (pick[l] != was[l]) { all[i].lv[l].first = win ? pick[l] : was[l]; all[i].lv[l].c.proof = win ? 1e9f : pr[l]; }
        if (win) { bs = s; memcpy(E, F, 4 * N); }
    }
    if (T) { printf("incumbent team:"); for (int l = 0; l < L; l++) { printf(" %s", all[0].lv[l].r[all[0].lv[l].first]->name); crown(&all[0].lv[l], all[0].lv[l].first, all[0].lv[l].c.proof); } printf("  score %.3f\n", bs); }
}

/* A mind writes the shape of a reflex, the loop finds the numbers: a small evolution strategy over the constants of one
 * .mind file, scored on the same lives an audition uses, fresh ones every generation. The result is a new .mind file. */
static void tune(Stack *all, int nt, int c, char **v) {
    int l = optf(c, v, "at", 0), G = optf(c, v, "gens", 30), P = optf(c, v, "pop", 12), N = optf(c, v, "n", 40), at = -1; const char *who = opt(c, v, "who", ""), *as = opt(c, v, "as", "tuned"); Level *q = &all[0].lv[l];
    for (int t = 0; t < nt; t++) for (int i = 0; i < all[0].n; i++) all[t].lv[i].c.quick = 1;
    for (int i = 1; i < q->nr; i++) if (q->r[i]->mind && !strcmp(q->r[i]->name, who)) at = i;
    if (at < 0) { fprintf(stderr, "no mind reflex called %s at level %d\n", who, l); return; }
    int R = q->r[at]->nrule, D = 2 * R; double m[2 * HH_RULES], sd[2 * HH_RULES], m0[2 * HH_RULES], ps[2 * HH_RULES] = {0}; Rng r = { (uint64_t)optf(c, v, "rng", 1) * 9973 };
    for (int i = 0; i < R; i++) { m[2 * i] = q->r[at]->rule[i].c; m[2 * i + 1] = q->r[at]->rule[i].c0; } double sig = optf(c, v, "sig", 0.3f);
    for (int i = 0; i < D; i++) { m0[i] = m[i]; sd[i] = fmax(fabs(m[i]), l ? 0.25 : 0.05); }
#define PUT(z) for (int t = 0; t < nt; t++) for (int i = 0; i < R; i++) { all[t].lv[l].r[at]->rule[i].c = (z)[2 * i]; all[t].lv[l].r[at]->rule[i].c0 = (z)[2 * i + 1]; }
    int mu = P / 2; double w[64], W = 0, W2 = 0; for (int i = 0; i < mu; i++) W += w[i] = log(mu + 0.5) - log(i + 1); for (int i = 0; i < mu; i++) { w[i] /= W; W2 += w[i] * w[i]; }
    double mueff = 1 / W2, cs = (mueff + 2) / (D + mueff + 5), cc = fmin(0.5, (D + 2) / 3.0 * 2 / ((D + 1.3) * (D + 1.3) + mueff) * mueff / 2), damp = 1 + cs, chi = sqrt(D) * (1 - 1.0 / (4 * D)); float up, *E = malloc(4 * N * 8), *F = malloc(4 * N * 8);
    char sdt[32], *a[64]; int ca = 0; for (int i = 0; i < c && i < 60; i++) a[ca++] = v[i]; a[ca++] = "-seed"; a[ca++] = sdt;
    for (int g = 0; g < G; g++) {
        static double Z[64][2 * HH_RULES]; double X[2 * HH_RULES]; float S[64]; int o[64]; snprintf(sdt, sizeof sdt, "%d", 20000 + g);
        for (int p = 0; p < P; p++) { for (int i = 0; i < D; i++) { Z[p][i] = p & 1 ? -Z[p - 1][i] : rng_n(&r); X[i] = m[i] + sig * sd[i] * Z[p][i]; } PUT(X); S[p] = lives(all, l, at, 1e9f, N, ca, a, &up, F, NULL); o[p] = p; }
        for (int i = 0; i < P; i++) for (int j = i + 1; j < P; j++) if (S[o[j]] > S[o[i]]) { int t = o[i]; o[i] = o[j]; o[j] = t; }
        double n = 0; for (int i = 0; i < D; i++) { double z = 0, z2 = 0; for (int k = 0; k < mu; k++) { z += w[k] * Z[o[k]][i]; z2 += w[k] * Z[o[k]][i] * Z[o[k]][i]; } m[i] += sig * sd[i] * z; ps[i] = (1 - cs) * ps[i] + sqrt(cs * (2 - cs) * mueff) * z; n += ps[i] * ps[i]; sd[i] *= sqrt(1 - cc + cc * z2); }
        sig *= exp(fmin(1, cs / damp * (sqrt(n) / chi - 1))); double av = 0; for (int p = 0; p < P; p++) av += S[p] / P;
        if (g % 5 == 0 || g == G - 1) { printf("generation %d  mean %.3f  best %.3f  step %.3f\n", g, av, S[o[0]], sig); fflush(stdout); }
    }
    snprintf(sdt, sizeof sdt, "%d", 777); PUT(m0); float b = lives(all, l, at, 1e9f, 4 * N, ca, a, &up, E, NULL); PUT(m); float e = lives(all, l, at, 1e9f, 4 * N, ca, a, &up, F, NULL);
    printf("%s at %s: %.3f before, %.3f after\n", who, q->name, b, e);
    char p[700]; snprintf(p, sizeof p, "%s/%s.mind", q->dir, as); FILE *f = fopen(p, "w"); if (!f) return; const World *B = q->below; fprintf(f, "onto %s\n", q->r[q->r[at]->onto]->name);
    for (int i = 0; i < R; i++) { const Rule *z = &q->r[at]->rule[i]; fprintf(f, "%s += %.4f * %s + %.4f", B->aname[z->out], m[2 * i], B->xname[z->in], m[2 * i + 1]); if (z->gate >= 0) fprintf(f, " if %s %c %.4f", B->xname[z->gate], z->sign < 0 ? '<' : '>', z->t); fprintf(f, "\n"); }
    fclose(f);
}

static void report(Stack *all, int nt) {
    if (all[0].lv[0].wire) for (int t = 0; t < nt; t++) { Level *q = &all[t].lv[0]; printf("thread %d believes its actions arrive as:", t); for (int j = 0; j < q->below->na; j++) { float o, h = level_wire(q, j, &o); if (h != 1 || o) printf(" %s*%.2f%+.2f", q->below->aname[j], h, o); } printf("\n"); }
    for (int l = all[0].n - 1; l >= 0; l--) {
        long tk = 0, ms = 0, wk = 0, sw = 0, ct = 0; double ns = 0, mx = 0, said = 0, did = 0; int R = all[0].lv[l].nr; long dr[HH_MAXR] = {0};
        for (int t = 0; t < nt; t++) { Level *q = &all[t].lv[l]; tk += q->ticks; ms += q->misses; wk += q->wakes; sw += q->switches; ct += q->cuts; ns += q->ns_think; said += q->said; did += q->did; if (q->ns_max > mx) mx = q->ns_max; for (int i = 0; i < R; i++) dr[i] += q->drove[i]; }
        if (!tk) continue;
        Level *q = &all[0].lv[l];
        printf("%-6s tick %7.3f s  think %6.1f us  missed %.1f%%  switches %.1f%%  cut short %.1f%%  wakes %ld  V promised %+.3f got %+.3f ", q->name, all[0].tick[l], ns / tk / 1e3, 100.0 * ms / tk, 100.0 * sw / tk, 100.0 * ct / tk, wk, said / tk, did / tk);
        int shown = 0; for (int i = 0; i < R && shown < 8; i++) if (dr[i] * 50 > tk) { printf(" %s:%.0f%%(t%.2f)", q->r[i]->name, 100.0 * dr[i] / tk, q->trust[i]); shown++; }
        printf("\n");
        for (int i = 1; i < R; i++) if (q->r[i]->cell) for (int t = 0; t < nt; t++) if (all[t].lv[l].drove[i]) { printf("       %s in C, thread %d: ", q->r[i]->name, t); cell_say(all[t].lv[l].r[i]->cell, stdout); }
    }
}

static void run(Stack *s, int c, char **v) {
    float secs = optf(c, v, "secs", 5), j = optf(c, v, "j", 0), th = optf(c, v, "dir", 0) * 0.0174533f, at = optf(c, v, "at", 1), every = optf(c, v, "every", 0.25f); uint64_t seed = optf(c, v, "seed", 1);
    const char *tr = opt(c, v, "trace", NULL); FILE *f = tr ? fopen(tr, "wb") : NULL; Level *top = &s->lv[s->n - 1]; Body *b = s->b; float next = 0; int pushed = 0;
    int full = optf(c, v, "full", 0), nv = b->w.nv; stack_reset(s, seed, optf(c, v, "noise", 0.5f)); b->film = f; b->frame = 0; { float g = optf(c, v, "goal", 0), t = optf(c, v, "goaldir", 0) * 0.0174533f; if (g > 0) set_goal(s, g * cosf(t), g * sinf(t), 0); }
    while (b->time < secs && !b->w.dead(&b->w)) {
        if (!pushed) { float J_[2] = { j * cosf(th), j * sinf(th) }; b->pat = at; b->pjx = J_[0]; b->pjy = J_[1]; pushed = 1; }
        top->up.step(&top->up, s->root);
        if (b->time >= next) {
            next = b->time + every; printf("%6.3f V %8.3f ", b->time, V_of(s->root, top->x, nv));
            int m = full ? nv : nv < 11 ? nv : 11; for (int i = 0; i < m; i++) printf(" %s %.2f", b->w.xname[i], top->x[i]);
            for (int l = 0; l < s->n; l++) printf(" | %s", s->lv[l].r[s->lv[l].driver]->name);
            printf("\n");
        }
    }
    if (f && b->w.dead(&b->w)) { float t = b->time, a[HH_MAXA] = {0}; while (b->time < t + 0.8f) b->w.step(&b->w, a); }
    printf("%s at %.2f s\n", b->w.dead(&b->w) ? "DOWN" : "UP", b->time); if (f) fclose(f);
}

/* One long life with minds attached. A level that wakes leaves a letter in DIR/out; a reflex dropped in
 * DIR/in/LEVEL/NAME.rule is tested on the saved window and joins between ticks. Nothing here waits. */
static void mind(Stack *s, int c, char **v) {
    const char *dir = opt(c, v, "dir", "/tmp/hhmind"); float secs = optf(c, v, "secs", 60), speed = optf(c, v, "speed", 1), jmax = optf(c, v, "j", 15); int L = s->n, letters = optf(c, v, "letters", 8), sent = 0, falls = 0; uint64_t seed = optf(c, v, "seed", 1);
    char p[700]; Rng r = { seed }; Body *b = s->b; Level *top = &s->lv[L - 1]; double life = 0, wall0 = omp_get_wtime(); float look = 0, next = 1.5f; long seen[12] = {0};
    char done[64][300]; int nd = 0;
    snprintf(p, sizeof p, "mkdir -p %s/out", dir); if (system(p)) return; for (int l = 0; l < L; l++) { snprintf(p, sizeof p, "mkdir -p %s/in/%s", dir, s->lv[l].name); if (system(p)) return; }
    stack_reset(s, seed, 0.5f);
    while (life + b->time < secs) {
        if (b->time >= next) { float th = 6.2831853f * rng_f(&r), j = jmax * (0.5f + 0.5f * rng_f(&r)); b->push(b, j * cosf(th), j * sinf(th), 0.1f); next = b->time + 3; }
        top->up.step(&top->up, s->root); float t = life + b->time;
        for (int l = 0; l < L; l++) if (s->lv[l].wake_flag) {
            s->lv[l].wake_flag = 0; seen[l]++;
            if (sent < letters && seen[l] <= 1 + letters / L) {
                snprintf(p, sizeof p, "%s/out/%03d-%s.md", dir, sent++, s->lv[l].name); FILE *f = fopen(p, "w"); if (f) { level_letter(&s->lv[l], s->tick[l], f); fclose(f); printf("%8.2f s  %s wakes its mind: %s -> %s\n", t, s->lv[l].name, s->lv[l].wake_why, p); fflush(stdout); }
            }
        }
        if (b->w.dead(&b->w)) { falls++; life += b->time; printf("%8.2f s  fell after %.1f s\n", life, b->time); fflush(stdout); stack_reset(s, rng_u64(&r), 0.5f); next = 1.5f; look = 0; }
        if (b->time >= look) {
            look = b->time + 0.5f;
            for (int l = 0; l < L; l++) {
                snprintf(p, sizeof p, "ls %s/in/%s/*.rule 2>/dev/null", dir, s->lv[l].name); FILE *f = popen(p, "r"); char q[300];
                while (f && fgets(q, sizeof q, f)) {
                    q[strcspn(q, "\n")] = 0; int old = 0; for (int i = 0; i < nd; i++) old |= !strcmp(done[i], q);
                    if (old || nd == 64) continue;
                    snprintf(done[nd++], 300, "%s", q); char why[200]; int ok = level_admit(&s->lv[l], q, why, sizeof why);
                    printf("%8.2f s  %s %s %s: %s\n", t, s->lv[l].name, ok ? "takes in" : "turns away", q, why); fflush(stdout);
                }
                if (f) pclose(f);
            }
            while (speed > 0 && omp_get_wtime() - wall0 < (life + b->time) / speed) { struct timespec z = { 0, 2000000 }; nanosleep(&z, NULL); }
        }
    }
    printf("lived %.0f s, fell %d times\n", secs, falls);
}

#include "tour.h"

int main(int c, char **v) {
    if (c < 3) { fprintf(stderr, "usage: hh LADDER collect|push|run|names [-depth N] [-n ..] [with KEY VALUE ...]\n"); return 2; }
    int nt = omp_get_max_threads(), depth = optf(c, v, "depth", 0), wi = c; for (int i = 3; i < c; i++) if (!strcmp(v[i], "with")) wi = i;
    Stack *all = calloc(nt, sizeof *all); for (int i = 0; i < nt; i++) stack_open(&all[i], v[1], depth, v + wi + 1, wi < c ? c - wi - 1 : 0);
    { char h[256]; snprintf(h, sizeof h, "%s", opt(c, v, "hurt", "")); World *w = &all[0].b->w;     /* -hurt l_knee=-1,r_knee=0.5 -hurtat 2: this joint now does that much of what it is told */
      for (char *t = strtok(h, ","); t; t = strtok(NULL, ",")) { char *e = strchr(t, '='); if (!e) continue; *e = 0; int hit = 0; for (int j = 0; j < w->na && j < 16; j++) if (!strcmp(w->aname[j], t)) { hit = 1; for (int i = 0; i < nt; i++) all[i].b->hurt[j] = atof(e + 1) - 1; } if (!hit) { fprintf(stderr, "no action %s\n", t); return 2; } }
      for (int i = 0; i < nt; i++) all[i].b->hurtat = optf(c, v, "hurtat", 0); }
    if (!strcmp(v[2], "collect")) collect(all, c, v);
    else if (!strcmp(v[2], "live")) live(all, c, v);
    else if (!strcmp(v[2], "audition")) { audition(all, nt, c, v); return 0; }
    else if (!strcmp(v[2], "tour")) { tour(v[1], depth, v + wi + 1, wi < c ? c - wi - 1 : 0, c, v); return 0; }
    else if (!strcmp(v[2], "tune")) { tune(all, nt, c, v); return 0; }
    else if (!strcmp(v[2], "mind")) mind(&all[0], c, v);
    else if (!strcmp(v[2], "push")) push(all, c, v);
    else if (!strcmp(v[2], "run")) run(&all[0], c, v);
    else if (!strcmp(v[2], "names")) { World *w = &all[0].b->w; for (int i = 0; i < w->nx; i++) printf("%d %s%s\n", i, w->xname[i], i < w->nv ? " v" : ""); for (int i = 0; i < w->na; i++) printf("a %s\n", w->aname[i]); return 0; }
    else return 2;
    report(all, nt); return 0;
}
