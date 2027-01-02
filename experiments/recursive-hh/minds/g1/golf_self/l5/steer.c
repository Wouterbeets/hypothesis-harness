// onto rest
/* My parent's V, handed down so that it arrives with the meaning it had, plus the one slow thing nobody below minds: the battery when golf is not asked.
 * Measured in waking 3 (LOG.md). Goals are corrected by l3 and l4, so I leave them alone: two corrections are one too many.
 * 1. Body channels may not weigh more than 1 on their way down (reflex_clamp), sensors 10: vel_x w5 with ball_d w3 would arrive as 1 : 3.
 *    l2 hears shares only, so I shrink the whole V until the heaviest body channel weighs 1.
 * 2. Empty costs 20 s on the floor. Walking sideways or turning, a robot ran empty every 2 minutes, keeping a distance to the ball every 5; a word about the
 *    battery stops that. Forward needs none, backward does not survive it (the robot then stands still). */
#include "me.h"
void tick(Me *me) {
    static float U[4096]; float *V = U, *a = me->a, k = 1;
    int nv = me->nv, aux = me->nx - (X_ball_d), g0 = G_ball_d, w0 = W_ball_d;      /* sensors are named from ball_d on */
    for (int i = 0; i < nv; i++) k = fmaxf(k, me->V[nv + i]);
    for (int i = 0; i < nv; i++) V[i] = me->V[i], V[nv + i] = a[nv + i] = me->V[nv + i] / k;
    for (int i = 0; i < aux; i++) V[g0 + i] = me->V[g0 + i], V[w0 + i] = a[w0 + i] = me->V[w0 + i] / k;
    if (V[W_holes] > 0 || V[W_pad_d] > 0 || V[W_aim_d] > 0 || V[W_vel_x] > 0) return;      /* golf, or a wish that is served as it is */
    float side = V[W_vel_y], turn = V[W_spin_z], ball = V[G_ball_d] > 1.2f ? V[W_ball_d] : 0;      /* standing right at the ball: no gain on fresh seeds */
    float need = fmaxf(fmaxf(side, turn), ball); if (need <= 0) return;
    a[G_charge] = 1; a[W_charge] = fmaxf(V[W_charge], need);      /* as much as the wish itself: twice or five times that only costs obedience */
}
