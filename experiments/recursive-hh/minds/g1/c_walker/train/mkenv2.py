s=open('/tmp/w/env.c').read()
def R(a,b,n=1):
    global s
    assert s.count(a)>=1,a[:60]
    s=s.replace(a,b) if n==0 else s.replace(a,b,n)
R('#define NO 70','#define NO 73\n#define NT 70\n#define NV 78')
R('#define NC 5','#include "bel.h"\n#define NC 5')
R('double sincepush, J; int reachedflag; } Env;','double sincepush, J; double z, psecs; int quiet, m, kind; Bel b; double zq[32], zv[32]; double cn[3], tcn; double Fl[2]; } Env;')
R('static mjModel *M;','enum { NM = 16 }; static mjModel *M, *MM[NM];static float *LR, *LU; static int *LI; static long LN, LC;')
R('static void observe(const mjData *d, const float *cmd, const float *last, float side, float *o)','static void observe_(const mjData *d, const float *cmd, const float *last, float side, float *o)')
R('o[k++] = con[0]; o[k++] = con[1]; for (int i = 0; i < 3; i++) o[k++] = 2 * cmd[i];','o[k++] = con[0]; o[k++] = con[1]; for (int i = 0; i < 3; i++) o[k++] = 2 * cmd[i];')
# sensing
R('static void refresh(mjData *d)','''static void sense(Env *e) { const mjData *d = e->d; double z = e->z, *q = e->zq, *v = e->zv; memcpy(q, d->qpos, 8 * 22); memcpy(v, d->qvel, 8 * 21);
    for (int i = 0; i < 3; i++) { q[i] += z * (i < 2 ? .02 : .01) * G(e); v[i] += z * .05 * G(e); v[3 + i] += z * .1 * G(e); q[4 + i] += z * .01 * G(e); } mju_normalize4(q + 3); for (int j = 0; j < NJ; j++) { q[7 + j] += z * .01 * G(e); v[6 + j] += z * .3 * G(e); } }
static void seen(Env *e, float *o, float *c);
static void refresh(mjData *d)''')
R('static void refresh(mjData *d) { mj_kinematics(M, d); mj_comPos(M, d); mj_comVel(M, d); mj_subtreeVel(M, d); }','''static void refresh(mjData *d) { mj_kinematics(M, d); mj_comPos(M, d); mj_collision(M, d); mj_comVel(M, d); mj_subtreeVel(M, d); }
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
}''')
# crit must come before seen: move
i=s.index('static void crit(');j=s.index('\n',i);cr=s[i:j+1];s=s[:i]+s[j+1:]
R('static void sense(Env *e)',cr+'static void sense(Env *e)')
# contact with floor only
R("""for (int i = 0; i < d->ncon; i++) for (int k = 0; k < 2; k++) if (d->contact[i].dist < 0 && (M->geom""","""for (int i = 0; i < d->ncon; i++) for (int k = 0; k < 2; k++) if (d->contact[i].dist < 0 && M->geom_bodyid[d->contact[i].geom[0]] * M->geom_bodyid[d->contact[i].geom[1]] == 0 && (M->geom""")
# commands for quiet lives
R('if (r < 0.7) {','if (e->quiet) { e->mode = 0; double a = 6.2831853 * U(e), D = e->t > 0 ? (U(e) < .5 ? 0 : .8 * U(e)) : (U(e) < .5 ? 0 : .25 * U(e)); e->tx = c[0] + D * cos(a); e->ty = c[1] + D * sin(a); e->tyaw = yaw + .15 * G(e); e->cap = .5; e->tcmd = e->t + 20 + 200 * U(e); return; }\n    if (r < 0.7) {')
# reset
R('mjData *d = e->d; mj_resetData(M, d); memcpy(d->qpos, q0, 8 * M->nq); double n = 1.5 * U(e);','''mjData *d = e->d; mj_resetData(M, d); memcpy(d->qpos, q0, 8 * M->nq); double n = 1.5 * U(e); { double r = U(e); e->z = r < .35 ? 0 : r < .45 ? .15 + .45 * U(e) : r < .85 ? .6 + .8 * U(e) : 1.4 + .6 * U(e); } e->quiet = U(e) < .25; e->kind = U(e) < Pvar ? 1 + (int)(U(e) * (NM - 1)) : 0;
    if (U(e) < .3) { double w = .25 * (U(e) - .2), f = .2 * (U(e) - .5); d->qpos[8] += w; d->qpos[14] -= w; d->qpos[12] -= w; d->qpos[18] += w; d->qpos[7] += f; d->qpos[11] -= f; d->qpos[13] -= f; d->qpos[17] += f; n += .5; }       /* an odd stance */''')
R('static void newcmd(Env *e) {','static double Pvar = .3;\nstatic void newcmd(Env *e) {')
R('e->tmax = 20;','e->tmax = e->quiet ? 120 : 20;')
R('newcmd(e); command(e);\n}','''newcmd(e); command(e); if (e->quiet) e->tpush = 1e9, e->tglitch = 1e9; if (e->quiet && U(e) < .2) e->tpush = 30 * U(e); e->cn[0] = e->cn[1] = e->cn[2] = 0; e->tcn = 0; e->Fl[0] = e->Fl[1] = 0;
    if (e->z > 0) { sense(e); mju_zero(e->b.d->xfrc_applied, 6 * M->nbody); e->b.d->time = 0; bel_start(M, &e->b, e->zq, e->zv); mj_forward(M, e->b.d); refresh(e->b.d); }
}''')
R('N = n; E = calloc(n, sizeof *E);','''N = n; E = calloc(n, sizeof *E); bel_naive(); { Env t = { .s = 4242 }; for (int i = 0; i < NM; i++) { mjModel *m = MM[i] = mj_copyModel(NULL, M); if (!i) continue; int tb = mj_name2id(M, mjOBJ_BODY, "torso_link");        /* bodies that are not quite what I think */
        double a = 1 + (.5 * U(&t) - .15); m->body_mass[tb] *= a; for (int k = 0; k < 3; k++) { m->body_inertia[3 * tb + k] *= a; m->body_ipos[3 * tb + k] += .03 * (U(&t) - .5); } for (int b = 1; b < M->nbody; b++) if (b != tb) { double c = .9 + .2 * U(&t); m->body_mass[b] *= c; for (int k = 0; k < 3; k++) m->body_inertia[3 * b + k] *= c; }
        double f = .6 + .8 * U(&t); for (int g = 0; g < M->ngeom; g++) m->geom_friction[3 * g] *= f; for (int j = 0; j < M->nu; j++) { double c = .9 + .2 * U(&t); m->actuator_gainprm[j * mjNGAIN] *= c; m->actuator_biasprm[j * mjNBIAS + 1] *= c; }
        mjData *w = mj_makeData(m); mj_setConst(m, w); mj_deleteData(w); } }''')
R('E[i].d = mj_makeData(M);','E[i].d = mj_makeData(M); E[i].b.d = mj_makeData(M);')
R('observe(E[i].d, E[i].cmd, E[i].last, E[i].side, o + i * NO); crit(E + i, c + i * NC);','seen(E + i, o + i * NO, c + i * NV);')
# pushes: length
R('e->pushleft = 5 * SUB; e->F[0] = J * cos(th) / .1; e->F[1] = J * sin(th) / .1;','double ps = U(e) < .7 ? .1 : .06 + .4 * U(e) * U(e); e->pushleft = ps / M->opt.timestep; e->F[0] = J * cos(th) / ps; e->F[1] = J * sin(th) / ps;')
R("e->sincepush = 0; e->J = J;","e->sincepush = 0; if (e->quiet) e->tpush = e->t + 20 + 60 * U(e); e->J = J;")
R("e->glitch = 1 + (U(e) < .3); for (int j = 0; j < NJ; j++) e->sg[j] = U(e) < .15 ? -1 : 1;","e->glitch = 1 + (U(e) < .3); if (e->z > 0) e->glitch = 1 + 16 * U(e) * U(e); double one = U(e) < .5 ? .07 : .15; for (int j = 0; j < NJ; j++) e->sg[j] = U(e) < one ? (U(e) < .3 ? .6 * U(e) : -1) : 1;")
R("U(e) < .4 * (e->sincepush < 1.2 ? .9 : .25)","U(e) < .15 * (e->sincepush < 1.2 ? .9 : .25)")
R("double *f = d->xfrc_applied + 6 * torso;","double *f = d->xfrc_applied + 6 * torso, was[NJ]; const mjModel *T_ = MM[e->kind];")
R("f[0] = f[1] = 0; if (e->pushleft > 0) { f[0] = e->F[0]; f[1] = e->F[1]; e->pushleft--; } mj_step(M, d);","""if (n == 0 || n == SUB / 2) { e->Fl[0] = e->Fl[1] = 0; for (int j = 0; j < NJ; j++) was[j] = e->glitch ? q0[7 + j] + .5 * ac[j] : d->ctrl[j]; }
            f[0] = f[1] = 0; if (e->pushleft > 0) { e->Fl[0] = f[0] = e->F[0]; e->Fl[1] = f[1] = e->F[1]; e->pushleft--; } mj_step(T_, d); if (e->z > 0 && (n == SUB / 2 - 1 || n == SUB - 1)) believe(e, was);""")
R("refresh(d); e->t += .02;","refresh(d); if (e->z > 0) refresh(e->b.d); e->t += .02; if (e->z > 0 && e->t >= e->tcn) { e->tcn = e->t + .08; e->cn[0] = .05 * e->z * G(e); e->cn[1] = .05 * e->z * G(e); e->cn[2] = .02 * e->z * G(e); }")
R("r[16] = -W[16] * cv[2] * cv[2];","""if (still) { double mx = FX(.5 * (p[0][0] + p[1][0]) - cm[0], .5 * (p[0][1] + p[1][1]) - cm[1]), my = FY(.5 * (p[0][0] + p[1][0]) - cm[0], .5 * (p[0][1] + p[1][1]) - cm[1]); r[18] = -W[18] * (mx * mx + my * my + .3 * fx * fx + (fy - .22) * (fy - .22)); }
        r[16] = -W[16] * cv[2] * cv[2];""")
R("observe(d, e->cmd, e->last, e->side, ot + i * NO); crit(e, ct + i * NC); reset(e);","seen(e, ot + i * NO, ct + i * NV); reset(e);")
R("observe(d, e->cmd, e->last, e->side, o + i * NO); crit(e, c + i * NC);","seen(e, o + i * NO, c + i * NV);")
R("if (down) { if","if (down) { if (e->quiet) { \n#pragma omp atomic\n quietfell += 1; } else if (e->z == 0) { \n#pragma omp atomic\n cleanfell += 1; } if")
R("static double floorz;","static double quietfell, cleanfell;")
R("memset(pushed, 0, sizeof pushed);","t[20] = quietfell; t[21] = cleanfell; quietfell = cleanfell = 0; t[22] = 0; for (int i = 0; i < N; i++) t[22] += E[i].b.lost, E[i].b.lost = 0; memset(pushed, 0, sizeof pushed);")
s+='''
void env_log(float *r, float *u, int *i, long cap) { LR = r; LU = u; LI = i; LC = cap; LN = 0; }
long env_logged(void) { return LN < LC ? LN : LC; }
void env_K(const float *k) { memcpy(BK, k, sizeof BK); }
void env_getK(float *k) { memcpy(k, BK, sizeof BK); }
void env_var(double p) { Pvar = p; }
void env_worlds(double *z, int *quiet) { for (int i = 0; i < N; i++) z[i] = E[i].z, quiet[i] = E[i].quiet; }
'''
open('/tmp/w/env2.c','w').write(s)
