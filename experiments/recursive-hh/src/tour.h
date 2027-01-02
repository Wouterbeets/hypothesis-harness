/* hh LADDER tour: robots that live for as long as you let them, in real time, while minds rewrite their reflexes.
 *
 * Every robot walks from target to target while being shoved, and from -hurtat on with damaged joints. When a bet breaks badly,
 * the blame rule picks one level, and that level's mind gets a letter in BOX/lN/ask_NNN.md. A mind answers whenever it likes with
 * BOX/lN/ans_NNN.rule. Nothing here waits for it: robots run in their own threads, answers audition on shadow robots in another,
 * and a winner is handed to the running ladders between two ticks.
 *   -minds all | top | none     who gets letters
 *   -isolated 1                 a mind sees its own level only: no notes, no words handed down, not who or what drives elsewhere
 *   -prices 1 (with -isolated 1)   parents hand down prices; every level is judged on what it earns at its own parent's prices;
 *                               a level with `skills 1` keeps a library: an answer with a line `skill NAME` adds or replaces one skill
 *   -robots N -minutes M -speed 1 (0 = as fast as it goes) -tour METRES -push N s -box DIR -seed S
 */
#include <pthread.h>
#include <stdatomic.h>
#include <sys/stat.h>
typedef struct { int l; char path[300]; int only; int undo; char skill[24]; int join; } Swap;                /* level, reflex file; only: just that robot (a live bet), undo: back to the reflex before */
typedef struct { float vx[12][HH_MAXX], vv[12][HH_MAXA], vp; double vt; Stack s; int id; int seen, trial[12]; double wall0; pthread_t th; long ticks[12]; float *was[12]; double t0[12]; long f0[12]; float s0[12], *seen_[12]; int nseen[12]; long hist0[12]; double qt; float qs; double *got; long ngot; } Bot;
static int H_on(void);
enum { SKN = 12 };
static struct {
    int R, L, minds, stop, nshadow, hurt_on; float minutes, speed, tour, push, hurtat, asecs, tick[12], wish_cycle; int alives; uint64_t seed; char box[300]; double wall0;
    Bot *bot; Stack *sh; Swap swap[1024]; atomic_int nswap; pthread_mutex_t mu; FILE *log;
    int asked[12], open_[12], woke[12], kind[12][3]; char hist[12][6000]; char inc[12][300]; float *base; int based;
    long won[12], lost[12]; double *sum[12], *cor[12], gs[12][3]; long cnt[12][2]; float wind; int isolated, prices; int nsk; char skn[SKN][24], skf[SKN][300]; float E[12][256]; FILE *vlog; char talk[12][900];     /* evidence per level: what my channels said before a fall, and before no fall */
} T;
/* what counts: targets - 2 falls, or in golf metres the ball came nearer - falls */
static float points(const Body *b) { return b->sport ? b->score - b->falls : b->reached - 2.0f * b->falls; }
static double tour_now(void) { return (omp_get_wtime() - T.wall0); }
static void tour_say(const char *lvl, const char *what, const char *more) {       /* the log: minute, level, event, detail */
    fprintf(T.log, "%.2f\t%s\t%s\t%s\n", T.bot[0].s.b->time / 60, lvl, what, more); fflush(T.log);
}
static void tour_hurt(Body *b, float at) { b->hurtat = at; }
static void tour_apply(Bot *o) {
    int n = atomic_load(&T.nswap);
    for (; o->seen < n; o->seen++) {
        Swap *w = &T.swap[o->seen]; if (w->only >= 0 && w->only != o->id) continue;
        Level *q = &o->s.lv[w->l]; int k = -1;
        if (w->join == 2) { level_live_retire(q, w->path); continue; }
        if (w->join == 1) { int keep = q->first; if (level_mind(q, w->path) < 0 && !o->id) { char e[620]; snprintf(e, sizeof e, "%s: %.200s", w->path, hh_err[0] ? hh_err : "no room, or unreadable"); pthread_mutex_lock(&T.mu); tour_say(q->name, "THE ROBOTS REFUSED", e); pthread_mutex_unlock(&T.mu); } q->first = keep; continue; }      /* it competes from the next tick on */
        if (w->undo) { if (o->trial[w->l] >= 0) q->first = o->trial[w->l]; o->trial[w->l] = -1; continue; }
        const char *nm = strrchr(w->path, '/') + 1; for (int i = 0; i < q->nr; i++) if (!strncmp(q->r[i]->name, nm, strlen(q->r[i]->name)) && nm[strlen(q->r[i]->name)] == '.') k = i;
        if (k < 0) k = level_mind(q, w->path);
        if (k < 0) continue;
        if (w->skill[0]) { char d[320]; snprintf(d, sizeof d, "%s.bin", w->path); level_skill_add(q, w->skill, k, d); continue; }
        if (w->only >= 0) o->trial[w->l] = q->first; else o->trial[w->l] = -1;
        q->first = k; q->c.proof = 1e9f;
    }
}
/* every level keeps its own statistics at its own pace: which of my channels, read at the start of a tick, came before a fall? */
static float tour_far(int l) { return fmaxf(1, T.tick[l]); }
#define HIST 14
static void tour_watch(Bot *o) {
    Body *b = o->s.b; int na = b->w.naux;
    if (na) for (int l = 0; l < T.L; l++) {         /* the last ticks of the extra sensors, for the letter */
        Level *q = &o->s.lv[l]; if (q->ticks == o->hist0[l]) continue;
        o->hist0[l] = q->ticks; if (!o->seen_[l]) o->seen_[l] = calloc(HIST * (HH_MAXX + 1), 4); float *z = o->seen_[l] + (o->nseen[l]++ % HIST) * (HH_MAXX + 1); memcpy(z, q->x, 4 * (q->below->nx + na)); z[HH_MAXX] = points(b);
    }
    for (int l = 0; l < T.L; l++) {
        Level *q = &o->s.lv[l]; int nx = q->below->nx + na; if (o->was[l] && b->time - o->t0[l] < tour_far(l)) continue;
        if (!o->was[l]) o->was[l] = calloc(nx, 4);
        else { int fell = b->falls > o->f0[l]; pthread_mutex_lock(&T.mu); T.cnt[l][fell]++; double *z = T.sum[l]; for (int i = 0; i < nx; i++) { double x = o->was[l][i]; z[4 * i + 2 * fell] += x; z[4 * i + 2 * fell + 1] += x * x; } if (na) { double g = points(b) - o->s0[l], *c = T.cor[l]; T.gs[l][0]++; T.gs[l][1] += g; T.gs[l][2] += g * g; for (int i = 0; i < nx; i++) c[i] += o->was[l][i] * g; } pthread_mutex_unlock(&T.mu); }
        o->s0[l] = points(b); memcpy(o->was[l], q->x, 4 * nx); o->t0[l] = b->time; o->f0[l] = b->falls;
    }
}
static void tour_evidence(int l, const Level *q, FILE *f) {
    long n0 = T.cnt[l][0], n1 = T.cnt[l][1]; if (n0 < 10 || n1 < 10) return; int nx = q->below->nx + q->below->naux; char used[2048] = { 0 };
    fprintf(f, "\n## What I have seen from my own channels, all robots so far\nI looked every %.0f s. A fall followed within that time %ld times, no fall %ld times (%.0f%%). Channels that differed most beforehand:\nchannel  mean before a fall  mean before no fall  difference in standard errors\n", tour_far(l), n1, n0, 100.0 * n1 / (n0 + n1));
    for (int k = 0; k < 14; k++) {
        int m = -1; double best = 2.5, bz = 0;
        for (int i = 0; i < nx && i < 2048; i++) { if (used[i]) continue; double *z = T.sum[l] + 4 * i, a = z[0] / n0, b = z[2] / n1, va = z[1] / n0 - a * a, vb = z[3] / n1 - b * b, t = (b - a) / sqrt(va / n0 + vb / n1 + 1e-9); if (fabs(t) > best) best = fabs(t), bz = t, m = i; }
        if (m < 0) break; used[m] = 1; double *z = T.sum[l] + 4 * m; fprintf(f, "%s  %.2f  %.2f  %+.1f\n", q->below->xname[m], z[2] / n1, z[0] / n0, bz);
    }
    int d = 0; for (int i = 0; i < nx && i < 2048; i++) { double *z = T.sum[l] + 4 * i, a = z[1] / n0, b = z[3] / n1; if (a > 0.05 && b > 1.3 * a && d++ < 12) fprintf(f, "%s%s %.1fx", d == 1 ? "Channels that were larger in either direction before a fall (mean square, fall over no fall): " : ", ", q->below->xname[i], b / a); } if (d) fprintf(f, "\n");
}
static void tour_sensors(Bot *o, int l, const Level *q, FILE *f) {
    const World *w = q->below; int nx = w->nx, na = w->naux; if (!na) return; static const int pick[] = { 0, 6, 7, 5, 3, 4, 21, 13, 14, 15, 16, 10, 11 }; int np = sizeof pick / sizeof *pick;
    if (o->seen_[l]) {
        fprintf(f, "\n## The game over my last ticks, oldest first\ngoal_x goal_y "); for (int k = 0; k < np; k++) fprintf(f, "%s ", w->xname[nx + pick[k]]); fprintf(f, "vel_x vel_y | points so far\n");
        int n = o->nseen[l] < HIST ? o->nseen[l] : HIST; for (int t = n; t > 0; t--) { float *z = o->seen_[l] + ((o->nseen[l] - t) % HIST) * (HH_MAXX + 1); fprintf(f, "%.2f %.2f ", z[17], z[18]); for (int k = 0; k < np; k++) fprintf(f, "%.2f ", z[nx + pick[k]]); fprintf(f, "%.2f %.2f | %.2f\n", z[5], z[6], z[HH_MAXX]); }
    }
    double n = T.gs[l][0]; if (n < 60) return; double gm = T.gs[l][1] / n, gv = T.gs[l][2] / n - gm * gm; char used[HH_MAXX] = { 0 };
    fprintf(f, "\n## What came before winning or losing points, all robots so far\nIn a window of %.0f s I made %.2f points on average. Correlation of my channels at its start with the points made in it:\n", tour_far(l), gm);
    for (int k = 0; k < 12; k++) { int m = -1; double best = 3 / sqrt(n), bz = 0; for (int i = 0; i < nx + na; i++) { if (used[i]) continue; double *z = T.sum[l] + 4 * i, a = (z[0] + z[2]) / n, v = (z[1] + z[3]) / n - a * a, c = (T.cor[l][i] / n - a * gm) / sqrt(v * gv + 1e-12); if (v > 1e-6 && fabs(c) > best) best = fabs(c), bz = c, m = i; } if (m < 0) break; used[m] = 1; fprintf(f, "%s %+.2f\n", w->xname[m], bz); }
}
static void tour_letter(Bot *o, Level *q, const char *why) {
    int l = q->depth; Level *to = q; if (T.minds == 1) { l = T.L - 1; to = &o->s.lv[l]; }
    pthread_mutex_lock(&T.mu); if (!strstr(why, "nothing broke") && !strstr(why, "the game")) T.woke[q->depth]++, T.kind[q->depth][strstr(why, "wrong") ? 0 : strstr(why, "reach") ? 1 : 2]++;
    if (T.minds && !T.open_[l]) {
        T.open_[l] = 1; char p[400], tmp[400], more[300]; snprintf(p, sizeof p, "%s/%s/ask_%03d.md", T.box, to->name, T.asked[l]); snprintf(tmp, sizeof tmp, "%s.tmp", p); FILE *f = fopen(tmp, "w");
        if (f) {
            if (to != q) snprintf(to->wake_why, sizeof to->wake_why, "%s", why);
            if (to != q) fprintf(f, "(blamed: level %s. You are the only mind of this robot, at the top.)\n", q->name);
            level_letter(to, T.tick[l], f); long re = 0, fa = 0; double t = 0; for (int i = 0; i < T.R; i++) { Body *b = T.bot[i].s.b; re += b->reached; fa += b->falls; t += b->time / 60; }
            tour_sensors(o, l, to, f); tour_evidence(l, to, f);
            fprintf(f, "\n## How the robots are doing\nminute %.1f, robot %d of %d. All robots so far: %.2f %s and %.2f falls per minute. This robot: %ld targets, %ld falls.\n", o->s.b->time / 60, o->id, T.R, re / t, o->s.b->sport ? "holes" : "targets", fa / t, o->s.b->reached, o->s.b->falls);
            if (o->s.b->sport) { double sc = 0, em = 0; for (int i = 0; i < T.R; i++) sc += points(T.bot[i].s.b), em += T.bot[i].s.b->empties; fprintf(f, "Points per minute, all robots: %.2f. Empty batteries so far: %.0f in all.\n", sc / t, em); }
            int d = 0; Level *z = &o->s.lv[0]; for (int j = 0; j < z->below->na; j++) { float of, h = level_wire(z, j, &of); if (h != 1 || of) fprintf(f, "%s %s*%.2f%+.2f", d++ ? "" : "The bottom level has noticed that some actions arrive changed:", z->below->aname[j], h, of); } if (d) fprintf(f, "\n");
            if (!T.isolated) fprintf(f, "\n## Who drives at each level now\n"); for (int i = T.L - 1; i >= 0; i--) if (!T.isolated) fprintf(f, "%s (tick %.2f s): %s\n", o->s.lv[i].name, T.tick[i], o->s.lv[i].r[o->s.lv[i].first]->name);
            if (T.prices) {
                fprintf(f, "\n## What I earn from\nMy parent pays me now: 1 for a metre the ball comes nearer to its hole, %.2f for a full battery's worth of charge, %.2f for a hole sunk, %.2f for each metre I come nearer to the ball. A fall always costs 1.\n", to->price[3], to->price[2], to->price[1]);
                if (l > 1) { const Level *z = to->child; fprintf(f, "I pay the level below now: price.battery %.2f, price.hole %.2f, price.near %.2f\n", z->price[3], z->price[2], z->price[1]); }
                if (to->c.skills) { fprintf(f, "\n## My library of skills (name, share of the time it was chosen, how unbiased its forecasts are; this robot)\n"); level_skills_say(to, f);
                    for (int i = 0; i < T.nsk; i++) { fprintf(f, "\n### skill %s\n", T.skn[i]); FILE *g = fopen(T.skf[i], "r"); char b[400]; while (g && fgets(b, sizeof b, g)) if (b[0] != '#' && strncmp(b, "skill ", 6)) fputs(b, f); if (g) fclose(g); } }
            }
            for (int i = 0; i < T.L; i++) if (!to->c.skills && T.inc[i][0] && (i == l || !T.isolated)) { fprintf(f, "\n## The rules driving at %s%s\n", o->s.lv[i].name, i == l ? " (yours)" : ""); FILE *g = fopen(T.inc[i], "r"); char b[400]; int inc = g && strstr(T.inc[i], ".c") && !strstr(T.inc[i], ".mind"); while (g && fgets(b, sizeof b, g)) if (inc || b[0] != '#') fputs(b, f); if (g) fclose(g); }
            for (int i = 0, d = 0; i < T.L; i++) if (i != l && T.talk[i][0] && !T.isolated) fprintf(f, "%s%s: %s", d++ ? "" : "\n## Notes from the minds at other levels\n", o->s.lv[i].name, T.talk[i]);
            fprintf(f, "\n## Your earlier rewrites\n%s", T.hist[l][0] ? T.hist[l] : "none yet\n"); fclose(f); rename(tmp, p);
            snprintf(more, sizeof more, "%s | robot %d", why, o->id); tour_say(q->name, to == q ? "wakes" : "blamed, top wakes", more);
        }
    }
    pthread_mutex_unlock(&T.mu);
}
/* -vlog 1: did the goal each level was given say the same as the score? Every 5 s: how far each level came by the goal it had at the start, and the points made */
static void tour_vlog(Bot *o) {
    Body *b = o->s.b; if (b->time - o->vt < 5) return;
    if (o->vt > 0) { pthread_mutex_lock(&T.mu); fprintf(T.vlog, "%d\t%.2f", o->id, points(b) - o->vp); for (int l = 0; l < T.L; l++) { int nv = o->s.lv[l].up.nv; fprintf(T.vlog, "\t%.3f", V_of(o->vv[l], o->s.lv[l].x, nv) - V_of(o->vv[l], o->vx[l], nv)); } fprintf(T.vlog, "\n"); pthread_mutex_unlock(&T.mu); }
    for (int l = 0; l < T.L; l++) memcpy(o->vx[l], o->s.lv[l].x, sizeof o->vx[l]), memcpy(o->vv[l], o->s.lv[l].Vin, sizeof o->vv[l]);
    o->vp = points(b); o->vt = b->time;
}
static void home_hook(Bot *o); static void home_blamed(Level *q); static int home_on(void);
static void tour_hook(Body *b) {
    if (home_on()) { Bot *o = b->hookarg; tour_apply(o); home_hook(o); for (int l = 0; l < T.L; l++) if (o->s.lv[l].wake_flag) o->s.lv[l].wake_flag = 0, home_blamed(&o->s.lv[l]); goto pace; }
    Bot *o = b->hookarg; if (T.vlog) tour_vlog(o); tour_apply(o); if (T.minds) tour_watch(o);
    for (int l = 0; l < T.L; l++) if (o->s.lv[l].wake_flag) { o->s.lv[l].wake_flag = 0; tour_letter(o, &o->s.lv[l], o->s.lv[l].wake_why); }
    for (int l = 0; l < T.L; l++) if (T.tick[l] > 4 && o->s.lv[l].ticks != o->ticks[l]) { o->ticks[l] = o->s.lv[l].ticks; if (!T.open_[T.minds == 1 ? T.L - 1 : l] && T.minds && (T.minds == 2 || l == T.L - 1)) tour_letter(o, &o->s.lv[l], "nothing broke, a tick of mine is over: a slow level may place a new bet"); }
    if (b->sport && T.minds && b->time - o->qt > 20) {      /* the bets of the body may all hold while the game is lost: then whoever is idle is asked, fastest level first */
        float g = points(b) - o->qs; o->qt = b->time; o->qs = points(b); char why[128];
        if (g < 1) for (int l = 0; l < T.L; l++) if (!T.open_[T.minds == 1 ? T.L - 1 : l]) { snprintf(why, sizeof why, "the body did as it was told, but the game went badly: %+.1f points in 20 s", g); tour_letter(o, &o->s.lv[l], why); break; }
    }
    pace:
    if (T.speed > 0) { double ahead = b->time / T.speed - (tour_now()); if (ahead > 0.02) { struct timespec z = { (time_t)ahead, (long)((ahead - (time_t)ahead) * 1e9) }; nanosleep(&z, NULL); } }
}
static void tour_start(Stack *s, uint64_t seed, float hurtat) {
    Rng r = { seed }; rng_u64(&r); Body *b = s->b; stack_reset(s, rng_u64(&r), 0.3f); b->tour = T.tour; b->trng.s = rng_u64(&r); b->rain = T.push; b->rat = 2 + 2 * rng_f(&r); b->rmin = 3; b->rspan = 4; b->rrng.s = rng_u64(&r); tour_hurt(b, hurtat);
    for (int l = 0; l < s->n; l++) s->lv[l].rng.s = rng_u64(&r);
    for (int l = 0; l < s->n; l++) s->lv[l].income = 0;
    set_goal(s, 0.1f, 0, 0);
}
static void tour_set_wish(Stack *s, int phase) {
    const World *bw = &s->b->w; int nv = bw->nv, na = bw->naux;
    memset(s->root, 0, sizeof s->root);
    auto void put(const char *nm, float g, float wt) {
        for (int i = 0; i < nv; i++) if (!strcmp(bw->xname[i], nm)) { s->root[i] = g; s->root[nv + i] = wt; return; }
        for (int i = 0; i < na; i++) if (!strcmp(bw->xname[bw->nx + i], nm)) { s->root[NVA(nv) + i] = g; s->root[NVA(nv) + na + i] = wt; return; }
    }
    put("down", 0, 1.0f);
    int k = phase % 4;
    if (k == 0 || k == 3) {       /* Golf */
        put("aim_d", 0, 0.5f); put("holes", 50, 3.2f); put("charge", 1.0f, 4.5f); put("ball_d", 0, 0.15f);
    } else if (k == 1) {          /* Dock & Charge */
        put("pad_d", 0, 4.0f); put("charge", 1.0f, 6.0f); put("ball_v", 0, 0.5f);
    } else {                      /* Cruise Forward */
        put("vel_x", 1.0f, 3.0f); put("vel_y", 0, 1.5f); put("spin_z", 0, 1.0f); put("charge", 1.0f, 2.0f);
    }
}
static void tour_go(Stack *s, float until) {
    Level *top = &s->lv[s->n - 1]; Body *b = s->b; int last_phase = -1;
    while (b->time < until && !T.stop) {
        if (T.wish_cycle > 0) {
            int ph = (int)(b->time / T.wish_cycle);
            if (ph != last_phase) { last_phase = ph; tour_set_wish(s, ph); }
        }
        if (b->w.dead(&b->w)) { b->revive(b); level_look(top); }
        top->up.step(&top->up, s->root);
    }
}
static void *tour_bot(void *p) { Bot *o = p; tour_go(&o->s, T.minutes * 60); return NULL; }
/* one short tour per seed on the shadow robots; score = targets - 2 falls, per minute */
static double tour_income(const Stack *s, int l) { return s->lv[l ? l : 1].income - s->b->falls; }       /* the motor level shares the purse of the level it serves */
static void tour_shadow(int l, int pick, int from, int n, float *out) {
    float now = T.bot[0].s.b->time; int hurt = now > T.hurtat;
#pragma omp parallel for schedule(dynamic) num_threads(T.nshadow)
    for (int e = 0; e < n; e++) {
        Stack *s = &T.sh[omp_get_thread_num()]; int was = 0; if (l >= 0) { was = s->lv[l].first; s->lv[l].first = pick; }
        s->b->hook = NULL; tour_start(s, T.seed * 7919 + 1000 + from + e, hurt ? 0.02f : 1e9f);
        if (hurt) level_wire_copy(&s->lv[0], &T.bot[e % T.R].s.lv[0]);    /* what a real robot has learned about its broken joints comes along: test the life it lives now */
        /* a slow top level must not run past the end of a short tour */
        Level *top = &s->lv[s->n - 1]; int rr[12]; for (int i = 0; i < s->n; i++) rr[i] = s->lv[i].c.ratio;
        while (s->b->time < T.asecs) { if (s->b->w.dead(&s->b->w)) { s->b->revive(s->b); level_look(top); } top->up.step(&top->up, s->root); }
        for (int i = 0; i < s->n; i++) s->lv[i].c.ratio = rr[i];
        if (T.prices) { for (int i = 0; i < T.L; i++) if (l < 0) T.E[i][from + e] = tour_income(s, i) * 60 / s->b->time; else if (i == l) out[e] = tour_income(s, i) * 60 / s->b->time; } else out[e] = points(s->b) * 60 / s->b->time; if (l >= 0) s->lv[l].first = was;
    }
}
/* a line starting with #! in an answer is a word to the other levels' minds */
static void tour_talk(int l, const char *path) {
    FILE *f = fopen(path, "r"); char b[400], z[900] = ""; if (!f) return; while (fgets(b, sizeof b, f)) if (((b[0] == '#' && b[1] == '!') || !strncmp(b, "//!", 3)) && strlen(z) + strlen(b) + 1 < sizeof z) strcat(z, b + (b[0] == '#' ? 2 : 3));
    fclose(f); if (z[0]) { pthread_mutex_lock(&T.mu); memcpy(T.talk[l], z, sizeof z); pthread_mutex_unlock(&T.mu); }
}
static float tour_gain(const float *a, const float *b, int n, float *se) { double m = 0, q = 0; for (int i = 0; i < n; i++) { double d = b[i] - a[i]; m += d; q += d * d; } m /= n; *se = sqrt(fmax(1e-9, q / n - m * m) / n); return m; }
static void tour_note(int l, const char *t) { size_t n = strlen(T.hist[l]), k = strlen(t); if (n + k + 2 > sizeof T.hist[l]) { char *c = strchr(T.hist[l] + k + 2, '\n'); memmove(T.hist[l], c + 1, strlen(c + 1) + 1); } strcat(T.hist[l], t); }
/* a new skill first gets a youth on the shadow robots: random turns at the wheel, to learn what it brings. The libraries before it are kept aside */
static Skills *tour_youth(int l, int k, const char *name, const char *data) {
    Skills *old = calloc(T.nshadow, sizeof *old); int at = 0;
    for (int i = 0; i < T.nshadow; i++) { Level *z = &T.sh[i].lv[l]; if (!z->skills) sk_open(z); old[i] = *(Skills *)z->skills; at = level_skill_add(z, name, k, NULL); if (at < 0) { free(old); return NULL; } ((Skills *)z->skills)->fresh = at; z->c.skills = 2; z->c.calib = 3; }
    static float junk[256], keep[12][256]; memcpy(keep, T.E, sizeof keep); tour_shadow(l, 0, 4000 + 20 * T.asked[l], 16, junk); memcpy(T.E, keep, sizeof keep);
    Skills *a = T.sh[0].lv[l].skills;
    for (int s = 0; s < a->n; s++) if (s == at || old[0].A[s][0][0] < 50) for (int i = 1; i < T.nshadow; i++) { Skills *b = T.sh[i].lv[l].skills; for (int j = 0; j < SKF; j++) { for (int q = 0; q < SKF; q++) a->A[s][j][q] += b->A[s][j][q]; for (int o = 0; o < SKO; o++) a->b[s][o][j] += b->b[s][o][j]; } }
    for (int i = 0; i < T.nshadow; i++) {
        Level *z = &T.sh[i].lv[l]; Skills *b = z->skills; z->c.skills = 1; b->fresh = -1;
        for (int s = 0; s < a->n; s++) { if (s == at || old[0].A[s][0][0] < 50) memcpy(b->A[s], a->A[s], sizeof a->A[s]), memcpy(b->b[s], a->b[s], sizeof a->b[s]); else memcpy(b->A[s], old[0].A[s], sizeof a->A[s]), memcpy(b->b[s], old[0].b[s], sizeof a->b[s]); b->e[s] = 0.5f; b->e0[s] = 1; memset(b->bias[s], 0, sizeof b->bias[s]); sk_fit(b, s); }
    }
    char p[330]; snprintf(p, sizeof p, "%s.bin", data); FILE *f = fopen(p, "wb"); if (f) { fwrite(a->A[at], sizeof a->A[at], 1, f); fwrite(a->b[at], sizeof a->b[at], 1, f); fclose(f); }
    return old;
}
static void tour_library(int l, Skills *old) { for (int i = 0; i < T.nshadow; i++) { Skills *z = T.sh[i].lv[l].skills, t = old[i]; old[i] = *z; *z = t; } }      /* swap the library before and after */
static void tour_mail(void) {                                    /* the auditions: one answer at a time, never in anybody's way */
    int N = T.alives; float A[256], B[256]; int base = 0; float hurt_was = -1;
    while (!T.stop) {
        int did = 0;
        for (int l = T.L - 1; l >= 0 && !T.stop; l--) {
            char p[400], t[700], name[64]; struct stat st; if (!T.open_[l]) continue;
            snprintf(p, sizeof p, "%s/%s/ans_%03d.rule", T.box, T.bot[0].s.lv[l].name, T.asked[l]); const char *ext = "mind"; if (stat(p, &st)) { snprintf(p, sizeof p, "%s/%s/ans_%03d.c", T.box, T.bot[0].s.lv[l].name, T.asked[l]); ext = "c"; if (stat(p, &st)) continue; }
            did = 1; snprintf(name, sizeof name, "%s_%03d", T.bot[0].s.lv[l].name, T.asked[l]); { Level *z = &T.bot[0].s.lv[l]; for (int i = 0; i < z->nr; i++) if (!strcmp(z->r[i]->name, name)) { strcat(name, "b"); i = -1; } }      /* never the name of a reflex that is already here */ char q[400]; snprintf(q, sizeof q, "%s/%s/%s.%s", T.box, T.bot[0].s.lv[l].name, name, ext);
            snprintf(t, sizeof t, "cp %s %s", p, q); if (system(t)) continue;
            hh_err[0] = 0; tour_talk(l, q); char skill[24] = ""; Skills *old = NULL;
            int k = -1; hh_skill[0] = 0; for (int i = 0; i < T.nshadow; i++) k = level_mind(&T.sh[i].lv[l], q);
            if (k >= 0 && T.bot[0].s.lv[l].c.skills) {
                snprintf(skill, sizeof skill, "%s", hh_skill[0] ? hh_skill : ""); if (!skill[0]) snprintf(hh_err, sizeof hh_err, "a line `skill NAME` is missing"); else old = tour_youth(l, k, skill, q);
                if (!old) { if (skill[0]) snprintf(hh_err, sizeof hh_err, "the library is full, reuse a name"); for (int i = 0; i < T.nshadow; i++) { Level *z = &T.sh[i].lv[l]; reflex_free(z->r[k]); z->nr--; z->first = 0; } k = -1; }
            }
            if (k < 0) { snprintf(t, sizeof t, "%s: could not be read: %s\n", name, hh_err[0] ? hh_err : "unknown `onto`, or no rules"); }
            else {
                /* from about 5 s up a mind may bet live: the robot that asked runs its answer at once, while the auditions decide for the others */
                int bold = T.tick[l] > 4; if (bold) { int w = atomic_load(&T.nswap); T.swap[w] = (Swap){ .l = l, .only = 0 }; snprintf(T.swap[w].path, 300, "%s", q); atomic_store(&T.nswap, w + 1); }
                float now = T.bot[0].s.b->time > T.hurtat; if (now != hurt_was) base = 0;
                hurt_was = now;
                /* a race: 1/4 of the lives first, then half, then all, dropped as soon as it does not look better; a winner must win again with fresh lives added */
                float se = 0, m = 0, ma = 0, mb = 0; int win = 1, n = 0;
                static const float need[4] = { 0.3f, 0.8f, 1.5f, 2 };
                int novel = old != NULL; for (int s = 0; s < T.nsk; s++) if (!strcmp(T.skn[s], skill)) novel = 0;      /* a new skill only has to do no harm: nobody may be paying for it yet (neutral variation) */
                for (int g = 0; g < (novel ? 2 : 4) && win && !T.stop; g++) {
                    int to = g == 0 ? N / 4 : g == 1 ? N / 2 : g == 2 ? N : 2 * N;
                    if (base < to) { if (old) tour_library(l, old); tour_shadow(-1, 0, base, to - base, A + base); if (old) tour_library(l, old); base = to; }
                    tour_shadow(l, k, n, to - n, B + n); n = to; m = tour_gain(T.prices ? T.E[l] : A, B, n, &se); win = novel ? m > (g ? -0.5f : -1) * se : m > need[g] * se && m > 0.02f;
                }
                for (int i = 0; i < n; i++) ma += (T.prices ? T.E[l][i] : A[i]) / n, mb += B[i] / n;
                snprintf(t, sizeof t, "%s: %s. %s per minute: %.2f, the reflex it wanted to replace %.2f (difference %+.2f, give or take %.2f, %d lives)\n", name, win ? novel ? "KEPT in the library, it does no harm. WON its place" : "WON and now drives" : "lost", T.prices ? "What it earned at my parent's prices" : T.bot[0].s.b->sport ? "Points" : "Targets minus 2 falls", mb, ma, m, se, n);
                if (old && !win) tour_library(l, old);
                free(old);
                if (win && skill[0]) {
                    int s = 0; while (s < T.nsk && strcmp(T.skn[s], skill)) s++; if (s == T.nsk) T.nsk++; snprintf(T.skn[s], 24, "%s", skill); snprintf(T.skf[s], 300, "%s", q);
                    int w = atomic_load(&T.nswap); T.swap[w] = (Swap){ .l = l, .only = -1 }; snprintf(T.swap[w].path, 300, "%s", q); snprintf(T.swap[w].skill, 24, "%s", skill); atomic_store(&T.nswap, w + 1); base = 0; T.won[l]++;
                } else if (win) {
                    for (int i = 0; i < T.nshadow; i++) T.sh[i].lv[l].first = k, T.sh[i].lv[l].c.proof = 1e9f;
                    int w = atomic_load(&T.nswap); T.swap[w] = (Swap){ .l = l, .only = -1 }; snprintf(T.swap[w].path, 300, "%s", q); atomic_store(&T.nswap, w + 1); snprintf(T.inc[l], 300, "%s", q); base = 0; T.won[l]++;
                } else { T.lost[l]++; if (bold) { int w = atomic_load(&T.nswap); T.swap[w] = (Swap){ .l = l, .only = 0, .undo = 1 }; atomic_store(&T.nswap, w + 1); } for (int i = 0; i < T.nshadow; i++) { Level *z = &T.sh[i].lv[l]; if (z->nr == k + 1) { reflex_free(z->r[k]); z->nr--; if (z->c.skills) z->first = ((Skills *)z->skills)->id[0]; } } }
            }
            pthread_mutex_lock(&T.mu); tour_note(l, t); T.asked[l]++; T.open_[l] = 0; pthread_mutex_unlock(&T.mu); t[strcspn(t, "\n")] = 0; tour_say(T.bot[0].s.lv[l].name, strstr(t, "WON") ? "rewrite won" : "rewrite lost", t);
        }
        if (!did) { struct timespec z = { 0, 200000000 }; nanosleep(&z, NULL); }
    }
}
#include <dirent.h>
#include <unistd.h>
#include "self.h"
static int home_on(void) { return H.on; }
static void *tour_mailman(void *p) { (void)p; tour_mail(); return NULL; }
static void tour(const char *ladder, int depth, char **over, int nover, int c, char **v) {
    const char *m = opt(c, v, "minds", "none"); T.minds = !strcmp(m, "all") ? 2 : !strcmp(m, "top") ? 1 : 0; T.R = optf(c, v, "robots", 8); T.minutes = optf(c, v, "minutes", 10); T.speed = optf(c, v, "speed", 1); T.tour = optf(c, v, "tour", 3); T.push = optf(c, v, "push", 25);
    T.hurtat = optf(c, v, "hurtat", 1e9f); T.wind = optf(c, v, "wind", 0); T.isolated = optf(c, v, "isolated", 0); T.prices = optf(c, v, "prices", 0); T.nshadow = optf(c, v, "shadows", 2); T.alives = optf(c, v, "n", 32); if (T.alives > 128) T.alives = 128; T.asecs = optf(c, v, "asecs", 60); T.wish_cycle = optf(c, v, "wish-cycle", 0); T.seed = optf(c, v, "seed", 1); snprintf(T.box, sizeof T.box, "%s", opt(c, v, "box", "/tmp/hhbox")); pthread_mutex_init(&T.mu, NULL);
    T.bot = calloc(T.R, sizeof *T.bot); T.sh = calloc(T.nshadow, sizeof *T.sh); char h[300], p[400];
    for (int i = 0; i < T.R + T.nshadow; i++) {
        Stack *s = i < T.R ? &T.bot[i].s : &T.sh[i - T.R]; stack_open(s, ladder, depth, over, nover); if (i >= T.R) for (int l = 0; l < s->n; l++) s->lv[l].c.quick = 1;
        snprintf(h, sizeof h, "%s", opt(c, v, "hurt", "")); World *w = &s->b->w; char *sv; for (char *t = strtok_r(h, ",", &sv); t; t = strtok_r(NULL, ",", &sv)) { char *e = strchr(t, '='); if (!e) continue; *e = 0; for (int j = 0; j < w->na && j < 16; j++) if (!strcmp(w->aname[j], t)) s->b->hurt[j] = atof(e + 1) - 1; }
        s->b->wind = T.wind; for (int l = 0; l < s->n; l++) s->lv[l].c.deaf = T.isolated && !T.prices;
    }
    T.L = T.bot[0].s.n; snprintf(p, sizeof p, "mkdir -p %s", T.box); if (system(p)) return; snprintf(p, sizeof p, "%s/log.tsv", T.box); T.log = fopen(p, "w"); if (!T.log) { perror(p); return; }
    for (int l = 0; l < T.L; l++) { T.tick[l] = T.bot[0].s.tick[l]; Level *q = &T.bot[0].s.lv[l]; snprintf(p, sizeof p, "mkdir -p %s/%s", T.box, q->name); if (system(p)) return; if (q->r[q->first]->mind) snprintf(T.inc[l], 300, "%s/%s.%s", q->dir, q->r[q->first]->name, q->r[q->first]->cell ? "c" : "mind"); }
    if (T.prices) for (int l = 0; l < T.L; l++) { Level *q = &T.bot[0].s.lv[l]; if (q->c.skills) for (int i = 0; i < q->nr && T.nsk < SKN; i++) if (!strncmp(q->r[i]->name, "sk_", 3)) { snprintf(T.skn[T.nsk], 24, "%.20s", q->r[i]->name + 3); snprintf(T.skf[T.nsk++], 300, "%s/%s.mind", q->dir, q->r[i]->name); } }
    for (int l = 0; l < T.L; l++) T.sum[l] = calloc(4 * HH_MAXX, sizeof(double)), T.cor[l] = calloc(HH_MAXX, sizeof(double));
    const char *tr = opt(c, v, "trace", NULL); if (tr) { T.bot[0].s.b->film = fopen(tr, "wb"); snprintf(p, sizeof p, "%s.aux", tr); T.bot[0].s.b->film2 = fopen(p, "wb"); }   /* robot 0 on film */
    if (optf(c, v, "vlog", 0) > 0) { snprintf(p, sizeof p, "%s/vlog.tsv", T.box); T.vlog = fopen(p, "w"); }
    { const char *hm = opt(c, v, "home", NULL); if (hm) { H.wcool = optf(c, v, "wcool", 60.0f); H.maxwakes = (int)optf(c, v, "maxwakes", 8); home_open(hm, opt(c, v, "mind", "")); } }
    T.wall0 = omp_get_wtime();
    for (int i = 0; i < T.R; i++) { Bot *o = &T.bot[i]; o->id = i; for (int l = 0; l < 12; l++) o->trial[l] = -1; o->s.b->hook = NULL; tour_start(&o->s, T.seed * 104729 + i, T.hurtat); o->s.b->hook = tour_hook; o->s.b->hookarg = o; pthread_create(&o->th, NULL, tour_bot, o); }
    pthread_t mail, keep; if (H.on) pthread_create(&keep, NULL, home_keeper, NULL);
    if (T.minds) pthread_create(&mail, NULL, tour_mailman, NULL);
    snprintf(p, sizeof p, "%s/score.tsv", T.box); FILE *f = fopen(p, "w"); long r0 = 0, f0 = 0; double t0 = 0, p0 = 0; float next = 60;
    for (;;) {
        struct timespec z = { 0, 200000000 }; nanosleep(&z, NULL); double t = 0, lo = 1e9, po = 0; long re = 0, fa = 0, em = 0; for (int i = 0; i < T.R; i++) { Body *b = T.bot[i].s.b; t += b->time / 60; lo = fmin(lo, b->time); re += b->reached; fa += b->falls; po += points(b); em += b->empties; }
        int end = lo >= T.minutes * 60; if (lo >= next || end) { if (f) { fprintf(f, "%.1f\t%.3f\t%.3f\t%.3f\t%ld\n", lo / 60, (re - r0) / (t - t0 + 1e-9), (fa - f0) / (t - t0 + 1e-9), (po - p0) / (t - t0 + 1e-9), em); fflush(f); } p0 = po; r0 = re; f0 = fa; t0 = t; next += 60; }
        if (end) { printf("%s: %.2f %s and %.2f falls a minute, over %.0f robot minutes, points %.2f a minute, %ld empty batteries\n", m, re / t, T.bot[0].s.b->sport ? "holes" : "targets", fa / t, t, po / t, em); break; }
    }
    for (int i = 0; i < T.R; i++) pthread_join(T.bot[i].th, NULL);
    if (H.on) { T.stop = 1; pthread_join(keep, NULL); for (int l = 0; l < T.L; l++) for (int i = 0; i < T.R; i++) level_live_sync(&T.bot[i].s.lv[l], &H.pool[l]); home_save(); }
    snprintf(p, sizeof p, "%s/robots.tsv", T.box); FILE *g = fopen(p, "w"); for (int i = 0; g && i < T.R; i++) { Body *b = T.bot[i].s.b; fprintf(g, "%d\t%.4f\t%.4f\t%.4f\t%ld\n", i, b->reached * 60 / b->time, b->falls * 60 / b->time, points(b) * 60 / b->time, b->empties); } if (g) fclose(g);
    if (T.vlog) fclose(T.vlog);
    for (int l = 0; l < T.L; l++) if (T.bot[0].s.lv[l].c.live) {          /* what all robots learned about their reflexes, for BOX/lN/live.bin and the next life */
        Level *q = &T.bot[0].s.lv[l]; for (int i = 1; i < T.R && !H.on; i++) level_live_join(q, &T.bot[i].s.lv[l]); if (H.on) for (int z = 0; z < 2; z++) for (int i = T.R - 1; i >= 0; i--) level_live_sync(&T.bot[i].s.lv[l], &H.pool[l]); snprintf(p, sizeof p, "%s/%s/live.bin", T.box, q->name); FILE *u = fopen(p, "wb"); if (u) level_live_save(q, u), fclose(u); printf("%s:\n", q->name); level_live_say(q, stdout);
    }
    for (int l = 0; l < T.L; l++) if (level_skills_n(&T.bot[0].s.lv[l])) { snprintf(p, sizeof p, "%s/skills.bin", T.box); FILE *q = fopen(p, "wb"); snprintf(p, sizeof p, "%s/skills.tsv", T.box); FILE *u = fopen(p, "w"); for (int i = 0; i < T.R; i++) { if (q) level_skills_save(&T.bot[i].s.lv[l], q); if (u) level_skills_say(&T.bot[i].s.lv[l], u); } if (q) fclose(q); if (u) fclose(u); }
    if (tr) { fclose(T.bot[0].s.b->film); fclose(T.bot[0].s.b->film2); T.bot[0].s.b->film = T.bot[0].s.b->film2 = NULL; }
    T.stop = 1; snprintf(p, sizeof p, "touch %s/stop", T.box); if (system(p)) return;
    snprintf(p, sizeof p, "%s/final.txt", T.box); f = fopen(p, "w"); for (int i = 0; f && T.prices && i < T.nsk; i++) fprintf(f, "skill %s %s\n", T.skn[i], T.skf[i]); for (int l = 0; f && l < T.L; l++) fprintf(f, "%s %s %s\n", T.bot[0].s.lv[l].name, T.won[l] ? strrchr(T.inc[l], '/') + 1 : "-", T.won[l] ? T.inc[l] : "-"); if (f) fclose(f);
    if (T.minds) pthread_join(mail, NULL);
    if (H_on()) {     /* was the root listened to? what it asked of every channel it named, and what the robots lived on average */
        const Stack *z = &T.bot[0].s; const World *w = z->lv[1].below; int nv = w->nv, n = w->naux; printf("asked of the whole creature, and what it got:");
        for (int i = 0; i < nv + n; i++) { int x = i < nv ? i : w->nx + i - nv; float g = i < nv ? z->root[i] : z->root[NVA(nv) + i - nv], k = i < nv ? z->root[nv + i] : z->root[NVA(nv) + n + i - nv]; if (k <= 0) continue; double t = 0; long m = 0; for (int r = 0; r < T.R; r++) if (T.bot[r].got) t += T.bot[r].got[x], m += T.bot[r].ngot; printf(" %s %.3g (weight %.3g) got %.3g,", w->xname[x], g, k, t / (m + 1e-9)); }
        printf("\n"); }
    for (int l = T.L - 1; l >= 0; l--) { printf("%s: blamed %d times (V wrong %d, out of reach %d, fell short %d), letters %d, rewrites won %ld, lost %ld, driving: %s |", T.bot[0].s.lv[l].name, T.woke[l], T.kind[l][0], T.kind[l][1], T.kind[l][2], T.asked[l] + T.open_[l], T.won[l], T.lost[l], T.bot[T.R - 1].s.lv[l].r[T.bot[T.R - 1].s.lv[l].first]->name); Level *q = &T.bot[0].s.lv[l]; for (int k = 0; k < q->nr; k++) if (q->drove[k] * 50 > q->ticks) printf(" %s %.0f%%", q->r[k]->name, 100.0 * q->drove[k] / q->ticks); printf("\n"); }
}
