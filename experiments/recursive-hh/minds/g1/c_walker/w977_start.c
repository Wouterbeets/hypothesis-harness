// onto walker
/* The 977-byte walker of github.com/Optimax14/robotics-in-977-bytes (MIT, Claude Opus 5.6), in C for this body.
 * Every tick: which joint accelerations and foot forces best keep the body moving as asked? One small least-squares problem, solved 3 times.
 * Given to it: the simulator's exact model (masses, lengths) and exact state. Changed: it obeys the wished speed and turn of my parent,
 * and its torques become the joint targets the motors of this body take. */
enum { N = 21, P = 8, F = 3 * P, D = N + F, ROWS = 3 + N + F + 6 + F };
static double g_[9], C[3], Q[64], r0[P][3], loc[P][3], pose[15], ref[2], psi, tl; static int body[P], np, ready;
static void solve(double A[ROWS][D], const double *b, double *x) {
    static double S[D][D]; double v[D];
    for (int i = 0; i < D; i++) { for (int j = 0; j <= i; j++) S[i][j] = 0; v[i] = 0; }
    for (int r = 0; r < ROWS; r++) { int nz[D], m = 0; for (int i = 0; i < D; i++) if (A[r][i]) nz[m++] = i; for (int p = 0; p < m; p++) { int i = nz[p]; double a = A[r][i]; v[i] += a * b[r]; for (int q = 0; q <= p; q++) S[i][nz[q]] += a * A[r][nz[q]]; } }
    for (int i = 0; i < D; i++) { for (int j = 0; j <= i; j++) { double s = S[i][j]; for (int q = 0; q < j; q++) s -= S[i][q] * S[j][q]; S[i][j] = i == j ? sqrt(fmax(s, 1e-12)) : s / S[j][j]; } }
    for (int i = 0; i < D; i++) { double s = v[i]; for (int q = 0; q < i; q++) s -= S[i][q] * x[q]; x[i] = s / S[i][i]; }
    for (int i = D - 1; i >= 0; i--) { double s = x[i]; for (int q = i + 1; q < D; q++) s -= S[q][i] * x[q]; x[i] = s / S[i][i]; }
}
static double yaw_of(const double *q) { return atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] * q[2] + q[3] * q[3])); }
static void begin(Me *me) {
    const mjModel *M = me->M; mjData *d = me->d; const char *s = "Jeua5(=1D"; for (int i = 0; i < 9; i++) g_[i] = exp(s[i] / 7. - 9);
    mju_copy(Q, M->key_qpos, M->nq); for (int s = 0; s < 12; s += 6) Q[7 + s] = -.3, Q[10 + s] = .6, Q[11 + s] = -.3;
    for (int i = 0; i < 15; i++) pose[i] = Q[7 + i];
    mju_copy(d->qpos, Q, M->nq); mju_zero(d->qvel, M->nv); mj_forward(M, d); np = 0;
    for (int g = 0; g < M->ngeom && np < P; g++) if (M->body_rootid[M->geom_bodyid[g]] == 1 && M->geom_type[g] == mjGEOM_SPHERE && M->geom_contype[g]) {
        int b = body[np] = M->geom_bodyid[g]; double p[3], q[3]; mju_copy3(p, d->geom_xpos + 3 * g); p[2] -= M->geom_size[3 * g]; mju_sub3(r0[np], p, d->subtree_com + 3); mju_sub3(q, p, d->xpos + 3 * b); mju_mulMatTVec3(loc[np], d->xmat + 9 * b, q); np++; }
    C[2] = -r0[0][2]; psi = yaw_of(me->qpos + 3); tl = 0; ready = 1;
}
void tick(Me *me) {
    const mjModel *M = me->M; mjData *d = me->d; int first = !ready; if (first) begin(me);
    look(me); const double *c = d->subtree_com + 3, *q = d->qvel; int nv = M->nv; double t = tl; tl += me->dt;
    if (first) { C[0] = ref[0] = c[0]; C[1] = ref[1] = c[1]; }
    const double G = g_[0], K = g_[1], O = g_[2], R = g_[3], U = g_[4], k = g_[5], jj = g_[6], y = g_[7], z = g_[8]; const int S = 2;
    /* what my parent wants: units of 0.3 m/s and 1 rad/s */
#define WISH(ch, unit, lim) fmax(-lim, fmin(lim, me->V[G_##ch] * me->V[W_##ch] * unit))
    double vx = WISH(vel_x, .3, .8) * tanh(t), vy = WISH(vel_y, .3, .5) * tanh(t); psi += WISH(spin_z, 1, 1) * me->dt; double cy = cos(psi), sy = sin(psi), X[3] = { cy * vx - sy * vy, sy * vx + cy * vy, 0 };
    static double H[40 * 40]; mj_fullM(M, d, H);
#define Hm(i, j) (H[(i) * nv + (j)] / m)
    const double m = H[0]; double V[3] = { 0 }, h[N], e[40], home[64];
    for (int i = 0; i < 3; i++) for (int j = 0; j < N; j++) V[i] += Hm(i, j) * q[j];
    for (int i = 0; i < N; i++) h[i] = d->qfrc_bias[i] / m;
    mju_copy(home, Q, M->nq); home[3] = cos(psi / 2); home[4] = home[5] = 0; home[6] = sin(psi / 2); mj_differentiatePos(M, e, 1, d->qpos, home);
    static double A[F][N], L[ROWS][D]; double Z[F], Y[F], W[N], b[ROWS], x[D], w = sqrt(C[2] / 13);
    for (int i = 0; i < np; i++) {
        double p[3], g[3], *r = r0[i]; static double J[3 * 40]; mju_mulMatVec3(p, d->xmat + 9 * body[i], loc[i]); mju_addTo3(p, d->xpos + 3 * body[i]); mj_jac(M, d, J, NULL, p, body[i]);
        double u = -(t / w + floor(atan2(r[1], r[0]) * S / 6)); u -= 2 * floor(u / 2); int a = u < 1 && t > .5; double s = 1;
        if (!a) { int hit = 0; for (int n = 0; n < d->ncon; n++) { const double *o = d->contact[n].pos; if (fabs(o[0] - p[0]) < .04 && fabs(o[1] - p[1]) < .04 && fabs(o[2] - p[2]) < .04) hit = 1; } s = z * (hit + .3); }
        double rx = r[0], ry = y * S * r[1], rr[3] = { cy * rx - sy * ry, sy * rx + cy * ry, 0 };
        for (int n = 0; n < 2; n++) g[n] = c[n] + rr[n] + w * (V[n] * (u + 1.5) - X[n]);
        g[2] = U * C[2] * u;
        for (int n = 0; n < 3; n++) { double Jq = 0; for (int l = 0; l < N; l++) { A[3 * i + n][l] = s * J[n * nv + l]; Jq += A[3 * i + n][l] * q[l]; } Z[3 * i + n] = (n < 2 ? 2 : 1) * (jj + 99 * a); Y[3 * i + n] = a * (1 - u) * O * (g[n] - p[n]) - R * Jq; }
    }
    for (int l = 0; l < N; l++) { int any = 0; for (int i = 0; i < F; i++) any |= A[i][l] != 0; W[l] = l < 3 ? 0 : l < 6 ? 1 : k + 1 - any; }
    for (int i = 0; i < 2; i++) ref[i] += X[i] * me->dt;
    memset(L, 0, sizeof L); int o = 0; double to[3] = { ref[0], ref[1], C[2] };
    for (int i = 0; i < 3; i++, o++) { for (int l = 0; l < N; l++) L[o][l] = Hm(i, l); b[o] = 9 * (to[i] - c[i]) + G * (X[i] - V[i]); }
    for (int i = 0; i < N; i++, o++) { L[o][i] = W[i]; b[o] = W[i] * K * (e[i] - .4 * q[i]); }
    for (int i = 0; i < F; i++, o++) { for (int l = 0; l < N; l++) L[o][l] = A[i][l]; b[o] = Y[i]; }
    for (int i = 0; i < 6; i++, o++) { for (int l = 0; l < N; l++) L[o][l] = 9 * Hm(i, l); for (int l = 0; l < F; l++) L[o][N + l] = -9 * A[l][i]; b[o] = -9 * h[i]; }
    for (int n = 0; n < 3; n++) {
        for (int i = 0; i < F; i++) L[o + i][N + i] = Z[i], b[o + i] = 0;
        solve(L, b, x); for (int i = 0; i < np; i++) if (x[N + 3 * i + 2] < 0) Z[3 * i] = Z[3 * i + 1] = Z[3 * i + 2] = 99;
    }
    for (int j = 0; j < 15; j++) {
        int l = 6 + j; double tau = h[l], lim = M->actuator_forcerange[2 * j + 1], kp = M->actuator_gainprm[mjNGAIN * j], kv = -M->actuator_biasprm[mjNBIAS * j + 2];
        for (int n = 0; n < N; n++) tau += Hm(l, n) * x[n]; for (int n = 0; n < F; n++) tau -= A[n][l] * x[N + n];
        tau = fmax(-lim, fmin(lim, tau * m)); me->a[j] = (d->qpos[7 + j] + (tau + kv * q[l]) / kp - pose[j]) / .5;
    }
}
