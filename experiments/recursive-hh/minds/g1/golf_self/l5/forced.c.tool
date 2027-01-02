// onto rest
#include "me.h"
/* L5_V="vel_y:2:5;charge:1:3" overrides these channels of my V; weight 0 drops one */
void tick(Me *me) {
    static const struct { const char *n; int g, w; } c[] = { {"aim_d",G_aim_d,W_aim_d},{"holes",G_holes,W_holes},{"charge",G_charge,W_charge},{"ball_d",G_ball_d,W_ball_d},{"pad_d",G_pad_d,W_pad_d},{"ball_v",G_ball_v,W_ball_v},{"behind",G_behind,W_behind},{"aside",G_aside,W_aside},{"vel_x",G_vel_x,W_vel_x},{"vel_y",G_vel_y,W_vel_y},{"spin_z",G_spin_z,W_spin_z} };
    const char *e = getenv("L5_V"); char n[40]; float g, w; int k;
    while (e && sscanf(e, "%39[^:]:%f:%f%n", n, &g, &w, &k) == 3) { for (int i = 0; i < 11; i++) if (!strcmp(c[i].n, n)) me->a[c[i].g] = g, me->a[c[i].w] = w; e += k; if (*e) e++; }
}
