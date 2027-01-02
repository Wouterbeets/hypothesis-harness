// onto rest
#include "me.h"
/* l3: turn my parent's V into the wish that pays now. Battery trips are a commitment with hysteresis.
 * The level below hears velocity, not pad_d: say the way home as turn + walk, and keep pad_d alongside for when it learns to listen. */
#ifndef STOP
#define STOP 0.40f
#endif
#ifndef NEED
#define NEED 0.18f
#endif
static int trip;
static float pos(float v) { return isfinite(v) && v > 0 ? v : 0; }
static float lim(float v, float m) { return !isfinite(v) ? 0 : v > m ? m : v < -m ? -m : v; }
void tick(Me *me) {
    const float *x = me->x, *V = me->V; float *a = me->a;
    float wc = pos(V[W_charge]), wp = pos(V[W_pad_d]);
    float ball = pos(V[W_aim_d]) + pos(V[W_holes]) + pos(V[W_ball_d]);              /* paid to play */
    float vel = pos(V[W_vel_x]) + pos(V[W_vel_y]) + pos(V[W_spin_z]);              /* paid to move */
    float c = x[X_charge], pd = x[X_pad_d];
    float need = (ball < 0.05f && vel > 0.05f ? 0.27f : NEED) + 0.035f * pos(pd - 0.5f);
    if (wc > 0.05f) {
        if (c < need) trip = 1;
        if (c > 0.85f) trip = 0;
        if (c < 0.75f && pd < 0.9f && ball > 0) trip = 1;     /* passing by: top up */
    } else trip = 0;
    int idle = ball < 0.05f && vel < 0.05f;                    /* nothing else pays: live on the pad */
    if (wp > 0.5f || (wc > 0.05f && (idle || trip))) {
        float want = wp > 0.5f ? pos(V[G_pad_d]) : 0, b = atan2f(x[X_pad_y], x[X_pad_x]);
        int there = pd < want + STOP;
        a[G_pad_d] = want; a[W_pad_d] = fmaxf(wp, 5);
        a[G_charge] = 1; a[W_charge] = fmaxf(wc, 4);
        a[W_aim_d] = a[W_holes] = a[W_ball_d] = a[W_behind] = a[W_aside] = 0;
        a[G_vel_x] = there ? 0 : 2 * fmaxf(0, cosf(lim(b, 3.2f)));  /* hurry home */
        a[G_vel_y] = 0; a[G_spin_z] = there ? 0 : lim(1.5f * b, 1);
        a[W_vel_x] = a[W_spin_z] = 5; a[W_vel_y] = 0;
    } else {
        a[W_pad_d] = 0;
        if (ball > 0.05f || vel > 0.05f) a[W_charge] = fminf(wc, 0.3f);      /* the battery is my business until I say so */
        if (pos(V[W_vel_x]) > 0.5f && ball < 0.05f) {          /* paid to walk: ask for exactly that (the old dead zone is gone) */
            float g = lim(V[G_vel_x], 3);
            a[G_vel_x] = g;
            a[W_vel_x] = a[W_vel_y] = a[W_spin_z] = 5;
        }
    }
    a[G_down] = 0; a[W_down] = fmaxf(pos(V[W_down]), 1);
}
