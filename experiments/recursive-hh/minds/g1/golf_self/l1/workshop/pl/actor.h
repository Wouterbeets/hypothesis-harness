#include <unistd.h>
static float P(const char *n, float d) { const char *s = getenv(n); return s ? atof(s) : d; }
// what the actor sees: 51 numbers about the game, 55 about my body, my last wishes
static void see(const St *s, float *o) { val_in(s, o); double c = cos(s->yaw), z = sin(s->yaw); o[46] = -(c * s->hx + z * s->hy) / 3; o[47] = -(-z * s->hx + c * s->hy) / 3; for (int i = 0; i < NS; i++) o[51 + i] = clf(s->S[i], -4, 4); for (int i = 0; i < 3; i++) o[106 + i] = s->cp[i]; for (int i = 0; i < 109; i++) o[i] = clf((o[i] - MU[i]) / SD[i], -5, 5); }
void tick(Me *me) {
    static int init; static St st; static Mem m; static float r[142], rp[142], acp[3], XP, nz[3], ho[3]; static int nl, HOLD; const float *x = me->x; float *a = me->a; const double *q = me->qpos, *v = me->qvel; int n = 0;
    if (!init) { init = 1; XP = P("XP", 0); HOLD = P("HOLD", 5); rs_ ^= (unsigned long long)getpid() * 2654435761ull; for (int i = 0; i < 9; i++) ru(); }
    memcpy(rp, r, sizeof r); memcpy(rp + 137, acp, 12);
    r[n++] = me->t; for (int i = 0; i < 114; i++) r[n++] = x[i]; for (int i = 0; i < 7; i++) r[n++] = q[i]; for (int i = 0; i < 3; i++) r[n++] = q[22 + i]; for (int i = 0; i < 6; i++) r[n++] = v[i]; for (int i = 0; i < 6; i++) r[n++] = v[21 + i]; r[140] = m.mode;
    m.svx += .2f * (x[X_vel_x] * .3f - m.svx); m.svy += .2f * (x[X_vel_y] * .3f - m.svy); st_rec(&st, r, rp); float w[3]; pol(&st, &m, &TH0, w);       // the old golfer still decides when to charge, and walks there
    if (!m.mode && me->n > 2) { if (me->n % HOLD == 0) { float o[128], y[4]; see(&st, o); net2(W_pi, 109, PH, 3, o, y); ho[0] = clf(y[0], -2, VXM); ho[1] = clf(y[1], -VYM, VYM); ho[2] = clf(y[2], -1, 1); } w[0] = ho[0] * .3f; w[1] = ho[1] * .3f; w[2] = ho[2]; }
    if (XP > 0) { if (nl-- <= 0) { nl = 2 + ru() * 12; int g = ru() < .5f; for (int i = 0; i < 3; i++) nz[i] = g * rn() * XP * (i < 2 ? 1 : 1.6f); } for (int i = 0; i < 3; i++) w[i] += nz[i]; w[0] = clf(w[0], -.75f, VXM * .3f + .05f); w[1] = clf(w[1], -VYM * .3f - .05f, VYM * .3f + .05f); w[2] = clf(w[2], -1, 1); }
    float to[3]; slew(acp, w, to); memcpy(acp, to, 12);
    static const int up[] = { G_height, G_lean_x, G_lean_y, G_com_x, G_com_y }; for (int i = 0; i < 5; i++) a[up[i]] = 0, a[up[i] + me->nv] = 1;
    a[G_vel_x] = to[0]; a[W_vel_x] = 1; a[G_vel_y] = to[1]; a[W_vel_y] = 1; a[G_spin_z] = to[2]; a[W_spin_z] = 1;
    { static FILE *f; if (!f && getenv("REC")) { char p[200]; sprintf(p, "%s_%d", getenv("REC"), getpid()); f = fopen(p, "wb"); } if (f) { memcpy(r + 137, to, 12); r[140] = m.mode; r[141] = 0; fwrite(r, 4, 142, f); if (me->n % 64 == 0) fflush(f); } }
}
