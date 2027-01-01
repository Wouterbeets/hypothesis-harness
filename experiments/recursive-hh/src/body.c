#include "hh.h"
#include <math.h>
#include <mujoco/mujoco.h>
#include <stdlib.h>
#include <string.h>

static inline float ache(const Body *b, int i) { return b->time >= b->hurtat ? 1 + b->hurt[i] : 1; }
static inline void due(Body *b) {
    if (b->rain > 0 && b->time >= b->rat) { float j = b->rain * rng_f(&b->rrng), th = 6.2832f * rng_f(&b->rrng); b->push(b, j * cosf(th), j * sinf(th), 0.1f); b->rat = b->time + b->rmin + b->rspan * rng_f(&b->rrng); }
    if (b->pat > 0 && b->time >= b->pat - 1e-5f) { b->pat = 0; static float ps; if (!ps) ps = getenv("HH_PUSH_SECS") ? atof(getenv("HH_PUSH_SECS")) : 0.1f; b->push(b, b->pjx, b->pjy, ps); } }

/* ------------------------------------------------------------------ simple balance model */
typedef struct { Body b; float c[2], v[2], p[2], J[2]; int left; float x[11]; int down; } Lip;
static const char lipx[11][HH_NAME] = { "com_x", "com_y", "vel_x", "vel_y", "foot_x", "foot_y", "down", "gain", "trust", "missrate", "score" };
static const char lipa[5][HH_NAME] = { "cop_x", "cop_y", "goal_x", "goal_y", "goal_yaw" };
static const float *lip_obs(World *w) {
    Lip *s = w->self;
    for (int i = 0; i < 2; i++) { s->x[i] = s->c[i] / 0.1f; s->x[2 + i] = s->v[i] / 0.3f; s->x[4 + i] = s->p[i] / 0.05f; }
    s->x[6] = s->down ? 10 : 0;
    return s->x;
}
static void lip_step(World *w, const float *a) {
    Lip *s = w->self; const float dt = 0.002f, om2 = 12.0f, foot[2] = { 0.10f, 0.05f };
    for (int n = 0; n < s->b.sub; n++) {
    due(&s->b);
    for (int i = 0; i < 2; i++) {
        s->p[i] += 0.2f * (a[i] * ache(&s->b, i) * foot[i] - s->p[i]);       /* the foot takes ~10 ms to respond */
        s->v[i] += dt * om2 * (s->c[i] - s->p[i]);
        if (s->left > 0) s->v[i] += s->J[i];
        s->c[i] += dt * s->v[i];
    }
    if (s->left > 0) s->left--;
    s->b.time += dt;
    }
    if (fabsf(s->c[0]) > 0.35f || fabsf(s->c[1]) > 0.35f) s->down = 1;
}
static int lip_dead(World *w) { return ((Lip *)w->self)->down; }
static void lip_reset(Body *b, uint64_t seed, float n) {
    Lip *s = b->w.self; Rng r = { seed }; s->down = 0; s->left = 0; b->time = b->pat = b->rain = 0;
    for (int i = 0; i < 2; i++) { s->c[i] = n * 0.03f * rng_n(&r); s->v[i] = n * 0.08f * rng_n(&r); s->p[i] = 0; }
}
static void lip_push(Body *b, float jx, float jy, float secs) {
    Lip *s = b->w.self; s->left = (int)(secs / b->tick + 0.5f); if (s->left < 1) s->left = 1;
    s->J[0] = jx / b->mass / s->left; s->J[1] = jy / b->mass / s->left;
}
static Body *lip_open(void) {
    Lip *s = calloc(1, sizeof *s);
    s->b.w = (World){ 11, 7, 2, 0, lipx, lipa, s, lip_obs, lip_step, lip_dead };
    s->b.sub = 1; s->b.tick = 0.002f; s->b.mass = 33.3f; s->b.reset = lip_reset; s->b.push = lip_push;
    return &s->b;
}

/* ------------------------------------------------------------------ Unitree G1 in MuJoCo */
#define NJ 15                    /* 12 leg joints and 3 waist joints are driven; arms hold still */
enum { TASK = 22, NVG = TASK + NJ, CTX = NJ + 6 + 8 + NJ + 6, NXG = NVG + CTX + HH_META, NSP = 23 };   /* NSP: sensors of the golf course, only for rules */
typedef struct {
    Body b; uint64_t born; mjData *d; float x[NXG + NSP]; float last[NJ]; int down, left; float F[2]; Rng noise; double gx, gy, gyaw;
    int foot[2], torso, pelvis;
    int ball, empty; double nq[64], nv[64]; double phase, hx, hy, was; float charge, holes;            /* golf: the hole, last distance ball to hole, battery, holes lately */
} G1;
static mjModel *M; static double q0[64];
static char g1x[NXG + NSP][HH_NAME], g1a[NJ][HH_NAME];

static void g1_feel(G1 *s); static float world_noise(void);
static void g1_look(G1 *s) {
    g1_feel(s);
    mjData *d = s->d; float *x = s->x; memset(x, 0, sizeof s->x);
    const double *R = d->xmat + 9 * s->pelvis, *T = d->xmat + 9 * s->torso;
    double yaw = atan2(R[3], R[0]), c = cos(yaw), sn = sin(yaw);
#define FX(vx, vy) (c * (vx) + sn * (vy))
#define FY(vx, vy) (-sn * (vx) + c * (vy))
    const double *com = d->subtree_com + 3, *cv = d->subtree_linvel + 3;
    double foot[2][3], fv[2][6], load[2] = { 0, 0 }, fh[2][2] = {{0}}, cp[2][2] = {{0}}, tot[2] = { 0, 0 };
    for (int i = 0; i < 2; i++) {
        const double *p = d->xpos + 3 * s->foot[i], *m = d->xmat + 9 * s->foot[i];
        for (int k = 0; k < 3; k++) foot[i][k] = p[k] + 0.035 * m[3 * k];     /* mid-sole */
        mj_objectVelocity(M, d, mjOBJ_BODY, s->foot[i], fv[i], 0);
    }
    for (int i = 0; i < d->ncon; i++) {
        double f[6]; mj_contactForce(M, d, i, f);
        int g = d->contact[i].geom[0], h = d->contact[i].geom[1];
        if (s->ball && (M->geom_bodyid[g] == s->ball || M->geom_bodyid[h] == s->ball)) continue;
        if (M->geom_bodyid[g] && M->geom_bodyid[h]) continue;                  /* a leg against a leg is no floor */
        const double *fr = d->contact[i].frame, *p = d->contact[i].pos;
        for (int k = 0; k < 2; k++) if (M->geom_bodyid[g] == s->foot[k] || M->geom_bodyid[h] == s->foot[k]) {
            load[k] += f[0]; for (int q = 0; q < 2; q++) { fh[k][q] += f[1] * fr[3 + q] + f[2] * fr[6 + q]; cp[k][q] += f[0] * p[q]; }
        }
    }
    double mx = (foot[0][0] + foot[1][0]) / 2, my = (foot[0][1] + foot[1][1]) / 2, mz = fmin(foot[0][2], foot[1][2]);
    double hw = s->b.mass * 9.81 / 2;
    x[0] = (com[2] - mz - 0.66) / 0.1;
    double ux = T[6], uy = T[7];                  /* world up seen from the torso: 0 when upright */
    x[1] = ux / 0.2; x[2] = uy / 0.2;
    x[3] = FX(com[0] - mx, com[1] - my) / 0.1; x[4] = FY(com[0] - mx, com[1] - my) / 0.1;
    x[5] = FX(cv[0], cv[1]) / 0.3; x[6] = FY(cv[0], cv[1]) / 0.3; x[7] = cv[2] / 0.3;
    double w[6]; mj_objectVelocity(M, d, mjOBJ_BODY, s->torso, w, 1);
    x[8] = w[0] / 1.0; x[9] = w[1] / 1.0; x[10] = w[2] / 1.0;
    x[11] = FX(foot[0][0] - foot[1][0], foot[0][1] - foot[1][1]) / 0.2; x[12] = (FY(foot[0][0] - foot[1][0], foot[0][1] - foot[1][1]) - 0.24) / 0.1;
    x[13] = load[0] / hw - 1; x[14] = load[1] / hw - 1;
    if (x[13] > 3) x[13] = 3;
    if (x[14] > 3) x[14] = 3;
    double L = load[0] + load[1];
    for (int q = 0; q < 2; q++) tot[q] = L > 20 ? (cp[0][q] + cp[1][q]) / L - (q ? my : mx) : 0;
    x[15] = FX(tot[0], tot[1]) / 0.1; x[16] = FY(tot[0], tot[1]) / 0.1;      /* where the ground pushes back */
    if (s->b.sport) { s->gx = d->qpos[22]; s->gy = d->qpos[23]; s->gyaw = atan2(s->hy - s->gy, s->hx - s->gx); }      /* the target it was taught to walk to is now the ball */
    double dx = s->gx - com[0], dy = s->gy - com[1], dw = remainder(s->gyaw - yaw, 2 * M_PI);
    x[17] = FX(dx, dy); x[18] = FY(dx, dy); x[19] = dw / 0.5;               /* the target, seen from the body */
    double far = fmax(1, hypot(x[17], x[18]) / 2) * 0.4; x[17] /= far; x[18] /= far;         /* 40 cm is one unit; beyond 2 m it only points the way */
    for (int j = 0; j < NJ; j++) { x[TASK + j] = (d->qpos[7 + j] - q0[7 + j]) / 0.3; x[NVG + j] = d->qvel[6 + j] / 3.0; }
    float *e = x + NVG + NJ;
    e[0] = foot[0][2] / 0.05 - 0.7f; e[1] = foot[1][2] / 0.05 - 0.7f;
    for (int i = 0; i < 2; i++) { e[2 + 2 * i] = FX(fv[i][3], fv[i][4]); e[3 + 2 * i] = FY(fv[i][3], fv[i][4]); }
    for (int i = 0; i < 2; i++) {
        double px = load[i] > 10 ? cp[i][0] / load[i] - foot[i][0] : 0, py = load[i] > 10 ? cp[i][1] / load[i] - foot[i][1] : 0;
        e[6 + 4 * i] = FX(fh[i][0], fh[i][1]) / (0.2 * hw); e[7 + 4 * i] = FY(fh[i][0], fh[i][1]) / (0.2 * hw);
        e[8 + 4 * i] = FX(px, py) / 0.05; e[9 + 4 * i] = FY(px, py) / 0.025;
    }
    memcpy(e + 14, s->last, 4 * NJ); e += 14 + NJ;
    double pw[6]; mj_objectVelocity(M, d, mjOBJ_BODY, s->pelvis, pw, 1);
    for (int i = 0; i < 3; i++) { e[i] = pw[i]; e[3 + i] = -R[6 + i]; }
    for (int i = 0; i < NVG + CTX; i++) { x[i] = x[i] > 10 ? 10 : x[i] < -10 ? -10 : x[i]; float z = s->b.sense + 0.1f * world_noise(); if (z > 0) x[i] += z * rng_n(&s->noise); }
    s->down = com[2] - mz < 0.50 || T[8] < 0.7 || !isfinite(com[2]);
    x[20] = s->down ? 10 : 0;                      /* falling over is a thing a level can see coming */
    if (s->b.sport) {
        float *y = x + NXG; const double *q = d->qpos + 22, *v = d->qvel + 21; double bx = q[0] - com[0], by = q[1] - com[1], hx = s->hx - q[0], hy = s->hy - q[1], hd = hypot(hx, hy) + 1e-6, px = -com[0], py = -com[1], pd = hypot(px, py);
        y[0] = hypot(bx, by); y[1] = FX(v[0], v[1]) / 0.3; y[2] = FY(v[0], v[1]) / 0.3;
        y[3] = FX(hx, hy) / hd; y[4] = FY(hx, hy) / hd; y[5] = hd;
        y[6] = (bx * hx + by * hy) / hd; y[7] = (by * hx - bx * hy) / hd;          /* metres I am behind the ball on the line to the hole, and to the right of that line */
        double pf = fmax(1, pd / 0.8) * 0.4; y[8] = FX(px, py) / pf; y[9] = FY(px, py) / pf; y[10] = pd;
        y[11] = s->charge; y[12] = s->holes;
        for (int i = 0; i < 2; i++) { y[13 + 2 * i] = FX(q[0] - foot[i][0], q[1] - foot[i][1]) / 0.1; y[14 + 2 * i] = FY(q[0] - foot[i][0], q[1] - foot[i][1]) / 0.1; }
        y[17] = q[2] / 0.1 - 1.1; y[18] = FX(hx, hy) / 0.4; y[19] = FY(hx, hy) / 0.4; y[20] = sin(2 * M_PI * s->b.time / 0.8); y[21] = hypot(v[0], v[1]) / 0.3; y[22] = s->b.pace;
        for (int i = 0; i < NSP; i++) y[i] = y[i] > 50 ? 50 : y[i] < -50 ? -50 : y[i];
        if (s->empty) s->down = 1, x[20] = 10;
    }
    x[21] = s->b.pace / 2;                         /* targets reached lately: only a tour has any */
}
/* HH_NOISE=1: sensors as on a real robot, fresh every tick, for rules and C alike. Joint angles 0.01 rad, joint speeds 0.3 rad/s, tilt 0.02 rad, turning 0.1 rad/s, own speed 0.05 m/s, own height 1 cm, place 2 cm; channels 0.1 unit */
static float world_noise(void) { static float z = -1; if (z < 0) z = getenv("HH_NOISE") ? atof(getenv("HH_NOISE")) : 0; return z; }
static void g1_feel(G1 *s) {
    float z = world_noise(); if (z <= 0) return;
    double *q = s->nq, *v = s->nv; memcpy(q, s->d->qpos, 8 * M->nq); memcpy(v, s->d->qvel, 8 * M->nv);
#define ERR(k) (z * (k) * rng_n(&s->noise))
    for (int i = 0; i < 3; i++) { q[i] += ERR(i < 2 ? .02 : .01); v[i] += ERR(.05); v[3 + i] += ERR(.1); q[4 + i] += ERR(.01); }
    mju_normalize4(q + 3); for (int j = 0; j < NJ; j++) { q[7 + j] += ERR(.01); v[6 + j] += ERR(.3); }
}
static const float *g1_obs(World *w) { return ((G1 *)w->self)->x; }
static int g1_dead(World *w) { return ((G1 *)w->self)->down; }
static void g1_reset(Body *b, uint64_t seed, float n);
static void g1_raw(const World *w, double *q, double *v, int *nq, int *nqv, double *t) { const G1 *s = w->self; if (nq) *nq = M->nq, *nqv = M->nv; if (q) { int z = world_noise() > 0; memcpy(q, z ? s->nq : s->d->qpos, 8 * M->nq); memcpy(v, z ? s->nv : s->d->qvel, 8 * M->nv); } if (t) *t = s->b.time; }
static void tour_next(G1 *s) {
    double far = s->b.tour * (0.7 + 0.6 * rng_f(&s->b.trng)), th = s->gyaw + 2.0 * (2 * rng_f(&s->b.trng) - 1); const double *c = s->d->subtree_com + 3;
    s->gx = c[0] + far * cos(th); s->gy = c[1] + far * sin(th); s->gyaw = th;        /* face the way it walks */
}
/* ---- golf with the feet ----
 * Push the ball into the hole; the next hole is 2.5 to 5 m away, inside a 6 m square around the charging pad at the origin.
 * Walking drains the battery in about 80 seconds. Within 60 cm of the pad it charges 10% a second. Empty costs 20 s, and gives back half a charge. */
static void golf_hole(G1 *s) {
    const double *q = s->d->qpos + 22; for (int k = 0; k < 200; k++) { s->hx = 6 * rng_f(&s->b.trng) - 3; s->hy = 6 * rng_f(&s->b.trng) - 3; double z = hypot(s->hx - q[0], s->hy - q[1]); if (z > 2.5 && z < 5) break; }
    s->was = hypot(s->hx - q[0], s->hy - q[1]);
}
static void golf_ball(G1 *s, double x, double y) { double *q = s->d->qpos + 22; q[0] = x; q[1] = y; q[2] = 0.11; q[3] = 1; q[4] = q[5] = q[6] = 0; memset(s->d->qvel + 21, 0, 48); }
static void golf_start(G1 *s) {
    Body *b = &s->b; b->tour = 1; double th = 6.2832 * rng_f(&b->trng), r = 0.8 + rng_f(&b->trng), t2 = 6.2832 * rng_f(&b->trng), *q = s->d->qpos; q[0] = 2 * rng_f(&b->trng) - 1; q[1] = 2 * rng_f(&b->trng) - 1;
    double h[4] = { cos(t2 / 2), 0, 0, sin(t2 / 2) }, z[4]; mju_mulQuat(z, h, q + 3); memcpy(q + 3, z, sizeof z);
    golf_ball(s, q[0] + r * cos(th), q[1] + r * sin(th)); golf_hole(s); s->charge = 0.3f + 0.7f * rng_f(&b->trng); s->empty = 0; s->holes = 0; s->phase = 6.2832 * rng_f(&b->trng); mj_forward(M, s->d); mj_subtreeVel(M, s->d);
}
static void golf_step(G1 *s) {
    Body *b = &s->b; double *q = s->d->qpos + 22, dt = b->sub * b->tick, far = hypot(s->hx - q[0], s->hy - q[1]); const double *c = s->d->subtree_com + 3, *v = s->d->subtree_linvel + 3;
    b->pace *= exp(-dt / 40); s->holes *= exp(-dt / 300); b->score += s->was - far; s->was = far;
    if (far < 0.4) { b->reached++; b->pace += 1; s->holes += 1; golf_hole(s); }
    if (fabs(q[0]) > 5 || fabs(q[1]) > 5) { b->outs++; double th = 6.2832 * rng_f(&b->trng); golf_ball(s, 2.5 * cos(th), 2.5 * sin(th)); s->was = hypot(s->hx - q[0], s->hy - q[1]); }      /* out of bounds: back 2.5 m from the pad */
    s->charge -= dt * (1 / 600.0 + fmin(1, hypot(v[0], v[1]) / 0.6) / 90); if (hypot(c[0], c[1]) < 0.6) s->charge = fmin(1, s->charge + 0.1 * dt);
    if (s->charge <= 0 && !s->empty) s->empty = 1;
}
static void g1_step(World *w, const float *a) {
    G1 *s = w->self; mjData *d = s->d;
    for (int j = 0; j < NJ; j++) { d->ctrl[j] = q0[7 + j] + 0.5 * a[j] * ache(&s->b, j); s->last[j] = a[j]; }
    double *f = d->xfrc_applied + 6 * s->torso;
    for (int n = 0; n < s->b.sub; n++) {
        due(&s->b); f[0] = f[1] = 0; if (s->left > 0) { f[0] = s->F[0]; f[1] = s->F[1]; s->left--; }
        if (s->ball && s->b.wind > 0) { double *g = d->xfrc_applied + 6 * s->ball, th = s->b.time / 480 * 2 * M_PI + s->phase, k = s->b.time > s->b.hurtat ? s->b.wind : 0; g[0] = k * cos(th); g[1] = k * sin(th); }
        mj_step(M, d); s->b.time += s->b.tick;
        while (s->b.film && s->b.time >= s->b.frame) { s->b.trace(&s->b, s->b.film); s->b.frame += 0.02f; }
    }
    mj_kinematics(M, d); mj_comPos(M, d); mj_comVel(M, d); mj_subtreeVel(M, d);
    if (s->b.sport) { if (s->b.tour > 0) golf_step(s); } else if (s->b.tour > 0) {                           /* a tour: every target reached is followed by another, for as long as it lasts */
        Body *b = &s->b; const double *c = d->subtree_com + 3; b->pace *= expf(-b->sub * b->tick / 40);
        if (!s->down && hypot(s->gx - c[0], s->gy - c[1]) < 0.35) { b->reached++; b->pace += 1; tour_next(s); }
    }
    g1_look(s);
    if (s->b.hook) s->b.hook(&s->b);
}
/* someone stands it up again where it fell, which takes 3 seconds */
static void g1_revive(Body *b) {
    G1 *s = b->w.self; float ch = s->charge; double ball[7], hx = s->hx, hy = s->hy, was = s->was; int flat = s->empty; if (s->ball) memcpy(ball, s->d->qpos + 22, sizeof ball); Body k = *b; double gx = s->gx, gy = s->gy, gw = s->gyaw, *q = s->d->qpos, x = q[0], y = q[1], w = atan2(s->gy - y, s->gx - x);
    g1_reset(b, rng_u64(&b->trng), 0.3f); *b = k; if (s->ball) { memcpy(s->d->qpos + 22, ball, sizeof ball); s->hx = hx; s->hy = hy; s->was = was; s->charge = flat ? 0.5f : ch; s->empty = 0; } b->time += flat ? 20 : 3; b->pace *= expf(-(flat ? 20.0f : 3.0f) / 40); if (flat) b->empties++; else b->falls++; s->gx = gx; s->gy = gy; s->gyaw = gw;
    if (b->rat < b->time + 1) b->rat = b->time + 1;
    double h[4] = { cos(w / 2), 0, 0, sin(w / 2) }, r[4]; mju_mulQuat(r, h, q + 3); q[0] = x; q[1] = y; memcpy(q + 3, r, sizeof r);
    mj_forward(M, s->d); mj_subtreeVel(M, s->d); g1_look(s);
}
static void g1_reset(Body *b, uint64_t seed, float n) {
    G1 *s = b->w.self; mjData *d = s->d; Rng r = { seed }; s->noise.s = seed ^ 0x55; s->born = seed;
    mj_resetData(M, d); memcpy(d->qpos, q0, sizeof(double) * M->nq);
    for (int j = 0; j < NJ; j++) { d->qpos[7 + j] += n * 0.04 * rng_n(&r); d->qvel[6 + j] = n * 0.2 * rng_n(&r); }
    double t = n * 0.03; d->qpos[4] = t * rng_n(&r); d->qpos[5] = t * rng_n(&r); mju_normalize4(d->qpos + 3);
    for (int i = 0; i < 3; i++) d->qvel[i] = n * 0.1 * rng_n(&r);
    for (int j = 0; j < M->nu; j++) d->ctrl[j] = q0[7 + j];
    mj_forward(M, d);
    double lo = 1e9; for (int g = 0; g < M->ngeom; g++) if (M->geom_type[g] != mjGEOM_PLANE && M->geom_contype[g] == 1) lo = fmin(lo, d->geom_xpos[3 * g + 2] - M->geom_size[3 * g]);
    d->qpos[2] -= lo; mj_forward(M, d); mj_subtreeVel(M, d);
    memset(s->last, 0, sizeof s->last); s->left = 0; b->time = b->pat = b->rain = b->tour = b->pace = 0; b->reached = b->falls = b->empties = b->outs = 0; b->score = 0; s->empty = 0; s->charge = 1; s->gx = d->subtree_com[3]; s->gy = d->subtree_com[4]; s->gyaw = 0; g1_look(s);
}
static void g1_push(Body *b, float jx, float jy, float secs) { G1 *s = b->w.self; s->left = (int)(secs / b->tick + 0.5f); if (s->left < 1) s->left = 1; s->F[0] = jx / (s->left * b->tick); s->F[1] = jy / (s->left * b->tick); }
const double *g1_pose(void) { return q0; }
static void g1_goal(Body *b, float dx, float dy, float yaw) {
    G1 *s = b->w.self; if (b->sport) { golf_start(s); g1_look(s); return; }
    const double *c = s->d->subtree_com + 3, *R = s->d->xmat + 9 * s->pelvis; double w = atan2(R[3], R[0]);
    s->gx = c[0] + cos(w) * dx - sin(w) * dy; s->gy = c[1] + sin(w) * dx + cos(w) * dy; s->gyaw = w + yaw; g1_look(s);
}
int body_true(const World *w, double *q, double *v, uint64_t *seed) { if (w->raw != g1_raw) return 0; const G1 *s = w->self; memcpy(q, s->d->qpos, 8 * 22); memcpy(v, s->d->qvel, 8 * 21); *seed = s->born; return 22; }
static void g1_trace(Body *b, FILE *f) { G1 *s = b->w.self; fwrite(s->d->qpos, 8, 22, f); if (b->sport && b->film2) { double z[10] = { s->hx, s->hy, b->reached, b->falls, s->d->qpos[22], s->d->qpos[23], s->d->qpos[24], s->charge, b->score, b->empties }; fwrite(z, 8, 10, b->film2); } else if (b->film2) { double z[4] = { s->gx, s->gy, b->reached, b->falls }; fwrite(z, 8, 4, b->film2); } }

static void g1_model(int golf) {
    char err[500]; const char *p = getenv("HH_G1"); if (!p) p = golf ? "assets/g1_ball.xml" : "assets/g1_feet.xml";
    M = mj_loadXML(p, NULL, err, sizeof err); if (!M) { fprintf(stderr, "%s\n", err); exit(1); }
    memcpy(q0, M->key_qpos, sizeof(double) * M->nq);
    static const char *t[TASK] = { "height", "lean_x", "lean_y", "com_x", "com_y", "vel_x", "vel_y", "vel_z", "spin_x", "spin_y", "spin_z", "step_x", "step_y", "load_l", "load_r", "cop_x", "cop_y", "goal_x", "goal_y", "goal_yaw", "down", "pace" };
    static const char *u[14] = { "footz_l", "footz_r", "footvx_l", "footvy_l", "footvx_r", "footvy_r", "fx_l", "fy_l", "copx_l", "copy_l", "fx_r", "fy_r", "copx_r", "copy_r" };
    static const char *m[HH_META] = { "gain", "trust", "missrate", "score" };
    /* knees bent a little, so the legs can push both ways */
    const double k = 0.3; for (int s = 0; s < 12; s += 6) { q0[7 + s] = -k; q0[7 + s + 3] = 2 * k; q0[7 + s + 4] = -k; }
    for (int i = 0; i < TASK; i++) snprintf(g1x[i], HH_NAME, "%s", t[i]);
    for (int j = 0; j < NJ; j++) {
        char n[64]; snprintf(n, sizeof n, "%s", mj_id2name(M, mjOBJ_JOINT, j + 1));
        char *e = strstr(n, "_joint"); if (e) *e = 0;
        char *side = !strncmp(n, "left_", 5) ? "l_" : !strncmp(n, "right_", 6) ? "r_" : "";
        char *base = *side ? strchr(n, '_') + 1 : n;
        snprintf(g1a[j], HH_NAME, "%s%s", side, base);
        snprintf(g1x[TASK + j], HH_NAME, "q.%s%s", side, base); snprintf(g1x[NVG + j], HH_NAME, "dq.%s%s", side, base);
        snprintf(g1x[NVG + NJ + 14 + j], HH_NAME, "last.%s%s", side, base);
    }
    for (int i = 0; i < 14; i++) snprintf(g1x[NVG + NJ + i], HH_NAME, "%s", u[i]);
    static const char *pv[6] = { "pspin_x", "pspin_y", "pspin_z", "pgrav_x", "pgrav_y", "pgrav_z" };
    for (int i = 0; i < 6; i++) snprintf(g1x[NVG + NJ + 14 + NJ + i], HH_NAME, "%s", pv[i]);
    for (int i = 0; i < HH_META; i++) snprintf(g1x[NVG + CTX + i], HH_NAME, "%s", m[i]);
}
static const char *GOLF = "THE SPORT: golf with the feet. Push the ball into the hole by walking against it. Sinking it opens the next hole, 2.5 to 5 m away. Nobody here has played it before: the stack below only knows how to walk to a target, "
    "and that target (goal_x, goal_y, units of 40 cm, forward and left as I see it) is now the ball, and goal_yaw (0.5 rad) turns towards the direction from the ball to the hole. Sensors: ball_d metres from me to the ball; ball_vx ball_vy its speed in my directions and ball_v its size (0.3 m/s); "
    "aim_x aim_y the direction from the ball to the hole in my directions (length 1); aim_d metres from ball to hole; hole_x hole_y the same way but with length, in units of 40 cm; behind: how many metres I stand behind the ball on the line to the hole (negative: I am on the wrong side, between ball and hole); aside: metres I am to the right of that line "
    "(so ball - 0.4 m * aim is the spot to push from); lx ly and rx ry: the ball seen from my left and right foot (10 cm); ball_z its height. "
    "A battery (charge, 0 to 1) lasts about 80 seconds of walking, 10 minutes of standing. The pad is at pad_x pad_y (40 cm, points the way beyond 80 cm), pad_d metres away. Within 0.6 m of it I charge 10% a second. Empty costs 20 s. holes: holes sunk in about the last 5 minutes. stride: the walker's 0.8 s step clock (sine). "
    "The score is metres the ball came nearer to its hole, minus 1 per fall, per minute. The ball leaves the field at 5 m from the pad and is put back 2.5 m from it.";
static Body *g1_open(int golf) {
    if (!M) g1_model(golf);
    G1 *s = calloc(1, sizeof *s); s->d = mj_makeData(M);
    s->foot[0] = mj_name2id(M, mjOBJ_BODY, "left_ankle_roll_link"); s->foot[1] = mj_name2id(M, mjOBJ_BODY, "right_ankle_roll_link");
    s->torso = mj_name2id(M, mjOBJ_BODY, "torso_link"); s->pelvis = mj_name2id(M, mjOBJ_BODY, "pelvis");
    s->b.w = (World){ NXG, NVG, NJ, 0, g1x, g1a, s, g1_obs, g1_step, g1_dead }; s->b.w.raw = g1_raw; s->b.w.xml = getenv("HH_BELIEF") ? getenv("HH_BELIEF") : getenv("HH_G1") ? getenv("HH_G1") : golf ? "assets/g1_ball.xml" : "assets/g1_feet.xml";
    s->b.w.about = "A 33 kg humanoid, 1.3 m tall, that gets shoved. x is forward, y is left, all in the robot's own heading. "
        "Units of 1.0: height 10 cm off the usual, lean 0.2 rad, com (centre of mass relative to the feet) and cop 10 cm, vel 0.3 m/s, spin 1 rad/s, step_x 20 cm between the feet, step_y 10 cm, "
        "load 1 = twice the usual share, pace = targets reached lately (a leaky count over 40 s, halved), goal_x/goal_y (where the target is, seen from me) 40 cm, goal_yaw 0.5 rad, q 0.3 rad, dq 3 rad/s. down is 10 when it has fallen. "
        "The bottom level leans on an injected walking controller that steps at 1.25 Hz and obeys a wished speed: g.vel_x * w.vel_x (same for vel_y, spin_z), up to about 2.7, 1.7 and 1.0 units. With no wished speed it brakes to a standstill. "
        "An injected stander holds still very well but only survives small shoves.";
    if (golf) {
        static const char *y[NSP] = { "ball_d", "ball_vx", "ball_vy", "aim_x", "aim_y", "aim_d", "behind", "aside", "pad_x", "pad_y", "pad_d", "charge", "holes", "lx", "ly", "rx", "ry", "ball_z", "hole_x", "hole_y", "stride", "ball_v", "lately" };
        for (int i = 0; i < NSP; i++) snprintf(g1x[NXG + i], HH_NAME, "%s", y[i]);
        static char all[4000]; snprintf(all, sizeof all, "%s\n\n%s", GOLF, s->b.w.about); s->b.w.about = all; s->b.w.naux = NSP; s->b.sport = 1; s->ball = mj_name2id(M, mjOBJ_BODY, "ball"); hh_words = 1; s->hx = 3;
    }
    s->b.sub = 1; s->b.tick = M->opt.timestep; s->b.mass = M->body_subtreemass[1]; s->b.reset = g1_reset; s->b.push = g1_push; s->b.trace = g1_trace; s->b.goal = g1_goal; s->b.revive = g1_revive;
    return &s->b;
}
Body *kitchen_open(int stack);               /* src/kitchen.c */
Body *body_open(const char *n) { return !strcmp(n, "kitchen") ? kitchen_open(0) : !strcmp(n, "stack") ? kitchen_open(1) : !strcmp(n, "lip") ? lip_open() : !strcmp(n, "g1") ? g1_open(0) : !strcmp(n, "golf") ? g1_open(1) : NULL; }
