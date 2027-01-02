// onto rest
#define LEAD 0
#define CONE 9
#define VPUSH 2.0

/* l2 steering: turn whatever V my parent pays for into a walk (vel_x + spin_z) that the level below really obeys.
 * Modes come only from me->V: a wished velocity, the pad, the ball-to-hole line, or keep still. The battery is a constraint on all of them. */
#include "me.h"
#ifndef R0
#define R0 0.55      /* radius at which I circle the ball, m */
#endif
#ifndef KA
#define KA 2.0       /* how strongly I swing out to get behind the ball */
#endif
#ifndef VMAX
#define VMAX 3.2
#endif
#ifndef VPUSH
#define VPUSH 2.7
#endif
#ifndef FULL
#define FULL 0.92
#endif
#ifndef RES
#define RES 0.14
#endif
#ifndef VCIRC
#define VCIRC 2.0
#endif
#ifndef EPS
#define EPS 0.3
#endif
#ifndef LEAD
#define LEAD 1.0
#endif
#ifndef CONE
#define CONE 0.5
#endif
static float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }
static float wrap(float a) { return remainderf(a, 2 * (float)M_PI); }
static int charging, side; static float ivx;
/* turn to bearing e (rad, left positive) and walk there */
static void go(float *vx, float *wz, float e, float v, float spin) {
    e = wrap(e - 0.25f * spin);                       /* where it will be once my wish has arrived */
    *wz = clampf(e / 0.64f, -1, 1); float c = cosf(e); *vx = fabsf(e) > 1.0f ? 0 : v * clampf(1.6f * c - 0.6f, 0, 1);
}
void tick(Me *me) {
    const float *x = me->x, *V = me->V; float *a = me->a;
    float bd = x[X_ball_d], bb = atan2f(x[X_goal_y], x[X_goal_x]), ab = atan2f(x[X_aim_y], x[X_aim_x]);      /* bearings of ball, and of the hole as seen from the ball */
    float pd = x[X_pad_d], pb = atan2f(x[X_pad_y], x[X_pad_x]), ch = x[X_charge], sp = x[X_spin_z];
    float wvel = fmaxf(V[W_vel_x], fmaxf(V[W_vel_y], V[W_spin_z])), wgolf = fmaxf(V[W_holes], fmaxf(V[W_aim_d], V[W_ball_d])), wpad = V[W_pad_d], wch = V[W_charge];
    int vel = wvel > 0.3f && wvel >= V[W_aim_d] && wvel >= wpad, pad = !vel && wpad > 0.5f && wpad >= V[W_aim_d], golf = !vel && !pad && wgolf > 0.05f;
    /* battery: enough left to walk home? */
    float need = RES + 0.022f * pd;
    if (ch < need || (wch > 0.3f && golf && pd < 0.9f && ch < 0.65f)) charging = 1;
    if (ch > FULL) charging = 0;
    int home = pad || (charging && !(vel && pd > 30)) || (!vel && !golf && wch > 0.3f);
    float vx = 0, wz = 0;
    if (home) {
        if (pd < 0.3f) { vx = EPS; wz = 0; }
        else {
            float e = pb;
            /* walk round the ball, not through it */
            if (bd < 0.8f && bd < pd + 0.2f) { float d = wrap(pb - bb), off = bd < 0.45f ? 1.5f : asinf(0.45f / bd) + 0.1f; if (fabsf(d) < off) e = bb + (d >= 0 ? off : -off); }
            go(&vx, &wz, e, pd < 0.8f ? 2.0f : VMAX, sp);
        }
    } else if (vel) {
        float want = V[W_vel_x] > 0.05f ? V[G_vel_x] : 0; ivx = clampf(ivx + 0.15f * (want - x[X_vel_x]), -1, 1.5f);
        vx = fabsf(want) < 0.05f ? EPS : want * 1.0f + 1.0f * (want > 0 ? 1 : -1) + ivx;
        wz = V[W_spin_z] > 0.05f ? V[G_spin_z] : 0;
        if (wch > 0.3f && fabsf(wz) < 0.05f && want > 0.2f && pd > 0.5f) wz += clampf(0.5f * wrap(pb), -0.35f, 0.35f);        /* a wide curve that keeps crossing the pad */
    } else if (golf) {
        /* where the ball will be when I get there: it loses about 0.15 m/s every second */
        float bx = bd * cosf(bb), by = bd * sinf(bb), hx = bx + x[X_aim_d] * cosf(ab), hy = by + x[X_aim_d] * sinf(ab), sv = 0.3f * x[X_ball_v];
        if (LEAD > 0 && sv > 0.02f) { float T = fminf(LEAD * bd / 0.45f, fminf(3, sv / 0.15f)), k = 0.3f * (T - 0.5f * 0.15f * T * T / sv); bx += k * x[X_ball_vx]; by += k * x[X_ball_vy]; }
        bd = hypotf(bx, by); bb = atan2f(by, bx); ab = atan2f(hy - by, hx - bx);
        float d = wrap(bb - ab), lim = bd < R0 ? 1.57f + 1.2f * (R0 - bd) / R0 : asinf(R0 / bd);
        if (V[W_holes] < 0.05f && V[W_aim_d] < 0.05f) d = 0;
        if (fabsf(d) > 2.6f) { if (!side) side = d > 0 ? 1 : -1; d = side * fabsf(d); } else side = 0;
        float e = bb + clampf(KA * d, -lim, lim);
        go(&vx, &wz, e, bd < 1.0f && fabsf(d) > CONE ? VCIRC : bd < 0.8f ? VPUSH : VMAX, sp);
    } else vx = EPS;
    /* what I hand down: the walk, and only those of my parent's wishes that this walk serves */
    a[G_vel_x] = vx; a[W_vel_x] = 1; a[G_spin_z] = wz; a[W_spin_z] = 1; a[G_vel_y] = 0; a[W_vel_y] = 0.3f; a[G_down] = 0; a[W_down] = fmaxf(1, V[W_down]);
    if (home) { a[W_holes] = a[W_aim_d] = a[W_ball_d] = 0; a[G_pad_d] = 0; a[W_pad_d] = fmaxf(2, wpad); }
    for (int i = 0; i < me->na; i++) if (!isfinite(a[i])) a[i] = 0;
}
