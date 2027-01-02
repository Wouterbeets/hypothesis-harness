// onto rest
/* 1. Golf and something else at once: the levels below mix the two and get neither. I pick the one that is worth more to my parent and ask for it alone.
 *    What golf brings on average I have measured (GOT, SD); the other wish is taken as nearly reached, without golf.
 * 2. A speed and a full battery at once: they take turns. Nothing else is touched (speeds that fall short are corrected one level below me). */
#include "me.h"
enum { N = 7 };
static const int X[N] = { X_vel_x, X_vel_y, X_spin_z, X_pad_d, X_ball_v, X_behind, X_aside }, G[N] = { G_vel_x, G_vel_y, G_spin_z, G_pad_d, G_ball_v, G_behind, G_aside }, W[N] = { W_vel_x, W_vel_y, W_spin_z, W_pad_d, W_ball_v, W_behind, W_aside };
static const float GOT[N] = { 1.0f, 0, 0, 2.1f, 1.1f, -0.25f, 0 }, SD[N] = { 0.7f, 0.75f, 0.6f, 1.0f, 0.8f, 0.9f, 0.65f };
static float miss(float d) { return 2 * (sqrtf(1 + d * d) - 1); }
static float mean(float got, float sd, float g) { return 0.5f * (miss(got + sd - g) + miss(got - sd - g)); }
void tick(Me *me) {
    const float *V = me->V; float *a = me->a; static int home; (void)X;
    if (V[W_holes] > 0 && V[G_holes] > 5) {
        float golf = V[W_holes] * (miss(20 - V[G_holes]) - miss(V[G_holes])) + V[W_aim_d] * (mean(2.6f, 1, V[G_aim_d]) - mean(3.6f, 1, V[G_aim_d])) + V[W_ball_d] * (mean(0.8f, 0.5f, V[G_ball_d]) - mean(2, 1, V[G_ball_d])), other = 0;   /* how much less is missed when I play */
        for (int i = 0; i < N; i++) if (V[W[i]] > 0) other += V[W[i]] * (miss(0.3f) - mean(GOT[i], SD[i], V[G[i]]));      /* and when I do the other thing */
        if (golf <= other) { for (int i = 0; i < N; i++) a[W[i]] = 0; home = 0; return; }
        a[W_holes] = a[W_aim_d] = a[W_ball_d] = 0;
    }
    if (V[W_charge] > 0 && (V[W_vel_x] > 0 || V[W_vel_y] > 0 || V[W_spin_z] > 0)) {
        float c = me->x[X_charge]; if (c < 0.6f) home = 1; if (c > 0.85f) home = 0;
        if (home) { a[W_vel_x] = a[W_vel_y] = a[W_spin_z] = 0; a[G_charge] = 1; a[W_charge] = 5; a[G_pad_d] = 0; a[W_pad_d] = 2; }
        else { a[G_vel_x] *= 1.15f; a[G_vel_y] = fmaxf(-2, fminf(2, 1.6f * a[G_vel_y])); a[G_spin_z] = fmaxf(-1.3f, fminf(1.3f, 1.6f * a[G_spin_z])); }      /* makes up for the time at the pad */
    } else home = 0;
}
