/* Isolated levels, a small prototype (off unless a level has `with skills 1`).
 *
 * The parent never names a skill and never speaks. It hands down prices: what a metre of progress is worth (always 1) what a full
 * battery is worth right now (say.3) what sinking a hole is worth (say.2) and what coming a metre nearer to the ball is worth (say.1): not words, but numbers with one fixed meaning. My skills are the reflexes named sk_*.
 * Each skill keeps a forecast of what the next 8 s bring if it keeps the wheel, learned from the times it did:
 *     gain_i  = metres_i + price_b * battery_i + price_h * holes_i + price_n * nearer_i
 *     score_i = gain_i - lambda * (1 - C_i)     C_i: how much better its forecasts were than "nothing changes", or with `calib 1` how unbiased they are
 * The corrected formula of the plan: distrust is a cost, never a multiplier. The best score drives, with a dwell and a cost for switching. */
void sk_fit(Skills *s, int i) {
    double H[SKF][SKF + SKO];
    for (int j = 0; j < SKF; j++) { for (int k = 0; k < SKF; k++) H[j][k] = s->A[i][j][k]; H[j][j] += 1; for (int o = 0; o < SKO; o++) H[j][SKF + o] = s->b[i][o][j]; }
    for (int j = 0; j < SKF; j++) for (int k = j + 1; k < SKF; k++) { double f = H[k][j] / H[j][j]; for (int m = j; m < SKF + SKO; m++) H[k][m] -= f * H[j][m]; }
    for (int o = 0; o < SKO; o++) for (int j = SKF - 1; j >= 0; j--) { double v = H[j][SKF + o]; for (int k = j + 1; k < SKF; k++) v -= H[j][k] * s->th[i][o][k]; s->th[i][o][j] = v / H[j][j]; }
}
static void sk_reset(Level *l) { Skills *s = l->skills; if (s) { s->drv = s->drv < s->n ? s->drv : 0; s->at = s->cnt = s->held = s->left = 0; s->last = -1; s->run = 0; } }
Skills *sk_open(Level *l) {
    Skills *s = l->skills = calloc(1, sizeof *s); const char *want[5] = { "charge", "pad_d", "ball_d", "aim_d", "holes" }; const World *b = l->below;
    for (int i = 0; i < l->nr && s->n < SKM; i++) if (!strncmp(l->r[i]->name, "sk_", 3)) { snprintf(s->nm[s->n], 24, "%.20s", l->r[i]->name + 3); s->id[s->n++] = i; }
    s->fresh = -1;
    for (int k = 0; k < 5; k++) for (int i = 0; i < b->nx + b->naux; i++) if (!strcmp(b->xname[i], want[k])) s->nx[k] = i;
    for (int i = 0; i < s->n; i++) s->e[i] = 0.5f, s->e0[i] = 1;
    char p[600]; snprintf(p, sizeof p, "%s/skills.bin", l->dir); FILE *f = fopen(p, "rb");       /* what earlier lives learned, by name */
    if (f) { char nm[64]; double A[SKF][SKF], v[SKO][SKF]; while (fread(nm, 64, 1, f) == 1 && fread(A, sizeof A, 1, f) == 1 && fread(v, sizeof v, 1, f) == 1) for (int i = 0; i < s->n; i++) if (!strcmp(nm, l->r[s->id[i]]->name)) memcpy(s->A[i], A, sizeof A), memcpy(s->b[i], v, sizeof v), sk_fit(s, i); fclose(f); }
    sk_reset(l); return s;
}
int level_skills_n(const Level *l) { const Skills *s = l->skills; return s ? s->n : 0; }
void level_skills_save(const Level *l, FILE *f) { const Skills *s = l->skills; if (s) for (int i = 0; i < s->n; i++) { char nm[64] = ""; snprintf(nm, 64, "sk_%s", s->nm[i]); fwrite(nm, 64, 1, f); fwrite(s->A[i], sizeof s->A[i], 1, f); fwrite(s->b[i], sizeof s->b[i], 1, f); } }
void level_skills_say(const Level *l, FILE *f) { const Skills *s = l->skills; if (!s) return; long t = 1; for (int i = 0; i < s->n; i++) t += s->picks[i]; for (int i = 0; i < s->n; i++) fprintf(f, "%s\t%.3f\t%.2f\n", s->nm[i], (double)s->picks[i] / t, 1 - s->e[i] / s->e0[i]); }
/* a mind's new skill, or a new version of an old one; data: what it learned in its youth. Returns its slot */
int level_skill_add(Level *l, const char *name, int reflex, const char *data) {
    Skills *s = l->skills; if (!s) s = sk_open(l); int i = 0; while (i < s->n && strcmp(s->nm[i], name)) i++; if (i == SKM) return -1;
    if (i == s->n) s->n++; snprintf(s->nm[i], 24, "%.20s", name); s->id[i] = reflex; memset(s->A[i], 0, sizeof s->A[i]); memset(s->b[i], 0, sizeof s->b[i]); memset(s->th[i], 0, sizeof s->th[i]); memset(s->bias[i], 0, sizeof s->bias[i]); s->e[i] = 0.5f; s->e0[i] = 1; s->picks[i] = 0;
    if (s->drv == i) s->at = s->cnt = 0;
    FILE *f = data ? fopen(data, "rb") : NULL; if (f) { if (fread(s->A[i], sizeof s->A[i], 1, f) == 1 && fread(s->b[i], sizeof s->b[i], 1, f) == 1) sk_fit(s, i); fclose(f); }
    return i;
}
/* called before my tick: who should drive? */
static int sk_pick(Level *l, const float *x) {
    Skills *s = l->skills; if (!s) s = sk_open(l); if (!s->n) return l->first;
    float c = x[s->nx[0]], pd = x[s->nx[1]], bd = x[s->nx[2]], ad = x[s->nx[3]], ho = x[s->nx[4]];
    if (s->last >= 0) {          /* everybody above me is paid for what just happened, each at the prices it was given; jumps (new hole, new ball, a revived battery) earn nothing */
        float dm = s->last - ad, dc = c - s->c0, dn = s->d0 - bd, dh = ho > s->h0 + 0.5f; if (fabsf(dm) > 0.4f) dm = 0; if (fabsf(dc) > 0.05f) dc = 0; if (fabsf(dn) > 0.4f) dn = 0;
        s->run += dm; s->sink += dh; for (Level *p = l; p; p = p->parent) p->income += dm + p->price[3] * dc + p->price[2] * dh + p->price[1] * dn;
    }
    s->last = ad; s->h0 = ho; s->c0 = c; s->d0 = bd;
    if (l->ticks % 8 == 0) {
        float f[SKF] = { 1, c, pd, bd, ad, c * pd, c * c, pd < 0.6f, fmaxf(0, 0.15f - c) * 5, 1 / (0.5f + bd), pd < 0.6f ? c : 0, fmaxf(0, 1.5f - ad), ad < 1 ? 1 / (0.5f + bd) : 0 };
        if (s->cnt >= SKH) {                                       /* the skill in charge has kept the wheel for 8 s: grade its forecast, then learn */
            int i = s->drv; float *p = s->phi[s->at], y[SKO] = { s->run - s->gone[s->at], c - s->chg[s->at], s->sink - s->sunk[s->at], s->far[s->at] - bd }, e = 0, z = 0;
            for (int o = 0; o < SKO; o++) { float q = 0, sc = o == 1 ? 3 : 1; for (int k = 0; k < SKF; k++) q += p[k] * s->th[i][o][k]; e += (y[o] - q) * (y[o] - q) * sc * sc; s->bias[i][o] += 0.03f * ((y[o] - q) * sc - s->bias[i][o]); z += y[o] * y[o] * sc * sc; }
            s->e[i] += 0.03f * (e - s->e[i]); s->e0[i] += 0.03f * (z - s->e0[i]);
            for (int j = 0; j < SKF; j++) { for (int k = 0; k < SKF; k++) s->A[i][j][k] += p[j] * p[k]; for (int o = 0; o < SKO; o++) s->b[i][o][j] += p[j] * y[o]; }
            if (++s->fit % 8 == 0 && !(l->c.calib & 2)) sk_fit(s, i);
        }
        memcpy(s->phi[s->at], f, sizeof f); s->gone[s->at] = s->run; s->chg[s->at] = c; s->sunk[s->at] = s->sink; s->far[s->at] = bd; s->at = (s->at + 1) % SKH; s->cnt++;
        int best = s->drv; s->pr = l->price[3]; float hi = -1e9f;
        if (l->c.skills == 2) { if (s->left-- <= 0) { best = s->fresh >= 0 && rng_f(&l->rng) < 0.4f ? s->fresh : (int)(rng_u64(&l->rng) % s->n); s->left = 15 + rng_u64(&l->rng) % 12; } }      /* youth: try everything, at random */
        else if (s->held >= 6) for (int i = 0; i < s->n; i++) {                      /* dwell about half a second */
            float g[SKO] = {0}; for (int o = 0; o < SKO; o++) for (int k = 0; k < SKF; k++) g[o] += f[k] * s->th[i][o][k];
            float C = fmaxf(0, 1 - (l->c.calib & 1 ? sqrtf(s->bias[i][0] * s->bias[i][0] + s->bias[i][1] * s->bias[i][1] + s->bias[i][2] * s->bias[i][2] + s->bias[i][3] * s->bias[i][3]) / sqrtf(s->e0[i] + 1e-6f) : s->e[i] / (s->e0[i] + 1e-6f))); s->say[i] = g[0] + s->pr * g[1] + l->price[2] * g[2] + l->price[1] * g[3] - l->c.lambda * (1 - C) - (i == s->drv ? 0 : 0.15f);
            if (s->say[i] > hi) hi = s->say[i], best = i;
        }
        if (l->c.calib & 4 && l->ticks % 64 == 0) { fprintf(stderr, "%ld c %.2f pad %.2f ball %.2f hole %.2f price %.1f drv %d |", l->ticks, c, pd, bd, ad, s->pr, best); for (int i = 0; i < s->n; i++) fprintf(stderr, " %.2f", s->say[i]); fprintf(stderr, "\n"); }
        if (best != s->drv) s->drv = best, s->held = 0, s->at = s->cnt = 0;
    }
    s->held++; s->picks[s->drv]++; return s->id[s->drv];
}
