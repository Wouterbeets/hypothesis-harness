#include <mujoco/mujoco.h>
#include <math.h>
#include <stdio.h>
#include <omp.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define NJ 15
#define NO 73
#define NT 70
#define NV 78
#include "bel.h"
#define NC 5   /* extra for the critic */
static int SUB = 10;
typedef struct { mjData *d; uint64_t s; double tx, ty, tyaw, cap, vx, vy, wz; int mode; double tcmd, tpush, tl, tglitch; int pushleft, glitch; double F[2]; float sg[NJ]; float last[NJ], cmd[3]; double air[2]; int con[2]; float side; double t, tmax; double sincepush, J; double z, psecs; int quiet, m, kind; Bel b; double zq[32], zv[32]; double cn[3], tcn; double Fl[2]; } Env;
static double QZ; void env_q(double z) { QZ = z; }
enum { NM = 16 }; static mjModel *M, *MM[NM];static float *LR, *LU; static int *LI; static long LN, LC; static double q0[64]; static Env *E; static int N; static int foot[2], torso; double Jmax = 10; double W[24]; static double pushed[12], fell[12]; static double terms[24]; static double quietfell, cleanfell;
static double U(Env *e) { e->s += 0x9E3779B97F4A7C15ull; uint64_t z = e->s; z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull; z = (z ^ (z >> 27)) * 0x94D049BB133111EBull; z ^= z >> 31; return (z >> 11) * (1.0 / 9007199254740992.0); }
static double G(Env *e) { return sqrt(-2 * log(U(e) + 1e-12)) * cos(6.283185307 * U(e)); }
static double yawof(const mjData *d) { const double *R = d->xmat + 9; return atan2(R[3], R[0]); }
static double Pvar = .3;
static void newcmd(Env *e) {
    const double *c = e->d->subtree_com + 3; double r = U(e), yaw = yawof(e->d); e->tcmd = e->t + 3 + 6 * U(e);
    if (e->quiet) { e->mode = 0; double a = 6.2831853 * U(e), D = e->t > 0 ? (U(e) < .5 ? 0 : .8 * U(e)) : (U(e) < .5 ? 0 : .25 * U(e)); e->tx = c[0] + D * cos(a); e->ty = c[1] + D * sin(a); e->tyaw = yaw + .15 * G(e); e->cap = .5; e->tcmd = 1e9; return; }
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
    for (int i = 0; i < d->ncon; i++) for (int k = 0; k < 2; k++) if (d->contact[i].dist < 0 && M->geom_bodyid[d->contact[i].geom[0]] * M->geom_bodyid[d->contact[i].geom[1]] == 0 && (M->geom_bodyid[d->contact[i].geom[0]] == foot[k] || M->geom_bodyid[d->contact[i].geom[1]] == foot[k])) con[k] = 1;
}
/* shared with the reflex: obs from state */
static void observe_(const mjData *d, const float *cmd, const float *last, float side, float *o) {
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
static void sense(Env *e) { const mjData *d = e->d; double z = e->z, *q = e->zq, *v = e->zv; memcpy(q, d->qpos, 8 * 22); memcpy(v, d->qvel, 8 * 21);
    for (int i = 0; i < 3; i++) { q[i] += z * (i < 2 ? .02 : .01) * G(e); v[i] += z * .05 * G(e); v[3 + i] += z * .1 * G(e); q[4 + i] += z * .01 * G(e); } mju_normalize4(q + 3); for (int j = 0; j < NJ; j++) { q[7 + j] += z * .01 * G(e); v[6 + j] += z * .3 * G(e); } }
static void seen(Env *e, float *o, float *c);
static void refresh(mjData *d) { mj_kinematics(M, d); mj_comPos(M, d); mj_collision(M, d); mj_comVel(M, d); mj_subtreeVel(M, d); }
static void seen(Env *e, float *o, float *c) {       /* what the policy sees, and what the critic knows */
    float cm[3]; for (int i = 0; i < 3; i++) cm[i] = e->cmd[i] + (e->z > 0 ? e->cn[i] : 0);
    const mjData *d = e->z > 0 ? e->b.d : e->d; double y = yawof(d), F0 = e->z > 0 ? e->b.F[0] : e->Fl[0], F1 = e->z > 0 ? e->b.F[1] : e->Fl[1];
    observe_(d, cm, e->last, e->side, o); o[70] = (cos(y) * F0 + sin(y) * F1) / 200; o[71] = (-sin(y) * F0 + cos(y) * F1) / 200; o[72] = e->z;
    observe_(e->d, e->cmd, e->last, e->side, c); crit(e, c + NT); c[75] = e->z; c[76] = e->glitch * .2; c[77] = e->quiet; }
/* one tick of belief */
static void believe(Env *e, const double *ctrl) {
    float r[NR], u[NR]; double cs[2]; bel_predict(M, &e->b, torso, ctrl, SUB / 2); sense(e); bel_innov(&e->b, e->zq, e->zv, r, cs); mjData *d = e->b.d; double p[2][3], v[2][3]; int con[2];
    con[0] = con[1] = 0; for (int i = 0; i < d->ncon; i++) for (int k = 0; k < 2; k++) if (d->contact[i].dist < 0 && M->geom_bodyid[d->contact[i].geom[0]] * M->geom_bodyid[d->contact[i].geom[1]] == 0 && (M->geom_bodyid[d->contact[i].geom[0]] == foot[k] || M->geom_bodyid[d->contact[i].geom[1]] == foot[k])) con[k] = 1; (void)p; (void)v;
    int c = con[0] + 2 * con[1]; if (LC && e->kind == 0) { bel_diff(d->qpos, d->qvel, e->d->qpos, e->d->qvel, cs[0], cs[1], u); int on = e->pushleft > 0; double a = on ? e->F[0] : 0, b = on ? e->F[1] : 0; u[42] = (cs[0] * a + cs[1] * b) / 100; u[43] = (-cs[1] * a + cs[0] * b) / 100; long n;
#pragma omp atomic capture
        n = LN++;
        if (n < LC) { memcpy(LR + n * NR, r, sizeof r); memcpy(LU + n * NR, u, sizeof u); LI[3 * n] = c; LI[3 * n + 1] = bel_zone(e->z); LI[3 * n + 2] = (int)(1e6 * bel_gate(r, e->z)); } }
    bel_correct(M, &e->b, r, cs, e->z, c, e->zq, e->zv);
}
static void reset(Env *e) {
    mjData *d = e->d; mj_resetData(M, d); memcpy(d->qpos, q0, 8 * M->nq); double n = 1.5 * U(e); { double r = U(e); e->z = r < .35 ? 0 : r < .45 ? .15 + .45 * U(e) : r < .85 ? .6 + .8 * U(e) : 1.4 + .6 * U(e); } e->quiet = 1; e->z = QZ; e->kind = U(e) < Pvar ? 1 + (int)(U(e) * (NM - 1)) : 0;
    if (U(e) < .3) { double w = .25 * (U(e) - .2), f = .2 * (U(e) - .5); d->qpos[8] += w; d->qpos[14] -= w; d->qpos[12] -= w; d->qpos[18] += w; d->qpos[7] += f; d->qpos[11] -= f; d->qpos[13] -= f; d->qpos[17] += f; n += .5; }       /* an odd stance */
    for (int j = 0; j < NJ; j++) { d->qpos[7 + j] += n * .06 * G(e); d->qvel[6 + j] = n * .4 * G(e); e->last[j] = 0; e->sg[j] = 1; }
    for (int i = 0; i < 3; i++) d->qvel[i] = n * .2 * G(e);
    d->qpos[4] = n * .03 * G(e); d->qpos[5] = n * .03 * G(e); mju_normalize4(d->qpos + 3); double y = 6.2831853 * U(e), h[4] = { cos(y / 2), 0, 0, sin(y / 2) }, z[4]; mju_mulQuat(z, h, d->qpos + 3); memcpy(d->qpos + 3, z, sizeof z);
    mj_kinematics(M, d); double lo = 1e9; for (int g = 0; g < M->ngeom; g++) if (M->geom_type[g] != mjGEOM_PLANE && M->geom_contype[g] == 1) lo = fmin(lo, d->geom_xpos[3 * g + 2] - M->geom_size[3 * g]);
    d->qpos[2] -= lo; mj_forward(M, d); refresh(d); e->t = 0; e->tmax = 400; e->pushleft = 0; e->glitch = 0; e->tpush = .5 + 3 * U(e); e->tglitch = 6 * U(e) * 3; e->sincepush = 1e9; e->air[0] = e->air[1] = 0; e->con[0] = e->con[1] = 1; e->side = U(e) < .5 ? -1 : 1; newcmd(e); command(e); if (e->quiet) e->tpush = 1e9, e->tglitch = 1e9;  e->cn[0] = e->cn[1] = e->cn[2] = 0; e->tcn = 0; e->Fl[0] = e->Fl[1] = 0;
    if (e->z > 0) { sense(e); mju_zero(e->b.d->xfrc_applied, 6 * M->nbody); e->b.d->time = 0; bel_start(M, &e->b, e->zq, e->zv); mj_forward(M, e->b.d); refresh(e->b.d); }
}
void env_init(const char *xml, int n, int seed) {
    char err[500]; M = mj_loadXML(xml, NULL, err, 500); if (!M) { puts(err); exit(1); } SUB = (int)(.02 / M->opt.timestep + .5); N = n; E = calloc(n, sizeof *E); bel_naive(); { Env t = { .s = 4242 }; for (int i = 0; i < NM; i++) { mjModel *m = MM[i] = mj_copyModel(NULL, M); if (!i) continue; int tb = mj_name2id(M, mjOBJ_BODY, "torso_link");        /* bodies that are not quite what I think */
        double a = 1 + (.5 * U(&t) - .15); m->body_mass[tb] *= a; for (int k = 0; k < 3; k++) { m->body_inertia[3 * tb + k] *= a; m->body_ipos[3 * tb + k] += .03 * (U(&t) - .5); } for (int b = 1; b < M->nbody; b++) if (b != tb) { double c = .9 + .2 * U(&t); m->body_mass[b] *= c; for (int k = 0; k < 3; k++) m->body_inertia[3 * b + k] *= c; }
        double f = .6 + .8 * U(&t); for (int g = 0; g < M->ngeom; g++) m->geom_friction[3 * g] *= f; for (int j = 0; j < M->nu; j++) { double c = .9 + .2 * U(&t); m->actuator_gainprm[j * mjNGAIN] *= c; m->actuator_biasprm[j * mjNBIAS + 1] *= c; }
        mjData *w = mj_makeData(m); mj_setConst(m, w); mj_deleteData(w); } } memcpy(q0, M->key_qpos, 8 * M->nq); for (int s = 0; s < 12; s += 6) q0[7 + s] = -.3, q0[10 + s] = .6, q0[11 + s] = -.3;
    foot[0] = mj_name2id(M, mjOBJ_BODY, "left_ankle_roll_link"); foot[1] = mj_name2id(M, mjOBJ_BODY, "right_ankle_roll_link"); torso = mj_name2id(M, mjOBJ_BODY, "torso_link");
#pragma omp parallel for schedule(static)
    for (int i = 0; i < n; i++) { E[i].d = mj_makeData(M); E[i].b.d = mj_makeData(M); E[i].s = seed * 1000003ull + i * 7919; reset(E + i); E[i].t = 0;  }
}
void env_obs(float *o, float *c) {
#pragma omp parallel for schedule(static)
    for (int i = 0; i < N; i++) { seen(E + i, o + i * NO, c + i * NV); }
}
/* o_next and critic extras after reset where done; done: 1 fell, 2 time's up (last obs in ot) */
void env_step(const float *act, float *o, float *c, float *rew, uint8_t *done, float *ot, float *ct) {
    double T[24] = {0};
#pragma omp parallel for schedule(static) reduction(+:T[:24])
    for (int i = 0; i < N; i++) {
        Env *e = E + i; mjData *d = e->d; const float *a = act + i * NJ; float ac[NJ]; double bad[NJ]; double tq = 0, over = 0, jv = 0;
        for (int j = 0; j < NJ; j++) { ac[j] = fmaxf(-1, fminf(1, a[j])); over += (a[j] - ac[j]) * (a[j] - ac[j]); }
        if (e->t >= e->tpush) { double J = Jmax * (U(e) < .5 ? .5 + .5 * U(e) : U(e)), th = 6.2831853 * U(e); if (U(e) < .05) J *= 1.2; if (U(e) < .3) th = yawof(d) + 3.14159265 + 1.4 * (U(e) - .5); double ps = U(e) < .7 ? .1 : .06 + .4 * U(e) * U(e); e->pushleft = ps / M->opt.timestep; e->F[0] = J * cos(th) / ps; e->F[1] = J * sin(th) / ps; e->tpush = e->t + 2.5 + 3.5 * U(e); e->sincepush = 0; if (e->quiet) e->tpush = e->t + 20 + 60 * U(e); e->J = J; int b = (int)(J / 5); if (b > 11) b = 11;
#pragma omp atomic
            pushed[b] += 1; }
        if (e->t >= e->tglitch) { e->glitch = 1 + (U(e) < .3); if (e->z > 0) e->glitch = 1 + 16 * U(e) * U(e); double one = U(e) < .5 ? .07 : .15; for (int j = 0; j < NJ; j++) e->sg[j] = U(e) < one ? (U(e) < .3 ? .6 * U(e) : -1) : 1; e->tglitch = e->t + 4 + 10 * U(e); }
        for (int j = 0; j < NJ; j++) d->ctrl[j] = q0[7 + j] + .5 * ac[j] * (e->glitch ? e->sg[j] : 1);
        /* the harness's own correction of actions misfires after a shove: one tick in five arrives wrong */
        int wrong = U(e) < .15 * (e->sincepush < 1.2 ? .9 : .25), half = U(e) < .5; if (wrong) for (int j = 0; j < NJ; j++) bad[j] = U(e) < .5 ? .25 * G(e) : 0;
        double *f = d->xfrc_applied + 6 * torso, was[NJ]; const mjModel *T_ = MM[e->kind];
        for (int n = 0; n < SUB; n++) {
            if (n == SUB / 2 && e->glitch) { if (--e->glitch == 0) for (int j = 0; j < NJ; j++) d->ctrl[j] = q0[7 + j] + .5 * ac[j]; }
            if (wrong && !e->glitch && (n == 0 || n == SUB / 2)) for (int j = 0; j < NJ; j++) d->ctrl[j] = q0[7 + j] + .5 * fmax(-1, fmin(1, ac[j] + (half == (n == 0) ? bad[j] : 0)));
            if (n == 0 || n == SUB / 2) { e->Fl[0] = e->Fl[1] = 0; for (int j = 0; j < NJ; j++) was[j] = e->glitch ? q0[7 + j] + .5 * ac[j] : d->ctrl[j]; }
            f[0] = f[1] = 0; if (e->pushleft > 0) { e->Fl[0] = f[0] = e->F[0]; e->Fl[1] = f[1] = e->F[1]; e->pushleft--; } mj_step(T_, d); if (e->z > 0 && (n == SUB / 2 - 1 || n == SUB - 1)) believe(e, was); for (int j = 0; j < NJ; j++) tq += d->actuator_force[j] * d->actuator_force[j] / SUB; }
        refresh(d); if (e->z > 0) refresh(e->b.d); e->t += .02; if (e->z > 0 && e->t >= e->tcn) { e->tcn = e->t + .08; e->cn[0] = .05 * e->z * G(e); e->cn[1] = .05 * e->z * G(e); e->cn[2] = .02 * e->z * G(e); } e->sincepush += .02;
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
        if (still) { double mx = FX(.5 * (p[0][0] + p[1][0]) - cm[0], .5 * (p[0][1] + p[1][1]) - cm[1]), my = FY(.5 * (p[0][0] + p[1][0]) - cm[0], .5 * (p[0][1] + p[1][1]) - cm[1]); r[18] = -W[18] * (mx * mx + my * my + .3 * fx * fx + (fy - .22) * (fy - .22)); }
        r[16] = -W[16] * cv[2] * cv[2]; if (down) r[17] = -W[17];
        double s = 0; for (int k = 0; k < 24; k++) { if (!isfinite(r[k])) r[k] = 0; if (k != 17) r[k] *= .02 * 5; s += r[k]; T[k] += r[k]; } rew[i] = s; T[23] += sqrt(ev);
        memcpy(e->last, ac, sizeof ac); done[i] = 0;
        if (e->t >= e->tcmd) { newcmd(e); if (U(e) < .3) e->side = -e->side; }
        command(e);
        if (down) { if (e->quiet) { 
#pragma omp atomic
 quietfell += 1; } else if (e->z == 0) { 
#pragma omp atomic
 cleanfell += 1; } if (e->sincepush < 2.5) { int b = (int)(e->J / 5); if (b > 11) b = 11;
#pragma omp atomic
                fell[b] += 1; } done[i] = 1; reset(e); }
        else if (e->t >= e->tmax) { done[i] = 2; seen(e, ot + i * NO, ct + i * NV); reset(e); }
        seen(e, o + i * NO, c + i * NV);
    }
    for (int k = 0; k < 24; k++) terms[k] += T[k] / N;
}
void env_stats(double *a, double *b, double *t) { memcpy(a, pushed, sizeof pushed); memcpy(b, fell, sizeof fell); memcpy(t, terms, sizeof terms); t[20] = quietfell; t[21] = cleanfell; quietfell = cleanfell = 0; t[22] = 0; for (int i = 0; i < N; i++) t[22] += E[i].b.lost, E[i].b.lost = 0; memset(pushed, 0, sizeof pushed); memset(fell, 0, sizeof fell); memset(terms, 0, sizeof terms); }
void env_set(double j, const double *w) { Jmax = j; memcpy(W, w, sizeof W); }

void env_log(float *r, float *u, int *i, long cap) { LR = r; LU = u; LI = i; LC = cap; LN = 0; }
long env_logged(void) { return LN < LC ? LN : LC; }
void env_K(const float *k) { memcpy(BK, k, sizeof BK); }
void env_getK(float *k) { memcpy(k, BK, sizeof BK); }
void env_var(double p) { Pvar = p; }
void env_worlds(double *z, int *quiet) { for (int i = 0; i < N; i++) z[i] = E[i].z, quiet[i] = E[i].quiet; }

void env_put(int i, const double *q, const double *v, const float *last, double gx, double gy, double gw, int side) { Env *e = E + i; mjData *d = e->d; mju_copy(d->qpos, q, 22); mju_copy(d->qvel, v, 21); mju_zero(d->qacc_warmstart, 21); for (int j = 0; j < NJ; j++) { e->last[j] = last[j]; d->ctrl[j] = q0[7 + j] + .5 * last[j]; }
    mj_forward(M, d); refresh(d); double y = yawof(d); const double *c = d->subtree_com + 3; e->tx = c[0] + cos(y) * gx - sin(y) * gy; e->ty = c[1] + sin(y) * gx + cos(y) * gy; e->tyaw = y + gw; e->side = side; e->t = 1; e->sincepush = 1e9; command(e); if (e->z > 0) { sense(e); bel_start(M, &e->b, e->zq, e->zv); mj_forward(M, e->b.d); refresh(e->b.d); } }
