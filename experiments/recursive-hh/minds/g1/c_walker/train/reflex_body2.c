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
static double feel(Me *me) {
    double arr[NJ], F[2] = { push[0], push[1] }, v[32], r[32]; for (int j = 0; j < NJ; j++) arr[j] = hurt[j] * me->was[j];
    replay(me, arr, F, v); double e = miss(v, me->qvel, r, me->nqv); if (e < .02) return e;
    double G[2] = { 0, 0 }; replay(me, arr, G, v); if (miss(v, me->qvel, r, me->nqv) < .02) { push[0] = push[1] = 0; return 0; }
    double a2[NJ], e2 = explain(me, memcpy(a2, arr, sizeof a2), F, NJ, 2); if (e2 < .02 + .03 * e) { push[0] = F[0]; push[1] = F[1]; return 0; }     /* only a shove */
    double a3[NJ], H[2] = { F[0], F[1] }, e3 = explain(me, memcpy(a3, arr, sizeof a3), H, 0, 2);
    if (e3 < .3 * e2 && e3 < .05) {
        int hits = 0; for (int j = 0; j < NJ; j++) if (fabs(me->was[j]) > .06 && fabs(a3[j] - arr[j]) > .05 && fabs(a3[j] - arr[j]) > .15 * fabs(me->was[j])) {
            double h = a3[j] / me->was[j]; if (fabs(h - 1) < .12) h = 1; if (fabs(h + 1) < .25) h = -1; hurt[j] = fmax(-2, fmin(2, h)); hits++; }
        if (hypot(H[0], H[1]) < 15) H[0] = H[1] = 0;
        push[0] = H[0]; push[1] = H[1]; seen_fit += hits;
#ifdef TALK
        fprintf(stderr, "t %.2f e %.3f push-only %.3f full %.3f push %.0f %.0f hurt", me->t, e, e2, e3, H[0], H[1]); for (int j = 0; j < NJ; j++) if (hurt[j] != 1) fprintf(stderr, " %d:%.2f", j, hurt[j]); fprintf(stderr, "\n");
#endif
    }
    return fmin(e, fmin(e2, e3));
}
/* ---- 1b. when the sensors lie: a guess of my own, and rival guesses that believe one of my joints is broken ---- */
/* My guess of where my body really is, when the sensors lie a little. Each tick (10 ms): simulate the last tick from my last guess (I know what I sent),
 * compare with the sensors, and move the guess towards them by a learned linear rule u = K r. K depends on which feet are down and on whether I am being shoved.
 * r, u: place 3, tilt 3, joints 15, speed 3, turning 3, joint speeds 15, shove 2 (100 N). Place, speed and shove in my own heading frame. */
typedef struct { mjData *d; double F[2]; double off; int age, lost; } Bel;
static float BK[3][4][2][NR][NR];
static int bel_zone(double z) { return z < .6 ? 0 : z < 1.4 ? 1 : 2; }
static void bel_start(const mjModel *M, Bel *b, const double *q, const double *v) { mju_copy(b->d->qpos, q, M->nq); mju_copy(b->d->qvel, v, M->nv); mju_zero(b->d->qacc_warmstart, M->nv); b->F[0] = b->F[1] = 0; b->off = 1; b->age = 0; }
/* ctrl: joint targets that arrived. returns r, contacts and the gate */
static void bel_predict(const mjModel *M, Bel *b, int torso, const double *ctrl, int sub) {
    mjData *d = b->d; for (int j = 0; j < 15; j++) d->ctrl[j] = ctrl[j];
    d->xfrc_applied[6 * torso] = b->F[0]; d->xfrc_applied[6 * torso + 1] = b->F[1]; for (int i = 0; i < sub; i++) mj_step(M, d); d->xfrc_applied[6 * torso] = d->xfrc_applied[6 * torso + 1] = 0;
}
static double bel_yaw(const double *q) { return atan2(2 * (q[3] * q[6] + q[4] * q[5]), 1 - 2 * (q[5] * q[5] + q[6] * q[6])); }
static void bel_diff(const double *q0, const double *v0, const double *q1, const double *v1, double c, double s, float *r) {       /* state 1 minus state 0 */
    double a = q1[0] - q0[0], b = q1[1] - q0[1], n[4], m[4], w[3]; r[0] = c * a + s * b; r[1] = -s * a + c * b; r[2] = q1[2] - q0[2];
    mju_negQuat(n, q0 + 3); mju_mulQuat(m, n, q1 + 3); mju_quat2Vel(w, m, 1); for (int i = 0; i < 3; i++) r[3 + i] = w[i];
    for (int j = 0; j < 15; j++) r[6 + j] = q1[7 + j] - q0[7 + j], r[27 + j] = v1[6 + j] - v0[6 + j];
    a = v1[0] - v0[0]; b = v1[1] - v0[1]; r[21] = c * a + s * b; r[22] = -s * a + c * b; r[23] = v1[2] - v0[2]; for (int i = 0; i < 3; i++) r[24 + i] = v1[3 + i] - v0[3 + i];
}
static float bel_gate(const float *r, double z) { double m = hypot(r[21], r[22]) / (.05 * (z > .3 ? z : .3)) / 3 + hypot(r[42], r[43]) - 1.2; return 1 / (1 + exp(-3 * m)); }
static void bel_innov(Bel *b, const double *zq, const double *zv, float *r, double *cs) {
    double y = bel_yaw(b->d->qpos); cs[0] = cos(y); cs[1] = sin(y); bel_diff(b->d->qpos, b->d->qvel, zq, zv, cs[0], cs[1], r);
    r[42] = (cs[0] * b->F[0] + cs[1] * b->F[1]) / 100; r[43] = (-cs[1] * b->F[0] + cs[0] * b->F[1]) / 100;
}
static void bel_correct(const mjModel *M, Bel *b, const float *r, const double *cs, double z, int con, const double *zq, const double *zv) {
    float g = bel_gate(r, z), u[NR]; int k = bel_zone(z);
    for (int i = 0; i < NR; i++) { const float *A = BK[k][con][0][i], *B = BK[k][con][1][i]; float p = 0, q = 0; for (int j = 0; j < NR; j++) p += A[j] * r[j], q += B[j] * r[j]; u[i] = (1 - g) * p + g * q; }
    double *q = b->d->qpos, *v = b->d->qvel, c = cs[0], s = cs[1], w[3] = { u[3], u[4], u[5] };
    q[0] += c * u[0] - s * u[1]; q[1] += s * u[0] + c * u[1]; q[2] += u[2]; mju_quatIntegrate(q + 3, w, 1); mju_normalize4(q + 3);
    for (int j = 0; j < 15; j++) q[7 + j] += u[6 + j], v[6 + j] += u[27 + j];
    v[0] += c * u[21] - s * u[22]; v[1] += s * u[21] + c * u[22]; v[2] += u[23]; for (int i = 0; i < 3; i++) v[3 + i] += u[24 + i];
    b->F[0] = 100 * (c * u[42] - s * u[43]); b->F[1] = 100 * (s * u[42] + c * u[43]);
    double e = 0; for (int j = 0; j < 15; j++) e += fmin(100, r[6 + j] * r[6 + j] / (1e-4 * z * z)); e /= 15; b->off += .2 * (e - b->off); b->age++;
    int bad = !(b->off < 12); for (int i = 0; i < M->nv; i++) if (!isfinite(v[i]) || fabs(v[i]) > 60) bad = 1;
    if (bad) { b->lost++; bel_start(M, b, zq, zv); }        /* I have lost myself: believe the sensors */
}

enum { ALT = 2, NB = NJ * ALT };
static int liars, noisy; static long nz; static double zest, llr[NB], rival_h[NB]; static Bel me_b, was_b, riv[NB];
#ifndef PROOF
#define PROOF 25
#endif
static int down_feet(const mjModel *M, const mjData *d) { int c = 0; for (int i = 0; i < d->ncon; i++) { int a = M->geom_bodyid[d->contact[i].geom[0]], b = M->geom_bodyid[d->contact[i].geom[1]]; if (d->contact[i].dist < 0 && a * b == 0) { if (a + b == foot[0]) c |= 1; if (a + b == foot[1]) c |= 2; } } return c; }
static void bel_copy(const mjModel *M, Bel *a, const Bel *b) { mju_copy(a->d->qpos, b->d->qpos, M->nq); mju_copy(a->d->qvel, b->d->qvel, M->nv); mju_copy(a->d->qacc_warmstart, b->d->qacc_warmstart, M->nv); a->F[0] = b->F[0]; a->F[1] = b->F[1]; a->off = b->off; a->age = b->age; }
static double odd(const float *r, double z) { static const double S[9] = { .0105, .021, .0105, .053, .11, .32 }; double e = 0; for (int i = 2; i < 42; i++) { double x = r[i] / (z * (i < 3 ? S[0] : i < 6 ? S[1] : i < 21 ? S[2] : i < 24 ? S[3] : i < 27 ? S[4] : S[5])); x *= x; e += .5 * (x < 20 ? x : 20); } return e; }
static void alternatives(int j) { rival_h[ALT * j] = hurt[j] < 0 ? 1 : -1; rival_h[ALT * j + 1] = hurt[j] > .7 ? .4 : hurt[j] > 0 ? 1 : .3; }
static void guess(Me *me, int steps) {
    const mjModel *M = me->M; double c[NJ], cs[2]; float r[NR];
    for (int s = 0; s < steps; s++) {
        int last = s == steps - 1; for (int j = 0; j < NJ; j++) c[j] = q0[7 + j] + .5 * hurt[j] * me->was[j]; bel_predict(M, &me_b, torso, c, SUB); if (!last) { for (int k = 0; k < NB; k++) llr[k] = 0; continue; }
        bel_innov(&me_b, me->qpos, me->qvel, r, cs); double a[NJ]; for (int j = 0; j < NJ; j++) a[j] = fabs(r[6 + j]); for (int i = 1; i < NJ; i++) for (int k = i; k > 0 && a[k] < a[k - 1]; k--) { double t = a[k]; a[k] = a[k - 1]; a[k - 1] = t; }
        nz++; zest += fmax(.02, 1.0 / nz) * (a[7] / .6745 / .0104 - zest); double z = fmax(.1, fmin(2.5, zest)), e0 = odd(r, z); bel_correct(M, &me_b, r, cs, z, down_feet(M, me_b.d), me->qpos, me->qvel);
#ifndef NOBANK
        int win = -1;
        for (int k = 0; k < NB && nz > 15; k++) {
            int j = k / ALT; if (clk() - t_in > .006) { llr[k] = 0; continue; } if (llr[k] <= 0 && fabs(me->was[j]) < .04) { llr[k] = 0; continue; }
            Bel *b = riv + k; if (!b->d) b->d = mj_makeData(M); if (llr[k] <= 0) bel_copy(M, b, &was_b); double keep = c[j]; c[j] = q0[7 + j] + .5 * rival_h[k] * me->was[j]; bel_predict(M, b, torso, c, SUB); c[j] = keep;
            bel_innov(b, me->qpos, me->qvel, r, cs); llr[k] = fmin(200, .995 * llr[k] + e0 - odd(r, z)); if (llr[k] > 0) bel_correct(M, b, r, cs, z, down_feet(M, b->d), me->qpos, me->qvel); else llr[k] = 0;
            if (llr[k] > PROOF && (win < 0 || llr[k] > llr[win])) win = k;
        }
        if (win >= 0) {
            hurt[win / ALT] = rival_h[win]; bel_copy(M, &me_b, riv + win); alternatives(win / ALT); for (int k = 0; k < NB; k++) llr[k] = 0; seen_fit++;
#ifdef TALK
            fprintf(stderr, "N t %.2f joint %d now %.2f z %.2f\n", me->t, win / ALT, hurt[win / ALT], z);
#endif
        }
        bel_copy(M, &was_b, &me_b);
#endif
    }
}
/* ---- 2. what do I want my joints to do? ---- */
static void feet(const mjModel *M, const mjData *d, double p[2][3], int *con) {
    for (int i = 0; i < 2; i++) { const double *x = d->xpos + 3 * foot[i], *m = d->xmat + 9 * foot[i]; for (int k = 0; k < 3; k++) p[i][k] = x[k] + .035 * m[3 * k]; con[i] = 0; }
    for (int i = 0; i < d->ncon; i++) for (int k = 0; k < 2; k++) if (d->contact[i].dist < 0 && M->geom_bodyid[d->contact[i].geom[0]] * M->geom_bodyid[d->contact[i].geom[1]] == 0 && (M->geom_bodyid[d->contact[i].geom[0]] == foot[k] || M->geom_bodyid[d->contact[i].geom[1]] == foot[k])) con[k] = 1;
}
#define FX(a, b) (cy * (a) + sy * (b))
#define FY(a, b) (-sy * (a) + cy * (b))
static void observe(const mjModel *M, const mjData *d, const float *cmd, const float *last, float side, const double *F, double z, float *o) {
    const double *R = d->xmat + 9, *c = d->subtree_com + 3, *cv = d->subtree_linvel + 3; double yaw = atan2(R[3], R[0]), cy = cos(yaw), sy = sin(yaw), p[2][3]; int con[2]; feet(M, d, p, con); int k = 0;
    for (int i = 0; i < 3; i++) o[k++] = -R[6 + i];
    for (int i = 0; i < 3; i++) o[k++] = .3 * d->qvel[3 + i];
    o[k++] = FX(d->qvel[0], d->qvel[1]); o[k++] = FY(d->qvel[0], d->qvel[1]); o[k++] = d->qvel[2];
    o[k++] = 2 * FX(cv[0], cv[1]); o[k++] = 2 * FY(cv[0], cv[1]); o[k++] = cv[2];
    for (int i = 0; i < 2; i++) { o[k++] = 4 * FX(p[i][0] - c[0], p[i][1] - c[1]); o[k++] = 4 * FY(p[i][0] - c[0], p[i][1] - c[1]); o[k++] = 4 * (c[2] - p[i][2] - .66); }
    for (int i = 0; i < NJ; i++) o[k++] = 2 * (d->qpos[7 + i] - q0[7 + i]);
    for (int i = 0; i < NJ; i++) o[k++] = .1 * d->qvel[6 + i];
    for (int i = 0; i < NJ; i++) o[k++] = last[i];
    o[k++] = con[0]; o[k++] = con[1]; for (int i = 0; i < 3; i++) o[k++] = 2 * cmd[i]; o[k++] = 5 * fmin(p[0][2], p[1][2]); o[k++] = side; o[k++] = FX(F[0], F[1]) / 200; o[k++] = FY(F[0], F[1]) / 200; o[k++] = z;
    for (int i = 0; i < k; i++) o[i] = o[i] > 8 ? 8 : o[i] < -8 ? -8 : o[i];
}
static const int JP[NJ] = { 6, 7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 12, 13, 14 }; static const float JS[NJ] = { 1, -1, -1, 1, 1, -1, 1, -1, -1, 1, 1, -1, -1, -1, 1 };
static int OP[NO]; static float OS[NO], net_w[NW];
static void part(int *b, const int *p, const float *s, int n) { for (int i = 0; i < n; i++) OP[*b + i] = *b + p[i], OS[*b + i] = s[i]; *b += n; }
static void begin_net(void) {
    int b = 0, i3[6] = { 0, 1, 2, 0, 1, 2 }, f6[6] = { 3, 4, 5, 0, 1, 2 }, c2[2] = { 1, 0 }; float a[6] = { 1, -1, 1, 1, -1, 1 }, w[3] = { -1, 1, -1 }, u[3] = { 1, -1, -1 }, one[2] = { 1, 1 };
    part(&b, i3, a, 3); part(&b, i3, w, 3); part(&b, i3, a, 3); part(&b, i3, a, 3); part(&b, f6, a, 6); for (int i = 0; i < 3; i++) part(&b, JP, JS, NJ); part(&b, c2, one, 2); part(&b, i3, u, 3); part(&b, i3, one, 1); w[0] = -1; part(&b, i3, w, 1); w[0] = 1; w[1] = -1; part(&b, i3, w, 2); part(&b, i3, w, 1);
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
    const signed char *q = Kq; for (int i = 0; i < 24 * NR; i++) for (int k = 0; k < NR; k++) ((float *)BK)[i * NR + k] = *q++ * Ks[i / (4 * NR)][k] * Ku[i];
}
void tick(Me *me) {
    const mjModel *M = me->M; mjData *d = me->d; if (!ready) begin(me); double none[2] = { 0, 0 };
    int gap = ready ? (int)lrint((me->t - t_was) / me->dt) : 0, fresh = gap == 1; t_in = clk();      /* was my last answer really used? */
    if (fresh) read_wire(me);
    if (noisy) guess(me, gap < 1 ? 1 : gap > 5 ? 5 : gap);
    else if (fresh) {
        double e = feel(me); if (e < .05) liars = 0;
        else if (++liars >= 3) {     /* three ticks in a row that my model cannot explain: the sensors lie, or my model is wrong */
            noisy = 1; nz = 0; zest = 0; for (int j = 0; j < NJ; j++) hurt[j] = 1, alternatives(j); push[0] = push[1] = 0; me_b.d = mj_makeData(M); was_b.d = mj_makeData(M); bel_start(M, &me_b, me->qpos, me->qvel); bel_copy(M, &was_b, &me_b); }
    }
    pair = fresh;
    int mine_ = noisy && !(nz > 30 && zest < .12); if (mine_) d = me_b.d; else { mju_copy(d->qpos, me->qpos, me->nq); mju_copy(d->qvel, me->qvel, me->nqv); }
    mj_kinematics(M, d); mj_comPos(M, d); mj_collision(M, d); mj_comVel(M, d); mj_subtreeVel(M, d);
    const double *R = d->xmat + 9; double yaw = atan2(R[3], R[0]); if (!ready) psi = yaw;
    float cmd[3]; wish(me, cmd, yaw);
    if (ticks % 2 == 0) { float o[NO]; observe(M, d, cmd, want, side, mine_ ? me_b.F : noisy ? none : push, mine_ ? fmin(2, zest) : 0, o); think(o, want); }
    send(me); mju_copy(qp, me->qpos, me->nq); mju_copy(vp, me->qvel, me->nqv); ready = 1; ticks++; t_was = me->t;
}
