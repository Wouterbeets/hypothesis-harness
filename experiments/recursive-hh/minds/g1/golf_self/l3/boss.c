// onto rest
// Boss: l2 obeys a V now, so I hand it the V that brings my parent what it wants, which is not always the V my parent wrote.
//  golf and "stay near X": the holes pay more than the pad, drop the pad.   ball away from the hole: go to the hole side, then roll it, charge in between, stop when far enough.
//  speeds: l2 gives a fixed share of what it is asked; ask for more until the average is right.   anything else: passed on.
#include "me.h"
#define want(c, gv, wv) (me->a[G_##c] = (gv), me->a[W_##c] = (wv))
static int hun, done; static float in[3], av[3], last[3]; static int nn[3];
static float miss(float d) { return 2 * (sqrtf(1 + d * d) - 1); }
static void clear(Me *me) { want(ball_d, 0, 0); want(aim_d, 0, 0); want(holes, 0, 0); want(charge, 1, 0); want(pad_d, 0, 0); want(ball_v, 0, 0); want(behind, 0, 0); want(aside, 0, 0); want(vel_x, 0, 0); want(vel_y, 0, 0); want(spin_z, 0, 0); want(down, 0, 1); }
/* walk myself: metres forward and left within my tick, asked as speeds. l2 alone can stand for minutes half a metre from where it should be */
static void go(Me *me, float dx, float dy) { clear(me); float gx = dx / 1.5f, gy = dy / 1.5f * 1.6f; want(vel_x, fmaxf(-1.5f, fminf(2, gx)), 1); want(vel_y, fmaxf(-1.6f, fminf(1.6f, gy)), 1); want(spin_z, 0, 0.3f); }
static int stuck; static float was_d;
/* d: metres still missing. 1 when it has not become less for two of my ticks */
static int slow(float d) { if (stuck >= 2) return 1; stuck = d > was_d - 0.12f ? stuck + 1 : 0; was_d = d; return stuck >= 2; }     /* once slow, I lead until it is there */
static void to_pad(Me *me) {
    const float *x = me->x; clear(me); want(pad_d, 0, 5); if (x[X_pad_d] < 0.5f) { stuck = 0; was_d = 9; return; }
    if (slow(x[X_pad_d])) { float f = 0.4f * fmaxf(1, x[X_pad_d] / 0.8f); go(me, f * x[X_pad_x], f * x[X_pad_y]); }
}
static void to_holeside(Me *me) {
    const float *x = me->x; clear(me); want(behind, -0.4f, 3); want(aside, 0, 1); want(ball_d, 0, 1);
    float ax = x[X_aim_x], ay = x[X_aim_y], f = 0.4f * fmaxf(1, x[X_ball_d] / 2), bx = f * x[X_goal_x], by = f * x[X_goal_y], s = x[X_aside] > 0 ? 1 : -1;     /* right of the line when aside > 0 */
    float tx = bx + 0.5f * ax, ty = by + 0.5f * ay;
    if (slow(hypotf(tx, ty))) { if (x[X_behind] > -0.1f && fabsf(x[X_aside]) < 0.45f) tx = bx + 0.15f * ax + 0.7f * s * ay, ty = by + 0.15f * ay - 0.7f * s * ax; go(me, tx, ty); }
}
void tick(Me *me) {
    const float *x = me->x, *V = me->V; float c = x[X_charge];
    int speed = V[W_vel_x] > 0 || V[W_vel_y] > 0 || V[W_spin_z] > 0;
    int golf = V[W_holes] > 0 && V[G_holes] > x[X_holes] + 0.5f && !(V[W_aim_d] > 0 && V[G_aim_d] > 2);
    int away = !golf && V[W_aim_d] > 0 && V[G_aim_d] > 2.5f;
    if (c < 0.25f) hun = 1;
    if (c > 0.9f) hun = 0;
    if (golf && !speed) {
        static int low; if (c < 0.1f + 0.02f * x[X_pad_d]) low = 1;
        if (c > 0.6f) low = 0;
        if (low) { to_pad(me); return; }         /* rarely: l2 looks after the battery by itself when charge is asked */
        if (V[W_pad_d] > 0 && 20 * V[W_holes] > V[W_pad_d] * miss(2.1f - V[G_pad_d])) want(pad_d, 0, 0);
        return;
    }
    if (away && !speed) {
        float far = x[X_aim_d], g = V[G_aim_d]; if (far > g - 0.5f) done = 1; if (far < g - 0.9f) done = 0;
        clear(me);
        static int back; if (far > g + 1.2f) back = 1; if (far < g + 0.6f) back = 0;
        if (back && !hun) { want(holes, 50, 5); want(aim_d, 0, 1); want(charge, 1, 1); return; }       /* rolled too far: a little golf */
        if (hun || done) { to_pad(me); if (done && !hun) want(ball_v, 0, 1); return; }
        if (x[X_ball_d] < 1.2f && x[X_behind] < -0.1f) { want(ball_v, fmaxf(1, fminf(3, 1.5f * (g - far))), 3); want(ball_d, 0, 1); want(aside, 0, 1); stuck = 0; was_d = 9; }
        else to_holeside(me);
        return;
    }
    if (!speed && V[W_pad_d] > 0 && V[G_pad_d] < 0.5f && V[W_ball_d] + V[W_aim_d] + V[W_behind] + V[W_aside] + V[W_ball_v] + V[W_holes] <= 0) { to_pad(me); return; }
    if (speed) {
        static const int G[3] = { G_vel_x, G_vel_y, G_spin_z }, W[3] = { W_vel_x, W_vel_y, W_spin_z }, X[3] = { X_vel_x, X_vel_y, X_spin_z }; static const float k[3] = { 1, 1.9f, 1.4f }, top[3] = { 2.7f, 2.5f, 2 };
        for (int i = 0; i < 3; i++) if (V[W[i]] > 0) {
            float g = V[G[i]]; if (g != last[i]) in[i] = 0, last[i] = g, nn[i] = 0;
            if (nn[i]++ > 1 && x[X_down] < 5) in[i] += 0.06f * (g - x[X[i]]);
            in[i] = fmaxf(-0.8f, fminf(0.8f, in[i])); me->a[G[i]] = fmaxf(-top[i], fminf(top[i], k[i] * g + in[i]));
        }
    }
}
