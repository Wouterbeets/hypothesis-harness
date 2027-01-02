/* hh LADDER tour -home HOME : every level lives in a home of its own, HOME/lN/, that outlasts any run.
 *   LOG.md        its self log. Only its mind writes in it
 *   NAME.mind, NAME.c   its reflexes. A new or changed file joins the competition on all running robots within a second, a removed file leaves it.
 *                 Nothing is auditioned: reflexes compete at every tick on what the parent wants (src/live.h), and newcomers get turns to show what they bring
 *   RETIRE        names, one a line, of born reflexes (or `rest`) that should leave the competition. The last one left always stays
 *   NAME.error    why a file could not be used
 *   SLEEP         written by the mind when it goes to sleep, one condition a line, the first that holds wakes it:
 *                     for MINUTES            of the robots' time
 *                     blamed N               my bets broke N times and the blame rule pointed at me
 *                     when CHANNEL > X       (or <) seen by any robot at one of my ticks
 *                     worse X                what I gain in V per turn, over the last 5 minutes, fell by X against the 5 before
 *   WAKE.md       written by the harness when it wakes the mind. No SLEEP and no WAKE.md: nobody home yet, so it is woken at once
 *   ticks.tsv     every tick of robot 0 at this level (not for the 10 ms level), this run only
 * -mind CMD : the harness runs `CMD HOME lN` to wake a mind. Without it somebody outside has to watch for WAKE.md */
enum { HMF = 64 };
static struct {
    char dir[300], cmd[300]; int on; Level pool[12]; pthread_mutex_t mu;
    struct { char file[80], name[64]; struct timespec at; long size; int seen, live; } f[12][HMF]; int nf[12];
    atomic_int hit[12]; int blamed[12]; int chan[12]; float lim[12]; int dir_[12]; char said[12][160]; float since[12], dur[12]; int need[12]; float worse[12]; int awake[12];
    double g0[12], n0[12], rate[12]; float mark[12]; double pts0[12]; FILE *ticks[12], *surp[12]; long done[12]; double sync[64]; int open;
    float wcool; int maxwakes, nwakes[12];
} H;
static int H_on(void) { return H.on; }
static void home_log(int l, const char *what, const char *more) { pthread_mutex_lock(&T.mu); tour_say(T.bot[0].s.lv[l].name, what, more); pthread_mutex_unlock(&T.mu); }
static double home_points(double *minutes) { double p = 0, t = 0; for (int i = 0; i < T.R; i++) p += points(T.bot[i].s.b), t += T.bot[i].s.b->time / 60; *minutes = t; return p; }
static void home_wake(int l, const char *why) {
    Level *q = &T.bot[0].s.lv[l]; char p[500], tmp[520]; snprintf(p, sizeof p, "%s/%s/WAKE.md", H.dir, q->name); snprintf(tmp, sizeof tmp, "%s.tmp", p); FILE *f = fopen(tmp, "w"); if (!f) return;
    double m, pt = home_points(&m); float now = q->depth >= 0 ? T.bot[0].s.b->time / 60 : 0; long fa = 0, em = 0, re = 0; for (int i = 0; i < T.R; i++) fa += T.bot[i].s.b->falls, em += T.bot[i].s.b->empties, re += T.bot[i].s.b->reached;
    H.nwakes[l]++;
    fprintf(f, "# %s, you are awake (wake %d of %d)\nwhy: %s\nIt is minute %.1f of this run. You slept %.1f minutes. %d robots live in parallel, and all of them carry your reflexes.\n", q->name, H.nwakes[l], H.maxwakes, why, now, now - H.since[l], T.R);
    if (l == T.L - 1) {
        fprintf(f, "\n## Root task telemetry (top level only)\n%.2f points a minute so far; %.2f while you slept. %ld goals, %ld falls, %ld empty batteries in %.0f robot minutes.\n", pt / (m + 1e-9), (pt - H.pts0[l]) / (m - H.mark[l] + 1e-9), re, fa, em, m);
    } else {
        fprintf(f, "\n## Your contract\nYou are an interior level. Maximize your parent's V (`me->V`) for ANY V your parent sends — never hardcode a single task.\n");
    }
    fprintf(f, "\n## My reflexes, what all robots together learned about them (under my parent's V)\n"); level_live_say(q, f);
    const World *w = q->below; int nv = w->nv, n = w->naux; fprintf(f, "\n## What my parent wants of me right now (channel, wanted value, weight)\n"); for (int i = 0; i < nv; i++) if (q->Vin[nv + i] > 0.01f) fprintf(f, "%s %.2f %.2f\n", w->xname[i], q->Vin[i], q->Vin[nv + i]); for (int i = 0; i < n; i++) if (q->Vin[NVA(nv) + n + i] > 0.01f) fprintf(f, "%s %.2f %.2f\n", w->xname[w->nx + i], q->Vin[NVA(nv) + i], q->Vin[NVA(nv) + n + i]);
    if (w->is_v) { fprintf(f, "\n## What I ask of the level below right now\n"); for (int i = 0; i < nv; i++) if (q->act[nv + i] > 0.05f) fprintf(f, "%s %.2f %.2f\n", w->xname[i], q->act[i], q->act[nv + i]); for (int i = 0; i < n; i++) if (q->act[NVA(nv) + n + i] > 0.01f) fprintf(f, "%s %.2f %.2f\n", w->xname[w->nx + i], q->act[NVA(nv) + i], q->act[NVA(nv) + n + i]); }
    /* include last 10 surprise events so the mind sees exact broken bets */
    { char sp[500]; snprintf(sp, sizeof sp, "%s/%s/surprises.tsv", H.dir, q->name); if (H.surp[l]) fflush(H.surp[l]); FILE *sf = fopen(sp, "r"); if (sf) { char lines[12][256]; int nl = 0; char buf[256]; while (fgets(buf, sizeof buf, sf)) { snprintf(lines[nl % 12], 256, "%s", buf); nl++; } fclose(sf); if (nl > 1) { fprintf(f, "\n## Recent forecast surprises (surprises.tsv)\n"); int st = nl > 12 ? nl - 12 : 0; for (int i = st; i < nl; i++) fputs(lines[i % 12], f); } } }
    fclose(f); rename(tmp, p); H.awake[l] = 1; home_log(l, "woke its mind", why);
    if (H.cmd[0]) { char c[900]; snprintf(c, sizeof c, "%s %s %s &", H.cmd, H.dir, q->name); if (system(c)) home_log(l, "could not start its mind", H.cmd); }
}
static void home_sleep(int l) {        /* read what should wake it; default: wake on EVERY surprise (blamed 1) */
    Level *q = &T.bot[0].s.lv[l]; char p[500], b[200]; snprintf(p, sizeof p, "%s/%s/SLEEP", H.dir, q->name); FILE *f = fopen(p, "r"); if (!f) return;
    H.dur[l] = 1e9; H.need[l] = 1; H.chan[l] = -1; H.worse[l] = 0; H.said[l][0] = 0;
    while (fgets(b, sizeof b, f)) {
        float v; char ch[40], s; int n; if (sscanf(b, "for %f", &v) == 1) H.dur[l] = v; else if (sscanf(b, "blamed %d", &n) == 1) H.need[l] = n; else if (sscanf(b, "worse %f", &v) == 1) H.worse[l] = v;
        else if (sscanf(b, "when %39s %c %f", ch, &s, &v) == 3) { const World *w = q->below; for (int i = 0; i < w->nx + w->naux; i++) if (!strcmp(w->xname[i], ch)) { H.lim[l] = v; H.dir_[l] = s == '<' ? -1 : 1; H.chan[l] = i; } }
    }
    fclose(f); snprintf(b, sizeof b, "%s.was", p); rename(p, b); snprintf(p, sizeof p, "%s/%s/WAKE.md", H.dir, q->name); remove(p);
    double m; H.pts0[l] = home_points(&m); H.mark[l] = m; H.since[l] = T.bot[0].s.b->time / 60; H.blamed[l] = T.woke[l]; atomic_store(&H.hit[l], 0); H.awake[l] = 0; home_log(l, "its mind went to sleep", "");
}
static uint64_t home_hash(const char *path) { uint64_t h = 14695981039346656037ull; FILE *f = fopen(path, "r"); int c; if (f) { while ((c = fgetc(f)) != EOF) h = (h ^ c) * 1099511628211ull; fclose(f); } return h; }
static void home_send(int l, const char *path, int gone) { int w = atomic_load(&T.nswap); if (w >= 1024) return; T.swap[w] = (Swap){ .l = l, .only = -1, .join = gone ? 2 : 1 }; snprintf(T.swap[w].path, 300, "%s", path); atomic_store(&T.nswap, w + 1); }
static void home_files(int l) {
    Level *q = &T.bot[0].s.lv[l]; char d[400], p[600], t[1400]; snprintf(d, sizeof d, "%s/%s", H.dir, q->name); for (int i = 0; i < H.nf[l]; i++) H.f[l][i].seen = 0;
    DIR *k = opendir(d); if (!k) return; struct dirent *e;
    while ((e = readdir(k))) {
        const char *x = strrchr(e->d_name, '.'); if (!x || (strcmp(x, ".mind") && strcmp(x, ".c")) || strlen(e->d_name) > 50) continue;
        struct stat st; snprintf(p, sizeof p, "%s/%s", d, e->d_name); if (stat(p, &st)) continue;
        int i = 0; while (i < H.nf[l] && strcmp(H.f[l][i].file, e->d_name)) i++; if (i == HMF) continue;
        if (i == H.nf[l]) { H.nf[l]++; snprintf(H.f[l][i].file, 80, "%s", e->d_name); H.f[l][i].size = -1; H.f[l][i].live = 0; }
        H.f[l][i].seen = 1; if (H.f[l][i].size == st.st_size && !memcmp(&H.f[l][i].at, &st.st_mtim, sizeof st.st_mtim)) continue;
        struct timespec now; clock_gettime(CLOCK_REALTIME, &now); if (H.open && now.tv_sec - st.st_mtim.tv_sec < 1) continue;      /* still being written */
        H.f[l][i].size = st.st_size; H.f[l][i].at = st.st_mtim; char nm[64], to[500]; snprintf(nm, sizeof nm, "%.*s@%04x", (int)(x - e->d_name), e->d_name, (unsigned)(home_hash(p) & 0xffff)); if (H.f[l][i].live && !strcmp(nm, H.f[l][i].name)) continue;
        snprintf(to, sizeof to, "%s/%s/%s%s", T.box, q->name, nm, x); snprintf(t, sizeof t, "cp '%s' '%s'; rm -f '%s.error'", p, to, p); if (system(t)) continue;
        hh_err[0] = 0; Level *z = &T.sh[0].lv[l]; int had = -1; for (int j = 1; j < z->nr; j++) if (!strcmp(z->r[j]->name, nm)) had = j;
        if (had < 0 && level_mind(z, to) < 0) { snprintf(t, sizeof t, "%s.error", p); FILE *f = fopen(t, "w"); if (f) { fprintf(f, "%s\n", hh_err[0] ? hh_err : "no rules in it, or an unknown `onto`"); fclose(f); } snprintf(t, sizeof t, "%s: %.150s", nm, hh_err); home_log(l, "could not read", t); continue; }
        if (H.f[l][i].live) home_send(l, H.f[l][i].name, 1);
        snprintf(H.f[l][i].name, 64, "%s", nm); H.f[l][i].live = 1; home_send(l, to, 0); home_log(l, "joins the competition", nm);
    }
    closedir(k); { char b[80]; static char was[12][600]; snprintf(p, sizeof p, "%s/RETIRE", d); FILE *f = fopen(p, "r"); while (f && fgets(b, 70, f)) { b[strcspn(b, " \r\n")] = 0; char m[90]; snprintf(m, sizeof m, " %s ", b); if (b[0] && !strstr(was[l], m) && strlen(was[l]) + strlen(m) < sizeof was[l]) { strcat(was[l], m); home_send(l, b, 1); home_log(l, "leaves the competition", b); } } if (f) fclose(f); }
    for (int i = 0; i < H.nf[l]; i++) if (!H.f[l][i].seen && H.f[l][i].live) { home_send(l, H.f[l][i].name, 1); H.f[l][i].live = 0; H.f[l][i].size = -1; home_log(l, "leaves the competition", H.f[l][i].name); }
}
/* on the robots' own threads, after every command */
static void home_hook(Bot *o) {
    Body *b = o->s.b; if (b->time - H.sync[o->id & 63] > 20) { H.sync[o->id & 63] = b->time; for (int l = 0; l < T.L; l++) if (o->s.lv[l].live) { pthread_mutex_lock(&H.mu); level_live_sync(&o->s.lv[l], &H.pool[l]); pthread_mutex_unlock(&H.mu); } }
    for (int l = 0; l < T.L; l++) {
        Level *q = &o->s.lv[l]; if (q->ticks == o->ticks[l]) continue; o->ticks[l] = q->ticks;
        if (l == 1) { int m = q->below->nx + q->below->naux; if (!o->got) o->got = calloc(m, sizeof(double)); for (int i = 0; i < m; i++) o->got[i] += q->x[i]; o->ngot++; }
        int c = H.chan[l]; if (c >= 0 && !H.awake[l] && H.dir_[l] * (q->x[c] - H.lim[l]) > 0) atomic_store(&H.hit[l], 1 + o->id);
        if (q->live_surp.has) {
            q->live_surp.has = 0;
            if (H.surp[l]) {
                pthread_mutex_lock(&H.mu);
                fprintf(H.surp[l], "%.2f\t%d\t%s\t%.2f\t%.2f\t%.2f\t%+.2f\t%.2f\n", b->time, o->id, q->live_surp.drv, q->live_surp.v0, q->live_surp.vpred, q->live_surp.vact, q->live_surp.d, q->live_surp.err);
                pthread_mutex_unlock(&H.mu);
            }
        }
        if (o->id == 0 && H.ticks[l]) { fprintf(H.ticks[l], "%.2f\t%s", b->time, q->r[q->driver]->name); const World *w = q->below; for (int i = 0; i < w->nx + w->naux; i++) if (i < w->nv || i >= w->nx) fprintf(H.ticks[l], "\t%.3g", q->x[i]); fprintf(H.ticks[l], "\n"); }
    }
}
static void home_blamed(Level *q) { pthread_mutex_lock(&T.mu); T.woke[q->depth]++; pthread_mutex_unlock(&T.mu); }
static void home_save(void);
static void *home_keeper(void *arg) {
    (void)arg; while (!T.stop) {
        float now = T.bot[0].s.b->time / 60; for (int l = 0; l < T.L; l++) {
            home_files(l); home_sleep(l); if (H.awake[l] || (H.maxwakes > 0 && H.nwakes[l] >= H.maxwakes)) continue; char why[300] = ""; int h = atomic_load(&H.hit[l]);
            int cooled = (now - H.since[l]) * 60.0f >= H.wcool;
            if (H.dur[l] < 0) snprintf(why, sizeof why, "a new run of the robots has just started; my home, my reflexes and what I learned about them came along");
            else if (now - H.since[l] >= H.dur[l]) snprintf(why, sizeof why, "the %.0f minutes you wanted to sleep are over", H.dur[l]);
            else if (cooled && T.woke[l] - H.blamed[l] >= H.need[l]) snprintf(why, sizeof why, "surprise: my bets broke %d times (%s)", T.woke[l] - H.blamed[l], T.bot[0].s.lv[l].wake_why[0] ? T.bot[0].s.lv[l].wake_why : "forecast miss");
            else if (cooled && h) snprintf(why, sizeof why, "%s went %s %.3g, as you asked (robot %d)", T.bot[0].s.lv[l].below->xname[H.chan[l]], H.dir_[l] > 0 ? "above" : "below", H.lim[l], h - 1);
            else if (now - H.mark[l] * 0 - (float)H.done[l] * 5 >= 5) {      /* every 5 minutes: V gained per turn */
                H.done[l] = (long)(now / 5); pthread_mutex_lock(&H.mu); double g = 0, n = 0; Live *v = H.pool[l].live; for (int i = 0; v && i < v->n; i++) g += v->s[i]->got, n += v->s[i]->n; pthread_mutex_unlock(&H.mu);
                double r = (g - H.g0[l]) / (n - H.n0[l] + 1e-9); if (cooled && H.worse[l] > 0 && H.n0[l] > 0 && r < H.rate[l] - H.worse[l]) snprintf(why, sizeof why, "what I gain in V per turn fell from %.2f to %.2f", H.rate[l], r); H.rate[l] = r; H.g0[l] = g; H.n0[l] = n;
            }
            if (why[0]) home_wake(l, why);
        }
        for (int l = 0; l < T.L; l++) { if (H.ticks[l]) fflush(H.ticks[l]); if (H.surp[l]) fflush(H.surp[l]); }
        static float saved; if (now - saved > 5) saved = now, home_save();
        char p[400]; snprintf(p, sizeof p, "%s/STOP", H.dir); if (!access(p, F_OK)) { remove(p); T.minutes = 0; T.stop = 1; }      /* touch HOME/STOP: end this run in good order */
        struct timespec z = { 0, 400000000 }; nanosleep(&z, NULL);
    }
    return NULL;
}
static void home_save(void) { for (int l = 0; l < T.L; l++) if (H.pool[l].live) { char p[500], t[520]; snprintf(p, sizeof p, "%s/%s/live.bin", H.dir, T.bot[0].s.lv[l].name); snprintf(t, sizeof t, "%s.tmp", p); FILE *f = fopen(t, "wb"); if (!f) continue; pthread_mutex_lock(&H.mu); level_live_save(&H.pool[l], f); pthread_mutex_unlock(&H.mu); fclose(f); rename(t, p); } }
static void home_open(const char *dir, const char *cmd) {
    H.on = 1; snprintf(H.dir, sizeof H.dir, "%s", dir); snprintf(H.cmd, sizeof H.cmd, "%s", cmd); pthread_mutex_init(&H.mu, NULL); char p[500];
    for (int l = 0; l < T.L; l++) {
        Level *q = &T.bot[0].s.lv[l]; snprintf(p, sizeof p, "mkdir -p %s/%s", dir, q->name); if (system(p)) exit(1); snprintf(p, sizeof p, "%s/%s/LOG.md", dir, q->name); FILE *f = fopen(p, "a"); if (f) { if (!ftell(f)) fprintf(f, "# Self log of %s (one tick: %.2f s)\n", q->name, T.tick[l]); fclose(f); }
        if (q->c.live) { const World *w = q->below; int nc = 0; for (int i = 0; i < w->nx + w->naux && nc < LVC; i++) nc += (i < w->nv && strncmp(w->xname[i], "q.", 2)) || i >= w->nx; snprintf(p, sizeof p, "%s/%s/live.bin", dir, q->name); level_live_file(&H.pool[l], nc, p); }
        H.dur[l] = -1; H.need[l] = 1; H.chan[l] = -1; snprintf(p, sizeof p, "%s/%s/WAKE.md", dir, q->name); remove(p);
        snprintf(p, sizeof p, "%s/%s/surprises.tsv", dir, q->name); H.surp[l] = fopen(p, "w"); if (H.surp[l]) fprintf(H.surp[l], "t\tbot\tdriver\tV_0\tV_pred\tV_act\tdelta\terr_ema\n");
        if (q->below->is_v) { snprintf(p, sizeof p, "%s/%s/ticks.tsv", dir, q->name); H.ticks[l] = fopen(p, "w"); if (H.ticks[l]) { const World *w = q->below; fprintf(H.ticks[l], "t\tdriver"); for (int i = 0; i < w->nx + w->naux; i++) if (i < w->nv || i >= w->nx) fprintf(H.ticks[l], "\t%s", w->xname[i]); fprintf(H.ticks[l], "\n"); } }
    }
    for (int l = 0; l < T.L; l++) home_files(l);
    H.open = 1;
}
