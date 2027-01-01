static double q0[64], qp[64], vp[32], hurt[NJ], push[2], wg[NJ], wo[NJ], psi; static float want[NJ], mine[2][NJ], sent[NJ]; static int foot[2], torso, ready, seen_fit; static long ticks; static float side = 1;
/* ---- 1. what happened to me in the last tick? ---- */
static void replay(Me *me, const double *arr, const double *F, double *v) {
    const mjModel *M = me->M; mjData *d = me->d; mju_copy(d->qpos, qp, M->nq); mju_copy(d->qvel, vp, M->nv); mju_zero(d->qacc_warmstart, M->nv); mju_zero(d->xfrc_applied, 6 * M->nbody);
    for (int j = 0; j < NJ; j++) d->ctrl[j] = q0[7 + j] + .5 * arr[j];
    d->xfrc_applied[6 * torso] = F[0]; d->xfrc_applied[6 * torso + 1] = F[1]; for (int i = 0; i < SUB; i++) mj_step(M, d);
    mju_copy(v, d->qvel, M->nv); mju_zero(d->xfrc_applied, 6 * M->nbody);
}
static double clk(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + 1e-9 * t.tv_nsec; }
static double t_in, t_was; static int pair;
static double miss(const double *a, const double *b, double *r, int n) { double s = 0; for (int i = 0; i < n; i++) { r[i] = b[i] - a[i]; s += r[i] * r[i] * (i < 6 ? 4 : 1); } return sqrt(s); }
/* Gauss-Newton on the unknowns: k0..k1 of (15 arrived actions, 2 pushes) */
static double explain(Me *me, double *arr, double *F, int k0, int rounds) {
    int nv = me->nqv, K = NJ + 2 - k0; double v[32], r[32], J[17][32], A[17][18], e = 0;
    for (int it = 0; it < rounds; it++) {
        replay(me, arr, F, v); e = miss(v, me->qvel, r, nv); if (e < .003) return e; if (clk() - t_in > .0045) return e;     /* an answer that is late is no answer */
        for (int k = 0; k < K; k++) { int u = k0 + k; double *p = u < NJ ? arr + u : F + u - NJ, h = u < NJ ? (*p > 0 ? -.1 : .1) : 20, w[32]; *p += h; replay(me, arr, F, w); *p -= h; for (int i = 0; i < nv; i++) J[k][i] = (w[i] - v[i]) / h; }
        for (int a = 0; a < K; a++) { for (int b = 0; b < K; b++) { A[a][b] = 0; for (int i = 0; i < nv; i++) A[a][b] += J[a][i] * J[b][i] * (i < 6 ? 4 : 1); } A[a][a] += 1e-7 + (a + k0 < NJ ? 1e-4 : 0); A[a][K] = 0; for (int i = 0; i < nv; i++) A[a][K] += J[a][i] * r[i] * (i < 6 ? 4 : 1); }
        for (int a = 0; a < K; a++) for (int b = a + 1; b < K; b++) { double f = A[b][a] / A[a][a]; for (int i = a; i <= K; i++) A[b][i] -= f * A[a][i]; }
        for (int a = K - 1; a >= 0; a--) { double s = A[a][K]; for (int b = a + 1; b < K; b++) s -= A[a][b] * A[b][K]; A[a][K] = s / A[a][a]; }
        for (int k = 0; k < K; k++) { int u = k0 + k; if (u < NJ) arr[u] = fmax(-2, fmin(2, arr[u] + A[k][K])); else F[u - NJ] += A[k][K]; }
    }
    replay(me, arr, F, v); return miss(v, me->qvel, r, nv);
}
static void feel(Me *me) {
    double arr[NJ], F[2] = { push[0], push[1] }, v[32], r[32]; for (int j = 0; j < NJ; j++) arr[j] = hurt[j] * me->was[j];
    replay(me, arr, F, v); double e = miss(v, me->qvel, r, me->nqv); if (e < .02) return;
    double G[2] = { 0, 0 }; replay(me, arr, G, v); if (miss(v, me->qvel, r, me->nqv) < .02) { push[0] = push[1] = 0; return; }
    double a2[NJ], e2 = explain(me, memcpy(a2, arr, sizeof a2), F, NJ, 2); if (e2 < .02 + .03 * e) { push[0] = F[0]; push[1] = F[1]; return; }     /* only a shove */
    double a3[NJ], H[2] = { F[0], F[1] }, e3 = explain(me, memcpy(a3, arr, sizeof a3), H, 0, 2);
    if (e3 < .3 * e2) {
        int hits = 0; for (int j = 0; j < NJ; j++) if (fabs(me->was[j]) > .06 && fabs(a3[j] - arr[j]) > .05 && fabs(a3[j] - arr[j]) > .15 * fabs(me->was[j])) {
            double h = a3[j] / me->was[j]; if (fabs(h - 1) < .12) h = 1; if (fabs(h + 1) < .25) h = -1; hurt[j] = fmax(-2, fmin(2, h)); hits++; }
        if (hypot(H[0], H[1]) < 15) H[0] = H[1] = 0;
        push[0] = H[0]; push[1] = H[1]; seen_fit += hits;
#ifdef TALK
        fprintf(stderr, "t %.2f e %.3f push-only %.3f full %.3f push %.0f %.0f hurt", me->t, e, e2, e3, H[0], H[1]); for (int j = 0; j < NJ; j++) if (hurt[j] != 1) fprintf(stderr, " %d:%.2f", j, hurt[j]); fprintf(stderr, "\n");
#endif
    }
}
/* ---- 2. what do I want my joints to do? ---- */
static void feet(const mjModel *M, const mjData *d, double p[2][3], int *con) {
    for (int i = 0; i < 2; i++) { const double *x = d->xpos + 3 * foot[i], *m = d->xmat + 9 * foot[i]; for (int k = 0; k < 3; k++) p[i][k] = x[k] + .035 * m[3 * k]; con[i] = 0; }
    for (int i = 0; i < d->ncon; i++) for (int k = 0; k < 2; k++) if (d->contact[i].dist < 0 && (M->geom_bodyid[d->contact[i].geom[0]] == foot[k] || M->geom_bodyid[d->contact[i].geom[1]] == foot[k])) con[k] = 1;
}
#define FX(a, b) (cy * (a) + sy * (b))
#define FY(a, b) (-sy * (a) + cy * (b))
static void observe(const mjModel *M, const mjData *d, const float *cmd, const float *last, float side, float *o) {
    const double *R = d->xmat + 9, *c = d->subtree_com + 3, *cv = d->subtree_linvel + 3; double yaw = atan2(R[3], R[0]), cy = cos(yaw), sy = sin(yaw), p[2][3]; int con[2]; feet(M, d, p, con); int k = 0;
    for (int i = 0; i < 3; i++) o[k++] = -R[6 + i];
    for (int i = 0; i < 3; i++) o[k++] = .3 * d->qvel[3 + i];
    o[k++] = FX(d->qvel[0], d->qvel[1]); o[k++] = FY(d->qvel[0], d->qvel[1]); o[k++] = d->qvel[2];
    o[k++] = 2 * FX(cv[0], cv[1]); o[k++] = 2 * FY(cv[0], cv[1]); o[k++] = cv[2];
    for (int i = 0; i < 2; i++) { o[k++] = 4 * FX(p[i][0] - c[0], p[i][1] - c[1]); o[k++] = 4 * FY(p[i][0] - c[0], p[i][1] - c[1]); o[k++] = 4 * (c[2] - p[i][2] - .66); }
    for (int i = 0; i < NJ; i++) o[k++] = 2 * (d->qpos[7 + i] - q0[7 + i]);
    for (int i = 0; i < NJ; i++) o[k++] = .1 * d->qvel[6 + i];
    for (int i = 0; i < NJ; i++) o[k++] = last[i];
    o[k++] = con[0]; o[k++] = con[1]; for (int i = 0; i < 3; i++) o[k++] = 2 * cmd[i]; o[k++] = 5 * fmin(p[0][2], p[1][2]); o[k++] = side;
    for (int i = 0; i < k; i++) o[i] = o[i] > 8 ? 8 : o[i] < -8 ? -8 : o[i];
}
static const int JP[NJ] = { 6, 7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 12, 13, 14 }; static const float JS[NJ] = { 1, -1, -1, 1, 1, -1, 1, -1, -1, 1, 1, -1, -1, -1, 1 };
static int OP[NO]; static float OS[NO], net_w[NW];
static void part(int *b, const int *p, const float *s, int n) { for (int i = 0; i < n; i++) OP[*b + i] = *b + p[i], OS[*b + i] = s[i]; *b += n; }
static void begin_net(void) {
    int b = 0, i3[6] = { 0, 1, 2, 0, 1, 2 }, f6[6] = { 3, 4, 5, 0, 1, 2 }, c2[2] = { 1, 0 }; float a[6] = { 1, -1, 1, 1, -1, 1 }, w[3] = { -1, 1, -1 }, u[3] = { 1, -1, -1 }, one[2] = { 1, 1 };
    part(&b, i3, a, 3); part(&b, i3, w, 3); part(&b, i3, a, 3); part(&b, i3, a, 3); part(&b, f6, a, 6); for (int i = 0; i < 3; i++) part(&b, JP, JS, NJ); part(&b, c2, one, 2); part(&b, i3, u, 3); part(&b, i3, one, 1); w[0] = -1; part(&b, i3, w, 1);
    const short *q = Wq; float *w0 = net_w; for (int l = 0; l < 4; l++) for (int i = 0, n = (LAY[l] + 1) * LAY[l + 1]; i < n; i++) *w0++ = *q++ * Ws[l];
}
static void net(const float *o, float *y) {
    static float x[2][256]; float *in = x[0], *out = x[1]; memcpy(in, o, sizeof(float) * NO); const float *w = net_w;
    for (int l = 0; l < 4; l++) { int n = LAY[l], m = LAY[l + 1]; for (int i = 0; i < m; i++) { float s = 0; for (int k = 0; k < n; k++) s += w[k] * in[k]; w += n; out[i] = s; } for (int i = 0; i < m; i++) { out[i] += w[i]; if (l < 3 && out[i] < 0) out[i] = expm1f(out[i]); } w += m; float *t = in; in = out; out = t; }
    memcpy(y, in, sizeof(float) * NJ);
}
static void think(const float *obs, float *a) {
    float o[NO], z[NO], u[NJ], v[NJ]; for (int i = 0; i < NO; i++) { o[i] = fmaxf(-6, fminf(6, (obs[i] - MU[i]) / SD[i])); z[i] = fmaxf(-6, fminf(6, (obs[OP[i]] * OS[i] - MU[i]) / SD[i])); }
    net(o, u); net(z, v); for (int j = 0; j < NJ; j++) a[j] = fmaxf(-1, fminf(1, .5f * (u[j] + v[JP[j]] * JS[j])));
}
/* what my parent wants: a wished velocity if it gives one (units of 0.3 m/s, 1 rad/s), else the target itself if it cares about that */
static void wish(Me *me, float *cmd, double yaw) {
    const float *V = me->V, *x = me->x;
#define ASK(ch, unit, lim) fmax(-(lim), fmin(lim, V[G_##ch] * V[W_##ch] * (unit)))
    cmd[0] = ASK(vel_x, .3, .8); cmd[1] = ASK(vel_y, .3, .5); psi += ASK(spin_z, 1, 1) * me->dt;
    if (V[W_vel_x] + V[W_vel_y] < .01 && V[W_goal_x] + V[W_goal_y] > .01) { double far = 1; cmd[0] = fmax(-.6, fmin(.6, .4 * far * (x[X_goal_x] - V[G_goal_x]))); cmd[1] = fmax(-.45, fmin(.45, .4 * far * (x[X_goal_y] - V[G_goal_y]))); }
    cmd[2] = fmax(-1, fmin(1, remainder(psi - yaw, 2 * M_PI)));
}
/* ---- 3. make it arrive ---- */
static float meant[NJ];
static void read_wire(Me *me) {
#ifdef WIRE
    for (int j = 0; j < NJ; j++) if (fabs(me->was[j] - meant[j]) > .03) fprintf(stderr, "W t %.2f age %d j %d meant %.2f was %.2f\n", me->t, (int)lrint(me->t / me->dt) % 5, j, meant[j], me->was[j]);
#endif
           /* sent = clamp((mine - o) * g): find g and o. They change only every 5th tick */
    int age = lrint(me->t / me->dt) % 5;
    for (int j = 0; j < NJ; j++) {
        double r = mine[0][j], s = me->was[j]; if (fabs(s) > .999 && fabs(r) < .999) continue;
        if (fabs(s - r) < 1e-5) { wg[j] = 1; wo[j] = 0; continue; }
        if (fabs((r - wo[j]) * wg[j] - s) < 1e-4) continue;
        double r1 = mine[1][j], s1 = sent[j]; if (pair && age != 1 && fabs(r - r1) > .004 && fabs(s1) < .999) { double g = (s - s1) / (r - r1); if (fabs(g) > .3 && fabs(g) < 2.6) { wg[j] = g; wo[j] = r - s / g; continue; } }
        if (r * s < 0 && fabs(r) > .1 && fabs(s / r) > .4 && fabs(s / r) < 2.51) { wg[j] = s / r; wo[j] = 0; continue; }      /* it thinks this joint runs backwards */
        double l = (r - s) / (.09 * s * s + .03), h = fmax(.4, fmin(2, 1 + .09 * s * l)); wg[j] = 1 / h; wo[j] = r - h * s;     /* one equation, two unknowns: the least surprising pair */
    }
}
static void send(Me *me) {
    int age = lrint(me->t / me->dt) % 5;
    for (int j = 0; j < NJ; j++) {
        double h = hurt[j], s = fabs(h) > .15 ? fmax(-1, fmin(1, want[j] / h)) : want[j], r = s / wg[j] + wo[j];
        if (age == 1 && (wg[j] != 1 || wo[j]) && fabs(r - mine[0][j]) < .015) r = mine[0][j] + (r < mine[0][j] ? -.015 : .015);       /* a nudge, to tell a gain from an offset */
        meant[j] = s; r = fmax(-1, fmin(1, r)); mine[1][j] = mine[0][j]; mine[0][j] = r; sent[j] = me->was[j]; me->a[j] = r;
    }
}
static void begin(Me *me) {
    const mjModel *M = me->M; mju_copy(q0, M->key_qpos, M->nq); for (int s = 0; s < 12; s += 6) q0[7 + s] = -.3, q0[10 + s] = .6, q0[11 + s] = -.3;
    foot[0] = mj_name2id(M, mjOBJ_BODY, "left_ankle_roll_link"); foot[1] = mj_name2id(M, mjOBJ_BODY, "right_ankle_roll_link"); torso = mj_name2id(M, mjOBJ_BODY, "torso_link");
    for (int j = 0; j < NJ; j++) hurt[j] = wg[j] = 1; begin_net();
}
void tick(Me *me) {
    const mjModel *M = me->M; mjData *d = me->d; if (!ready) begin(me);
#ifndef BLIND
    int fresh = ready && fabs(me->t - t_was - me->dt) < .3 * me->dt; t_in = clk();      /* was my last answer really used? */
    if (fresh) { read_wire(me); feel(me); } pair = fresh;
#endif
    mju_copy(d->qpos, me->qpos, me->nq); mju_copy(d->qvel, me->qvel, me->nqv); mj_kinematics(M, d); mj_comPos(M, d); mj_collision(M, d); mj_comVel(M, d); mj_subtreeVel(M, d);
    const double *R = d->xmat + 9; double yaw = atan2(R[3], R[0]); if (!ready) psi = yaw;
    float cmd[3]; wish(me, cmd, yaw);
    if (ticks % 2 == 0) { float o[NO]; observe(M, d, cmd, want, side, o); think(o, want); }
    send(me); mju_copy(qp, me->qpos, me->nq); mju_copy(vp, me->qvel, me->nqv); ready = 1; ticks++; t_was = me->t;
}
