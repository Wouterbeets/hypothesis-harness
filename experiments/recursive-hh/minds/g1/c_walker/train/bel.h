/* My guess of where my body really is, when the sensors lie a little. Each tick (10 ms): simulate the last tick from my last guess (I know what I sent),
 * compare with the sensors, and move the guess towards them by a learned linear rule u = K r. K depends on which feet are down and on whether I am being shoved.
 * r, u: place 3, tilt 3, joints 15, speed 3, turning 3, joint speeds 15, shove 2 (100 N). Place, speed and shove in my own heading frame. */
enum { NR = 44 };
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
/* before anything is learned */
static void bel_naive(void) { for (int z = 0; z < 3; z++) for (int c = 0; c < 4; c++) for (int g = 0; g < 2; g++) for (int i = 0; i < NR; i++) { memset(BK[z][c][g][i], 0, sizeof BK[z][c][g][i]); BK[z][c][g][i][i] = i < 21 ? .15 : i < 24 ? (g ? .5 : .2) : i < 27 ? .2 : i < 42 ? .1 : .7; if (i >= 42) BK[z][c][g][i][i - 21] = g ? 10 : 1; } }
