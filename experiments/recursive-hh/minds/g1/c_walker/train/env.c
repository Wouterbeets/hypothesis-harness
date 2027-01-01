#include <mujoco/mujoco.h>
#include <math.h>
#include <stdio.h>
#include <omp.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define NJ 15
#define NO 70
#define NC 5   /* extra for the critic */
static int SUB = 10;
typedef struct { mjData *d; uint64_t s; double tx, ty, tyaw, cap, vx, vy, wz; int mode; double tcmd, tpush, tl, tglitch; int pushleft, glitch; double F[2]; float sg[NJ]; float last[NJ], cmd[3]; double air[2]; int con[2]; float side; double t, tmax; double sincepush, J; int reachedflag; } Env;
static mjModel *M; static double q0[64]; static Env *E; static int N; static int foot[2], torso; double Jmax = 10; double W[24]; static double pushed[12], fell[12]; static double terms[24]; static double floorz;
static double U(Env *e) { e->s += 0x9E3779B97F4A7C15ull; uint64_t z = e->s; z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull; z = (z ^ (z >> 27)) * 0x94D049BB133111EBull; z ^= z >> 31; return (z >> 11) * (1.0 / 9007199254740992.0); }
static double G(Env *e) { return sqrt(-2 * log(U(e) + 1e-12)) * cos(6.283185307 * U(e)); }
static double yawof(const mjData *d) { const double *R = d->xmat + 9; return atan2(R[3], R[0]); }
static void newcmd(Env *e) {
    const double *c = e->d->subtree_com + 3; double r = U(e), yaw = yawof(e->d); e->tcmd = e->t + 3 + 6 * U(e);
    if (r < 0.7) { e->mode = 0; double a = 6.2831853 * U(e), D = U(e) < .25 ? 0 : 1.6 * U(e); e->tx = c[0] + D * cos(a); e->ty = c[1] + D * sin(a); e->tyaw = U(e) < .5 ? yaw : yaw + 0.8 * G(e); e->cap = 0.35 + 0.45 * U(e) * U(e) * 2 * .7; }
    else { e->mode = 1; e->vx = 0.8 * (2 * U(e) - 1); e->vy = 0.5 * (2 * U(e) - 1); e->wz = U(e) < .5 ? 0 : 1.6 * U(e) - .8; e->tyaw = yaw; if (U(e) < .2) e->vx = e->vy = 0; }
}
static void command(Env *e) {
    double yaw = yawof(e->d), cy = cos(yaw), sy = sin(yaw); const double *c = e->d->subtree_com + 3;
    if (e->mode == 0) { double dx = e->tx - c[0], dy = e->ty - c[1], fx = .9 * (cy * dx + sy * dy), fy = .9 * (-sy * dx + cy * dy); e->cmd[0] = fmax(-e->cap, fmin(e->cap, fx)); double k = fmin(.5, e->cap); e->cmd[1] = fmax(-k, fmin(k, fy)); }
    else { e->tyaw += e->wz * .02; e->cmd[0] = e->vx; e->cmd[1] = e->vy; }
    double w = remainder(e->tyaw - yaw, 2 * M_PI); e->cmd[2] = fmax(-1, fmin(1, w));
}
static void feet(const mjData *d, double p[2][3], double v[2][3], int *con) {
    for (int i = 0; i < 2; i++) { const double *x = d->xpos + 3 * foot[i], *m = d->xmat + 9 * foot[i]; for (int k = 0; k < 3; k++) p[i][k] = x[k] + .035 * m[3 * k]; double w[6]; mj_objectVelocity(M, d, mjOBJ_BODY, foot[i], w, 0); for (int k = 0; k < 3; k++) v[i][k] = w[3 + k]; con[i] = 0; }
    for (int i = 0; i < d->ncon; i++) for (int k = 0; k < 2; k++) if (d->contact[i].dist < 0 && (M->geom_bodyid[d->contact[i].geom[0]] == foot[k] || M->geom_bodyid[d->contact[i].geom[1]] == foot[k])) con[k] = 1;
}
/* shared with the reflex: obs from state */
static void observe(const mjData *d, const float *cmd, const float *last, float side, float *o) {
    const double *R = d->xmat + 9, *c = d->subtree_com + 3, *cv = d->subtree_linvel + 3; double yaw = atan2(R[3], R[0]), cy = cos(yaw), sy = sin(yaw), p[2][3], v[2][3]; int con[2]; feet(d, p, v, con); int k = 0;
#define FX(a, b) (cy * (a) + sy * (b))
#define FY(a, b) (-sy * (a) + cy * (b))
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
static void crit(Env *e, float *o) { o[0] = e->pushleft > 0 ? .02 * e->F[0] : 0; o[1] = e->pushleft > 0 ? .02 * e->F[1] : 0; double y = yawof(e->d), a = o[0], b = o[1]; o[0] = cos(y) * a + sin(y) * b; o[1] = -sin(y) * a + cos(y) * b; o[2] = e->pushleft * .2 / SUB; o[3] = 3 * e->air[0]; o[4] = 3 * e->air[1]; }
static void refresh(mjData *d) { mj_kinematics(M, d); mj_comPos(M, d); mj_comVel(M, d); mj_subtreeVel(M, d); }
static void reset(Env *e) {
    mjData *d = e->d; mj_resetData(M, d); memcpy(d->qpos, q0, 8 * M->nq); double n = 1.5 * U(e);
    for (int j = 0; j < NJ; j++) { d->qpos[7 + j] += n * .06 * G(e); d->qvel[6 + j] = n * .4 * G(e); e->last[j] = 0; e->sg[j] = 1; }
    for (int i = 0; i < 3; i++) d->qvel[i] = n * .2 * G(e);
    d->qpos[4] = n * .03 * G(e); d->qpos[5] = n * .03 * G(e); mju_normalize4(d->qpos + 3); double y = 6.2831853 * U(e), h[4] = { cos(y / 2), 0, 0, sin(y / 2) }, z[4]; mju_mulQuat(z, h, d->qpos + 3); memcpy(d->qpos + 3, z, sizeof z);
    mj_kinematics(M, d); double lo = 1e9; for (int g = 0; g < M->ngeom; g++) if (M->geom_type[g] != mjGEOM_PLANE && M->geom_contype[g] == 1) lo = fmin(lo, d->geom_xpos[3 * g + 2] - M->geom_size[3 * g]);
    d->qpos[2] -= lo; mj_forward(M, d); refresh(d); e->t = 0; e->tmax = 20; e->pushleft = 0; e->glitch = 0; e->tpush = .5 + 3 * U(e); e->tglitch = 6 * U(e) * 3; e->sincepush = 1e9; e->air[0] = e->air[1] = 0; e->con[0] = e->con[1] = 1; e->side = U(e) < .5 ? -1 : 1; newcmd(e); command(e);
}
void env_init(const char *xml, int n, int seed) {
    char err[500]; M = mj_loadXML(xml, NULL, err, 500); if (!M) { puts(err); exit(1); } SUB = (int)(.02 / M->opt.timestep + .5); N = n; E = calloc(n, sizeof *E); memcpy(q0, M->key_qpos, 8 * M->nq); for (int s = 0; s < 12; s += 6) q0[7 + s] = -.3, q0[10 + s] = .6, q0[11 + s] = -.3;
    foot[0] = mj_name2id(M, mjOBJ_BODY, "left_ankle_roll_link"); foot[1] = mj_name2id(M, mjOBJ_BODY, "right_ankle_roll_link"); torso = mj_name2id(M, mjOBJ_BODY, "torso_link");
#pragma omp parallel for schedule(static)
    for (int i = 0; i < n; i++) { E[i].d = mj_makeData(M); E[i].s = seed * 1000003ull + i * 7919; reset(E + i); E[i].t = 0; E[i].tmax = 1 + 19 * U(E + i); }
}
void env_obs(float *o, float *c) {
#pragma omp parallel for schedule(static)
    for (int i = 0; i < N; i++) { observe(E[i].d, E[i].cmd, E[i].last, E[i].side, o + i * NO); crit(E + i, c + i * NC); }
}
/* o_next and critic extras after reset where done; done: 1 fell, 2 time's up (last obs in ot) */
void env_step(const float *act, float *o, float *c, float *rew, uint8_t *done, float *ot, float *ct) {
    double T[24] = {0};
#pragma omp parallel for schedule(static) reduction(+:T[:24])
    for (int i = 0; i < N; i++) {
        Env *e = E + i; mjData *d = e->d; const float *a = act + i * NJ; float ac[NJ]; double bad[NJ]; double tq = 0, over = 0, jv = 0;
        for (int j = 0; j < NJ; j++) { ac[j] = fmaxf(-1, fminf(1, a[j])); over += (a[j] - ac[j]) * (a[j] - ac[j]); }
        if (e->t >= e->tpush) { double J = Jmax * (U(e) < .5 ? .5 + .5 * U(e) : U(e)), th = 6.2831853 * U(e); if (U(e) < .05) J *= 1.2; if (U(e) < .3) th = yawof(d) + 3.14159265 + 1.4 * (U(e) - .5); e->pushleft = 5 * SUB; e->F[0] = J * cos(th) / .1; e->F[1] = J * sin(th) / .1; e->tpush = e->t + 2.5 + 3.5 * U(e); e->sincepush = 0; e->J = J; int b = (int)(J / 5); if (b > 11) b = 11;
#pragma omp atomic
            pushed[b] += 1; }
        if (e->t >= e->tglitch) { e->glitch = 1 + (U(e) < .3); for (int j = 0; j < NJ; j++) e->sg[j] = U(e) < .15 ? -1 : 1; e->tglitch = e->t + 4 + 10 * U(e); }
        for (int j = 0; j < NJ; j++) d->ctrl[j] = q0[7 + j] + .5 * ac[j] * (e->glitch ? e->sg[j] : 1);
        /* the harness's own correction of actions misfires after a shove: one tick in five arrives wrong */
        int wrong = U(e) < .4 * (e->sincepush < 1.2 ? .9 : .25), half = U(e) < .5; if (wrong) for (int j = 0; j < NJ; j++) bad[j] = U(e) < .5 ? .25 * G(e) : 0;
        double *f = d->xfrc_applied + 6 * torso;
        for (int n = 0; n < SUB; n++) {
            if (n == SUB / 2 && e->glitch) { if (--e->glitch == 0) for (int j = 0; j < NJ; j++) d->ctrl[j] = q0[7 + j] + .5 * ac[j]; }
            if (wrong && !e->glitch && (n == 0 || n == SUB / 2)) for (int j = 0; j < NJ; j++) d->ctrl[j] = q0[7 + j] + .5 * fmax(-1, fmin(1, ac[j] + (half == (n == 0) ? bad[j] : 0)));
            f[0] = f[1] = 0; if (e->pushleft > 0) { f[0] = e->F[0]; f[1] = e->F[1]; e->pushleft--; } mj_step(M, d); for (int j = 0; j < NJ; j++) tq += d->actuator_force[j] * d->actuator_force[j] / SUB; }
        refresh(d); e->t += .02; e->sincepush += .02;
        const double *TT = d->xmat + 9 * torso, *R = d->xmat + 9, *cm = d->subtree_com + 3, *cv = d->subtree_linvel + 3; double p[2][3], v[2][3]; int con[2]; feet(d, p, v, con);
        double mz = fmin(p[0][2], p[1][2]), h = cm[2] - mz; int down = h < .5 || TT[8] < .7 || !isfinite(h);
        double yaw = yawof(d), cy = cos(yaw), sy = sin(yaw), vx = FX(cv[0], cv[1]), vy = FY(cv[0], cv[1]), ex = vx - e->cmd[0], ey = vy - e->cmd[1], ev = ex * ex + ey * ey; double sp = hypot(e->cmd[0], e->cmd[1]), r[24] = {0};
        int still = sp < .12 && fabs(e->cmd[2]) < .15 && e->sincepush > 1.5;
        r[0] = W[0];
        r[1] = W[1] * exp(-ev / .1); r[2] = -W[2] * sqrt(ev);
        r[3] = -W[3] * fabs(e->cmd[2]); r[4] = -W[4] * (TT[6] * TT[6] + TT[7] * TT[7] + .5 * (R[6] * R[6] + R[7] * R[7]));
        r[5] = -W[5] * (d->qvel[3] * d->qvel[3] + d->qvel[4] * d->qvel[4]); r[6] = -W[6] * (h - .66) * (h - .66);
        double dr = 0, qd = 0; for (int j = 0; j < NJ; j++) { dr += (ac[j] - e->last[j]) * (ac[j] - e->last[j]); double z = d->qpos[7 + j] - q0[7 + j]; qd += z * z * (j == 1 || j == 2 || j == 7 || j == 8 || j >= 12 ? 3 : 1); jv += d->qvel[6 + j] * d->qvel[6 + j]; }
        r[7] = -W[7] * dr; r[8] = -W[8] * tq - W[8] * .3 * jv; r[9] = -W[9] * qd * (still ? 3 : 1) ; r[10] = -W[10] * over;
        for (int k = 0; k < 2; k++) { if (con[k]) { r[11] -= W[11] * fmin(2, hypot(v[k][0], v[k][1])); if (!e->con[k] && !still) r[12] += W[12] * (fmin(e->air[k], .4) - .2) ; if (!e->con[k] && still) r[13] -= W[13]; e->air[k] = 0; } else { e->air[k] += .02; if (still) r[13] -= W[13] * .1; } e->con[k] = con[k]; }
        /* the legs of this model pass through each other; a real body's do not */
        double fx = FX(p[0][0] - p[1][0], p[0][1] - p[1][1]), fy = FY(p[0][0] - p[1][0], p[0][1] - p[1][1]); if (fy < .13 && fabs(fx) < .2) r[14] = -W[14] * fmin(.3, .13 - fy); else if (fy < .0) r[14] = -W[14] * fmin(.3, -fy) * .5;
        if (!con[0] && !con[1]) r[15] = -W[15];
        r[16] = -W[16] * cv[2] * cv[2]; if (down) r[17] = -W[17];
        double s = 0; for (int k = 0; k < 24; k++) { if (!isfinite(r[k])) r[k] = 0; if (k != 17) r[k] *= .02 * 5; s += r[k]; T[k] += r[k]; } rew[i] = s; T[23] += sqrt(ev);
        memcpy(e->last, ac, sizeof ac); done[i] = 0;
        if (e->t >= e->tcmd) { newcmd(e); if (U(e) < .3) e->side = -e->side; }
        command(e);
        if (down) { if (e->sincepush < 2.5) { int b = (int)(e->J / 5); if (b > 11) b = 11;
#pragma omp atomic
                fell[b] += 1; } done[i] = 1; reset(e); }
        else if (e->t >= e->tmax) { done[i] = 2; observe(d, e->cmd, e->last, e->side, ot + i * NO); crit(e, ct + i * NC); reset(e); }
        observe(d, e->cmd, e->last, e->side, o + i * NO); crit(e, c + i * NC);
    }
    for (int k = 0; k < 24; k++) terms[k] += T[k] / N;
}
void env_stats(double *a, double *b, double *t) { memcpy(a, pushed, sizeof pushed); memcpy(b, fell, sizeof fell); memcpy(t, terms, sizeof terms); memset(pushed, 0, sizeof pushed); memset(fell, 0, sizeof fell); memset(terms, 0, sizeof terms); }
void env_set(double j, const double *w) { Jmax = j; memcpy(W, w, sizeof W); }
