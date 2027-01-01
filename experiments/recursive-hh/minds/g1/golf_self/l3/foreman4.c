// onto rest
// Foreman 2: one job at a time. CHARGE when the battery would not bring me home with a reserve, PLAY otherwise.
// Sinking makes aim_d jump by about 3 m, so holes must pay more than that jump costs. Charging speaks louder than play, for lower levels compare it with forecast errors learned in play.
#include "me.h"
static int chg;
static void want(Me *me, int g, int w, float gv, float wv) { me->a[g] = gv; me->a[w] = wv; }
void tick(Me *me) {
    const float *x = me->x; float c = x[X_charge], pd = x[X_pad_d];
    const float *V = me->V; if (!(V[W_holes] > 0 && V[G_holes] > x[X_holes] + 0.5f) || V[W_vel_x] > 0 || V[W_pad_d] > 0 || V[W_ball_v] > 0 || (V[W_aim_d] > 0 && V[G_aim_d] > x[X_aim_d])) { chg = 0; return; }      /* my jobs are about golf. Asked for anything else, I pass it on as it is */
    float need = 0.13f + 0.035f * pd;
    if (!chg && (c < need || (pd < 0.6f && c < 0.6f))) chg = 1;
    if (chg && c > 0.93f) chg = 0;
#ifdef L3LOG
    { static FILE *f; if (!f) { char p[99]; snprintf(p, 99, "/tmp/l3/log/%d", (int)getpid()); f = fopen(p, "a"); }
      fprintf(f, "%.2f %d", me->t, chg); int v[] = { X_ball_d, X_aim_d, X_behind, X_aside, X_pad_d, X_charge, X_holes, X_ball_v, X_vel_x, X_down }; for (int i = 0; i < 10; i++) fprintf(f, " %.3f", x[v[i]]); fprintf(f, "\n"); fflush(f); }
#endif
    want(me, G_down, W_down, 0, 1);
    if (chg) {
        want(me, G_pad_d, W_pad_d, 0, 10); want(me, G_charge, W_charge, 1, 10);
        want(me, G_aim_d, W_aim_d, 0, 0); want(me, G_ball_d, W_ball_d, 0, 0);
        want(me, G_holes, W_holes, 50, 0);
    } else {
        want(me, G_pad_d, W_pad_d, 0, 0); want(me, G_charge, W_charge, 1, 1);
        want(me, G_aim_d, W_aim_d, 0, 1); want(me, G_ball_d, W_ball_d, 0.2f, x[X_ball_d] > 1.2f ? 3 : 0.6f);
        want(me, G_aside, W_aside, 0, 1); want(me, G_behind, W_behind, 0.3f, 1);
        want(me, G_holes, W_holes, 50, 5);
    }
}
