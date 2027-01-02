/* Live choice (`with live 1`): at every tick my reflexes compete on what my parent wants.
 *
 * Each reflex carries a forecast of its own: from what I see now, where will every channel and every task sensor be `ahead` ticks from now if it
 * keeps the wheel? It is learned from the times it did, in this life and (live.bin) in earlier ones. Nothing in here knows what the task is:
 *     score_i = V(what i is expected to bring) - lambda * (how wrong i's forecasts of V have been) * (1 + how new this place is to it)
 * The best score drives. Changing driver costs `switch` ordinary errors, so that noise does not. Distrust is a cost, never a multiplier.
 * live 2: youth. Everybody gets long random turns, to learn what it brings. */
static int lv_step(const Level *l) { int s = l->c.ahead / 8; return s < 1 ? 1 : s; }
static void lv_feat(const Live *v, const float *x, float *f) {
    f[0] = 1; for (int i = 0; i < v->nc; i++) f[1 + i] = fmaxf(-6, fminf(6, x[v->ch[i]])) * 0.5f;
    for (int k = 0; k < LVH; k++) { float z = v->pw[k][3]; for (int q = 0; q < 3; q++) z += v->pw[k][q] * f[1 + v->pa[k][q]]; f[1 + v->nc + k] = tanhf(z); }
}
static void lv_fit(Live *v, int i) {     /* ridge regression by Cholesky */
    int F = v->F; double *L = v->L[i]; LvSum *s = v->s[i];
    for (int j = 0; j < F; j++) for (int k = 0; k <= j; k++) { double q = s->A[j][k] + (j == k ? (j ? 3 : 0.01) : 0); double *a = L + j * F, *b = L + k * F; for (int m = 0; m < k; m++) q -= a[m] * b[m]; a[k] = j == k ? sqrt(fmax(q, 1e-9)) : q / b[k]; }
    for (int o = 0; o < v->nc; o++) {
        double y[LVF]; for (int j = 0; j < F; j++) { double q = s->b[j][o]; for (int m = 0; m < j; m++) q -= L[j * F + m] * y[m]; y[j] = q / L[j * F + j]; }
        for (int j = F - 1; j >= 0; j--) { double q = y[j]; for (int m = j + 1; m < F; m++) q -= L[m * F + j] * v->th[i][m * LVC + o]; v->th[i][j * LVC + o] = q / L[j * F + j]; }
    }
}
static int lv_add(Live *v, int id) {
    int i = v->n; if (i == LVM) { for (i = 0; i < LVM && !v->gone[i]; i++) ; if (i == LVM) return -1; free(v->s[i]); free(v->L[i]); free(v->th[i]); free(v->old[i]); v->old[i] = NULL; v->gone[i] = 0; v->picks[i] = 0; } else v->n++;
    v->id[i] = id; v->s[i] = calloc(1, sizeof(LvSum)); v->L[i] = calloc(LVF * LVF, 8); v->th[i] = calloc(LVF * LVC, 8); v->err[i] = 1; lv_fit(v, i); return i;
}
static void lv_reset(Level *l) { Live *v = l->live; if (v) { v->at = v->cnt = v->held = v->left = 0; } }
static Live *lv_open(Level *l) {
    Live *v = calloc(1, sizeof *v); const World *b = l->below; Rng r = { 77 };
    for (int i = 0; i < b->nx + b->naux && v->nc < LVC; i++) if ((i < b->nv && strncmp(b->xname[i], "q.", 2)) || i >= b->nx) v->ch[v->nc++] = i;
    v->F = 1 + v->nc + LVH;
    for (int k = 0; k < LVH; k++) { int two = k & 1; for (int q = 0; q < 3; q++) { v->pa[k][q] = rng_u64(&r) % v->nc; v->pw[k][q] = q == 2 && two ? 0 : 1.2f * rng_n(&r); } v->pw[k][3] = 1.5f * (2 * rng_f(&r) - 1); }
    for (int i = 0; i < l->nr; i++) if (l->r[i]->mind) lv_add(v, i);
    if (!v->n) lv_add(v, l->first);
    for (int i = 0; i < v->n; i++) if (v->id[i] == l->first) v->drv = i;
    char p[600]; snprintf(p, sizeof p, "%s/live.bin", l->dir); FILE *f = fopen(p, "rb"); LvSum *t = malloc(sizeof *t);
    if (f) { char nm[64]; double h[4]; while (fread(nm, 64, 1, f) == 1 && fread(h, 32, 1, f) == 1 && fread(t, sizeof *t, 1, f) == 1) for (int i = 0; i < v->n; i++) if (!strcmp(nm, l->r[v->id[i]]->name) && h[1] == v->nc) { for (size_t j = 0; j < sizeof *t / 8; j++) ((double *)v->s[i])[j] += ((double *)t)[j]; v->err[i] = h[2]; } fclose(f);      /* entries of one name add up, so files of several runs may simply be joined */
        for (int i = 0; i < v->n; i++) if (v->s[i]->n > 0) { v->old[i] = malloc(sizeof *t); *v->old[i] = *v->s[i]; lv_fit(v, i); } }
    free(t); __atomic_store_n(&l->live, (void *)v, __ATOMIC_RELEASE); return v;      /* other threads read it as soon as it is there */
}
void level_live_save(const Level *l, FILE *f) { const Live *v = l->live; if (v) for (int i = 0; i < v->n; i++) { char nm[64] = ""; snprintf(nm, 64, "%s", l->r[v->id[i]]->name); if (v->gone[i]) continue; double h[4] = { v->s[i]->n, v->nc, v->err[i], 0 }; fwrite(nm, 64, 1, f); fwrite(h, 32, 1, f); fwrite(v->s[i], sizeof(LvSum), 1, f); } }
/* what another robot has learned since it started, added to mine */
void level_live_join(Level *l, const Level *o) {
    Live *v = l->live; const Live *w = o->live; if (!v || !w) return;
    for (int i = 0; i < v->n; i++) for (int k = 0; k < w->n; k++) if (!strcmp(l->r[v->id[i]]->name, o->r[w->id[k]]->name)) { double *a = (double *)v->s[i], *b = (double *)w->s[k], *c = (double *)w->old[k]; for (size_t j = 0; j < sizeof(LvSum) / 8; j++) a[j] += b[j] - (c ? c[j] : 0); v->picks[i] += w->picks[k]; v->err[i] = 0.5f * (v->err[i] + w->err[k]); }
}
void level_live_say(const Level *l, FILE *f) {
    const Live *v = l->live; if (!v) return; long t = 0; for (int i = 0; i < v->n; i++) t += v->picks[i];
    for (int i = 0; i < v->n; i++) if (!v->gone[i]) fprintf(f, "%s drove %.1f%% of my ticks. In %.0f turns of %.1f s V changed by %+.2f on average; its forecasts of that are off by %.2f\n", l->r[v->id[i]]->name, 100.0 * v->picks[i] / (t + 1e-9), v->s[i]->n, l->c.ahead * l->tick, v->s[i]->got / (v->s[i]->n + 1e-9), v->err[i]);
}
/* Robots that run the same ladder share what they learn: POOL holds the sum, each robot adds what is new since its last visit and takes the whole */
void level_live_sync(Level *l, Level *pool) {
    Live *v = l->live, *p = pool->live; if (!v) return; if (!p) { p = pool->live = calloc(1, sizeof *p); p->nc = v->nc; }
    size_t M = sizeof(LvSum) / 8;
    for (int i = 0; i < v->n; i++) {
        const char *nm = l->r[v->id[i]]->name; int k = 0; while (k < p->n && strcmp(pool->r[k]->name, nm)) k++; if (v->gone[i]) { if (k < p->n) p->gone[k] = 1; continue; }
        if (k == LVM) { for (k = 0; k < LVM && !p->gone[k]; k++) ; if (k == LVM) continue; snprintf(pool->r[k]->name, 64, "%s", nm); memset(p->s[k], 0, sizeof(LvSum)); }
        double *s = (double *)v->s[i]; if (k == p->n) { pool->r[k] = calloc(1, sizeof(Reflex)); snprintf(pool->r[k]->name, 64, "%s", nm); p->id[k] = k; p->s[k] = calloc(1, sizeof(LvSum)); if (v->old[i]) *p->s[k] = *v->old[i]; p->n++; }
        double *q = (double *)p->s[k]; if (!v->old[i]) v->old[i] = calloc(1, sizeof(LvSum)); double *o = (double *)v->old[i];
        for (size_t j = 0; j < M; j++) q[j] += s[j] - o[j], s[j] = o[j] = q[j];
        p->err[k] += 0.3f * (v->err[i] - p->err[k]); v->err[i] = p->err[k]; p->gone[k] = 0; lv_fit(v, i);
    }
}
void level_live_file(Level *pool, int nc, const char *path) {      /* what earlier runs of this home learned */
    Live *p = pool->live = calloc(1, sizeof *p); p->nc = nc; FILE *f = fopen(path, "rb"); if (!f) return; char nm[64]; double h[4];
    while (p->n < LVM && fread(nm, 64, 1, f) == 1 && fread(h, 32, 1, f) == 1) { int k = p->n; p->s[k] = calloc(1, sizeof(LvSum)); if (fread(p->s[k], sizeof(LvSum), 1, f) != 1 || h[1] != nc) break; pool->r[k] = calloc(1, sizeof(Reflex)); memcpy(pool->r[k]->name, nm, 64); p->id[k] = k; p->err[k] = h[2]; p->gone[k] = 1; p->n++; }      /* gone until somebody here carries it again */
    fclose(f);
}
void level_live_retire(Level *l, const char *name) { for (int i = 0; i < l->nr; i++) if (!strcmp(l->r[i]->name, name)) l->r[i]->out = 1; }      /* it leaves at my next tick, unless nobody else is left */
/* before my tick: who drives? */
static int lv_pick(Level *l, const float *x) {
    Live *v = l->live; if (!v) v = lv_open(l); int S = lv_step(l), nc = v->nc, nx = l->below->nx + l->below->naux; 
    for (int i = 1; i < l->nr; i++) if (l->r[i]->mind && !l->r[i]->out) { int in = 0; for (int k = 0; k < v->n; k++) in |= v->id[k] == i; if (!in) lv_add(v, i); }      /* a mind has just added one */
    for (int k = 0; k < v->n; k++) if (!v->gone[k] && l->r[v->id[k]]->out) { int o = -1; for (int q = 0; q < v->n; q++) if (q != k && !v->gone[q] && !l->r[v->id[q]]->out) o = q; if (o < 0) break; v->gone[k] = 1; if (v->drv == k) v->drv = o, v->held = v->left = 0; }
    if (l->ticks % S == 0) {
        float f[LVF], y[HH_MAXX], Vt[HH_MAXA]; lv_feat(v, x, f);
        if (v->cnt >= 8 && v->mine[v->at] >= 5) {       /* `ahead` ticks ago somebody took or held the wheel, and kept it for most of the time since */
            int o = v->at, i = v->who[o]; float *p = v->phi[o]; const float *x0 = v->x0[o]; LvSum *s = v->s[i];
            memcpy(y, x0, 4 * nx); for (int c = 0; c < nc; c++) { double q = 0; for (int j = 0; j < v->F; j++) q += p[j] * v->th[i][j * LVC + c]; y[v->ch[c]] += q; }
            float v_0 = V_all(l, v->V0[o], x0), v_p = V_all(l, v->V0[o], y), v_a = V_all(l, v->V0[o], x);
            float d = v_p - v_a, ad = fabsf(d), eb = fmaxf(0.25f, v->err[i]);
            if (s->n >= 6 && (ad > l->c.misstol * eb || (v_a - v_0 < -0.5f && ad > 0.85f * eb))) {
                l->surprised = 1;
                l->live_surp.has = 1; l->live_surp.v0 = v_0; l->live_surp.vpred = v_p; l->live_surp.vact = v_a; l->live_surp.d = d; l->live_surp.err = v->err[i];
                snprintf(l->live_surp.drv, sizeof l->live_surp.drv, "%.60s", l->r[v->id[i]]->name);
            }
            v->err[i] += 0.02f * (fminf(ad, 10) - v->err[i]);
            for (int j = 0; j < v->F; j++) { float pj = p[j]; for (int k = 0; k <= j; k++) s->A[j][k] += pj * p[k]; for (int c = 0; c < nc; c++) s->b[j][c] += pj * (x[v->ch[c]] - x0[v->ch[c]]); }
            s->n++; s->got += v_a - v_0; if (++v->fits % 8 == 0 && l->c.live != 2) lv_fit(v, i);
        }
        int pick = v->drv;
        if (l->c.live == 2) { if (v->left-- <= 0) { pick = rng_u64(&l->rng) % v->n, v->left = 12 + rng_u64(&l->rng) % 12; if (v->gone[pick]) pick = v->drv; } }
        else if (v->left > 0) v->left--;
        else if (v->held >= S) {
            float hi = -1e30f; memcpy(Vt, l->Vin, 4 * (l->up.na + NTAIL(&l->up)));
            for (int i = 0; i < v->n; i++) {
                if (v->gone[i]) continue; int F = v->F; double *L = v->L[i], z[LVF], u = 0; for (int j = 0; j < F; j++) { double q = f[j]; for (int m = 0; m < j; m++) q -= L[j * F + m] * z[m]; z[j] = q / L[j * F + j]; u += z[j] * z[j]; }
                memcpy(y, x, 4 * nx); for (int c = 0; c < nc; c++) { double q = 0; for (int j = 0; j < F; j++) q += f[j] * v->th[i][j * LVC + c]; y[v->ch[c]] += fmax(-10, fmin(10, q)); }
                v->say[i] = V_all(l, Vt, y) - l->c.lambda * v->err[i] * sqrt(u) - (i == v->drv ? 0 : l->c.swap * v->err[i]);
                if (v->say[i] > hi) hi = v->say[i], pick = i;
            }
            static int talk = -1; if (talk < 0) talk = getenv("HH_LIVE_SAY") != NULL; if (talk && l->ticks % (8 * S) == 0) { fprintf(stderr, "%s %ld drv %s |", l->name, l->ticks, l->r[v->id[pick]]->name); for (int i = 0; i < v->n; i++) fprintf(stderr, " %.2f", v->say[i]); fprintf(stderr, " | now %.2f\n", V_all(l, Vt, x)); }
            int warm = 36 >> l->depth; if (warm < 8) warm = 8;
            float p_try = l->depth >= 2 ? 0.28f : 0.14f;
            int hold_try = l->depth >= 2 ? 4 : 8;
            for (int i = 0; i < v->n; i++) if (!v->gone[i] && v->s[i]->n < warm && rng_f(&l->rng) < p_try) { pick = i; v->left = hold_try + rng_u64(&l->rng) % hold_try; break; }      /* timescale-scaled newcomer exploration */
        }
        if (pick != v->drv) { v->drv = pick; v->held = 0; v->switches++; }
        for (int k = 0; k < 8; k++) v->mine[k] += v->who[k] == v->drv;
        memcpy(v->phi[v->at], f, sizeof f); memcpy(v->x0[v->at], x, 4 * nx); memcpy(v->V0[v->at], l->Vin, 4 * (l->up.na + NTAIL(&l->up))); v->who[v->at] = v->drv; v->mine[v->at] = 1; v->at = (v->at + 1) % 8; v->cnt++;
    }
    v->held++; v->picks[v->drv]++; return v->id[v->drv];
}
