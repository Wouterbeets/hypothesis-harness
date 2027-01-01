// virtual kicks: recorded body motion, ball replayed or placed by hand, rolled through MuJoCo with the shoes moving as recorded
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <mujoco/mujoco.h>
enum { W = 142, NX = 114 };
static const char *XML = "<mujoco><option integrator='implicitfast' timestep='0.002' iterations='10' ls_iterations='10'/><worldbody><geom name='floor' type='plane' size='0 0 0.05' contype='5'/>"
"<body name='L' gravcomp='1'><freejoint/><geom type='box' pos='0.035 0 0.01' size='0.095 0.035 0.04' contype='2' conaffinity='0' mass='%s' friction='0.4 0.005 0.0001'/></body>"
"<body name='R' gravcomp='1'><freejoint/><geom type='box' pos='0.035 0 0.01' size='0.095 0.035 0.04' contype='2' conaffinity='0' mass='%s' friction='0.4 0.005 0.0001'/></body>"
"<body name='ball' pos='1 0 0.11'><freejoint/><geom type='sphere' size='0.11' mass='0.43' contype='0' conaffinity='6' condim='6' friction='0.7 0.005 0.003' priority='2'/></body></worldbody></mujoco>";
static mjModel *G, *S; static mjData *g, *s; static int fl, fr; static double q0[64];
static void pose(const float *r, double *q, double *v) {       // record -> full qpos, qvel
    const float *x = r + 1; mju_copy(q, q0, G->nq); mju_zero(v, G->nv); for (int i = 0; i < 7; i++) q[i] = r[115 + i]; for (int i = 0; i < 3; i++) q[22 + i] = r[122 + i]; for (int i = 0; i < 6; i++) v[i] = r[125 + i], v[21 + i] = r[131 + i];
    for (int j = 0; j < 15; j++) { q[7 + j] += .3 * x[22 + j]; v[6 + j] = 3 * x[37 + j]; }
}
typedef struct { double q[2][7], v[2][6]; } Feet;
static Feet F[5 * 40 + 1];
static double Q[6][64], V[6][64];
static void path(const float *r, int K) {       // feet at every 2 ms over K ticks
    for (int k = 0; k <= K; k++) { pose(r + k * W, Q[k], V[k]); if (k) { double d = 0; for (int i = 3; i < 7; i++) d += Q[k][i] * Q[k - 1][i]; if (d < 0) for (int i = 3; i < 7; i++) Q[k][i] *= -1; } }
    double h = .08; for (int k = 0; k < K; k++) for (int n = 0; n < 40 + (k == K - 1); n++) {
        double u = n / 40., u2 = u * u, u3 = u2 * u, a = 2 * u3 - 3 * u2 + 1, b = u3 - 2 * u2 + u, c = -2 * u3 + 3 * u2, e = u3 - u2, a_ = (6 * u2 - 6 * u) / h, b_ = 3 * u2 - 4 * u + 1, c_ = -a_, e_ = 3 * u2 - 2 * u;
        mju_copy(g->qpos, Q[k], G->nq); mju_copy(g->qvel, V[k], G->nv);
        for (int i = 0; i < 3; i++) g->qpos[i] = a * Q[k][i] + b * h * V[k][i] + c * Q[k + 1][i] + e * h * V[k + 1][i], g->qvel[i] = a_ * Q[k][i] + b_ * V[k][i] + c_ * Q[k + 1][i] + e_ * V[k + 1][i];
        for (int i = 3; i < 7; i++) g->qpos[i] = (1 - u) * Q[k][i] + u * Q[k + 1][i]; mju_normalize4(g->qpos + 3); for (int i = 3; i < 6; i++) g->qvel[i] = (1 - u) * V[k][i] + u * V[k + 1][i];
        for (int j = 0; j < 15; j++) { int i = 7 + j, w = 6 + j; g->qpos[i] = a * Q[k][i] + b * h * V[k][w] + c * Q[k + 1][i] + e * h * V[k + 1][w]; g->qvel[w] = a_ * Q[k][i] + b_ * V[k][w] + c_ * Q[k + 1][i] + e_ * V[k + 1][w]; }
        mj_kinematics(G, g); mj_comPos(G, g); mj_comVel(G, g); Feet *o = F + k * 40 + n;
        for (int f = 0; f < 2; f++) { int id = f ? fr : fl; mju_copy(o->q[f], g->xpos + 3 * id, 3); mju_copy(o->q[f] + 3, g->xquat + 4 * id, 4); double z[6]; mj_objectVelocity(G, g, mjOBJ_BODY, id, z, 0); double zl[6]; mj_objectVelocity(G, g, mjOBJ_BODY, id, zl, 1); for (int i = 0; i < 3; i++) o->v[f][i] = z[3 + i], o->v[f][3 + i] = zl[i]; }
    }
}
static void roll(const double *b, const double *bv, int K, double *out, double *outv) {
    mju_zero(s->qacc_warmstart, S->nv); mju_copy(s->qpos + 14, b, 3); s->qpos[17] = 1; s->qpos[18] = s->qpos[19] = s->qpos[20] = 0; mju_copy(s->qvel + 12, bv, 6);
    for (int n = 0; n < 40 * K; n++) { for (int f = 0; f < 2; f++) mju_copy(s->qpos + 7 * f, F[n].q[f], 7), mju_copy(s->qvel + 6 * f, F[n].v[f], 6); mj_step(S, s); }
    mju_copy(out, s->qpos + 14, 3); mju_copy(outv, s->qvel + 12, 6);
}
int main(int c, char **a) {
    char e[500], x[3000]; G = mj_loadXML("/tmp/gw/rh/assets/g1_ball.xml", NULL, e, 500); g = mj_makeData(G); const char *ms = getenv("FM") ? getenv("FM") : "5"; snprintf(x, 3000, XML, ms, ms); FILE *f = fopen("/tmp/l1/vk/s.xml", "w"); fputs(x, f); fclose(f); S = mj_loadXML("/tmp/l1/vk/s.xml", NULL, e, 500); if (!S) { puts(e); return 1; } s = mj_makeData(S);
    fl = mj_name2id(G, mjOBJ_BODY, "left_ankle_roll_link"); fr = mj_name2id(G, mjOBJ_BODY, "right_ankle_roll_link");
    mju_copy(q0, G->key_qpos, G->nq); for (int z = 0; z < 12; z += 6) { q0[7 + z] = -.3; q0[7 + z + 3] = .6; q0[7 + z + 4] = -.3; }
    int make = !strcmp(a[1], "make"), K = 5; FILE *o = make ? fopen(a[2], "wb") : NULL; int per = make ? atoi(a[3]) : 0; srand48(make ? atoi(a[4]) : 1); double se = 0, sv = 0, sz = 0; double x6[6], ps = 0; static double pp[100000]; int n = 0; static double ee[100000]; 
    for (int i = make ? 5 : 2; i < c; i++) {
        f = fopen(a[i], "rb"); fseek(f, 0, SEEK_END); long N = ftell(f) / 4 / W; rewind(f); float *R = malloc(N * W * 4); N = fread(R, 4 * W, N, f); fclose(f);
        for (long k = 1; k + K < N; k++) {
            float *r = R + k * W; if (r[K * W] - r[0] > .08 * K + .3 || r[0] - r[-W] > .5) continue;
            double b[3], v[6], p[3], w[6]; for (int j = 0; j < 3; j++) b[j] = r[122 + j]; for (int j = 0; j < 6; j++) v[j] = r[131 + j];
            if (!make) {
                const float *z = r + K * W; double sp = hypot(v[0], v[1]), dv = hypot(z[131] - v[0], z[132] - v[1]); if (dv < .08 * K * .17 + .15 || hypot(z[122] - b[0], z[123] - b[1]) > 1.5) continue;
                path(r, K); roll(b, v, K, p, w); if (getenv("PT")) { double e = atof(getenv("PT")), th = 6.28 * drand48(), b2[3] = { b[0] + e * cos(th), b[1] + e * sin(th), b[2] }; roll(b2, v, K, p, x6); double z2 = hypot(x6[0] - w[0], x6[1] - w[1]); ps += z2 * z2; pp[n] = z2; } double er = hypot(w[0] - z[131], w[1] - z[132]); se += er * er; sv += dv * dv; if (n < 100000) ee[n] = er; n++; if (n < 12) printf("v0 %.2f %.2f real %.2f %.2f sim %.2f %.2f\n", v[0], v[1], z[131], z[132], w[0], w[1]);
            } else {
                if (drand48() * 100 > 40) continue; path(r, K); double cy, sy, yw = atan2(2 * (r[118] * r[121] + r[119] * r[120]), 1 - 2 * (r[120] * r[120] + r[121] * r[121])); cy = cos(yw); sy = sin(yw);
                for (int m = 0; m < per; m++) {
                    int ft = lrand48() % 2, at = lrand48() % (40 * K); double th = 6.2832 * drand48(), rr = .1 + .2 * sqrt(drand48()); b[0] = F[at].q[ft][0] + .06 * cy + rr * cos(th); b[1] = F[at].q[ft][1] + .06 * sy + rr * sin(th); b[2] = .11;
                    double sp = drand48() < .5 ? 0 : 1.2 * drand48() * drand48(), t2 = 6.2832 * drand48(); v[0] = sp * cos(t2); v[1] = sp * sin(t2); v[2] = 0; v[3] = -v[1] / .11; v[4] = v[0] / .11; v[5] = 0; 
                    // not inside a shoe at the start; if it is moving, it was where it was
                    int in = 0; for (int q = 0; q < 2; q++) { double d[3] = { b[0] - F[0].q[q][0], b[1] - F[0].q[q][1], b[2] - F[0].q[q][2] }, l[3], iq[4]; mju_negQuat(iq, F[0].q[q] + 3); mju_rotVecQuat(l, d, iq); l[0] -= .035; l[2] -= .01; double ex = fmax(0, fabs(l[0]) - .095), ey = fmax(0, fabs(l[1]) - .035), ez = fmax(0, fabs(l[2]) - .04); in |= sqrt(ex * ex + ey * ey + ez * ez) < .109; } if (in) { m--; if (drand48() < .02) break; continue; }
                    roll(b, v, K, p, w); float out[2 + 9]; int fi = i - 5; out[0] = fi; out[1] = k; out[2] = b[0]; out[3] = b[1]; out[4] = v[0]; out[5] = v[1]; out[6] = p[0]; out[7] = p[1]; out[8] = w[0]; out[9] = w[1]; out[10] = p[2]; fwrite(out, 4, 11, o); n++;
                }
            }
        }
        free(R);
    }
    if (!make) { int cmp(const void *x, const void *y) { return (*(double *)x > *(double *)y) - (*(double *)x < *(double *)y); } qsort(ee, n, 8, cmp); if (ps > 0) { qsort(pp, n, 8, cmp); printf("ball moved: rms %.3f median %.3f\n", sqrt(ps / n), pp[n / 2]); } printf("%d kicks: rms error %.3f of %.3f m/s, median %.3f\n", n, sqrt(se / n), sqrt(sv / n), ee[n / 2]); } else printf("%d made\n", n);
}
