// onto rest
#include "me.h"
/* play: walk round the ball to its far side from the hole, push it along the line, go to the pad when the battery asks for it.
 * Coordinates of the line: u along ball->hole, v to its left, origin at the ball (where it will be soon). */
#define CL(v,m) ((v)>(m)?(m):(v)<-(m)?-(m):(v))
#ifndef CHASE
#define CHASE 1
#endif
#ifndef OFF
#define OFF 0.07f     /* push with the ball this much to one side of my middle */
#endif
#ifndef FACE
#define FACE 9.0f
#endif
#ifndef RING
#define RING 0.48f
#endif
#ifndef TAU
#define TAU 1.2f
#endif
#ifndef VP
#define VP 1.8f
#endif
#ifndef LEAD
#define LEAD 0.25f
#endif
#ifndef STAND
#define STAND 0.31f
#endif
#ifndef WV
#define WV 1
#endif
#ifndef TAIL
#define TAIL 0
#endif
#ifndef ENT
#define ENT 0.06f
#endif
#ifndef OUT
#define OUT 0.25f
#endif
#ifndef KP
#define KP 6
#endif
#ifndef CX
#define CX 2.7f
#endif
#ifndef CY
#define CY 1.7f
#endif
#ifndef LOGX
#define LOGX push+2*chg
#endif
#ifndef EXPL
#define EXPL 0
#endif
#include <unistd.h>
static int chg, push, side; 
#include "/tmp/l2/log.h"
void tick(Me *me) {
    const float *x = me->x; float *a = me->a;
    float d = x[X_ball_d], f = 0.4f * fmaxf(1, d / 2), bx = x[X_goal_x] * f, by = x[X_goal_y] * f;
    float hx = x[X_hole_x] * 0.4f, hy = x[X_hole_y] * 0.4f, bvx = x[X_ball_vx] * 0.3f, bvy = x[X_ball_vy] * 0.3f;      /* ball to hole */
    float vx = x[X_vel_x] * 0.3f, vy = x[X_vel_y] * 0.3f;
    float pd = x[X_pad_d], ch = x[X_charge], ux, uy, yaw;
    if (ch < 0.10f + 0.03f * pd) chg = 1; if (ch > 0.95f) chg = 0;
    if (pd < 0.6f && ch < 0.7f) chg = 1;
    if (chg) {
        float pf = 0.4f * fmaxf(1, pd / 0.8f), px = x[X_pad_x] * pf, py = x[X_pad_y] * pf;
        float s = pd < 0.35f ? 0 : fminf(2.4f, pd * 4) / (pd + 1e-3f); ux = px * s; uy = py * s;
        yaw = pd > 1 ? atan2f(py, px) : 0; push = 0;
    } else {
        float tb = CL((d - 0.35f) / 0.6f, TAU); if (tb < 0.2f) tb = 0.2f; if (push) tb = 0.2f;
        bx += bvx * tb - vx * LEAD; by += bvy * tb - vy * LEAD; hx -= bvx * tb; hy -= bvy * tb;
        float far = hypotf(hx, hy) + 1e-4f, ax = hx / far, ay = hy / far, mu = -(bx * ax + by * ay), mv = -(-bx * ay + by * ax);   /* me, in line coordinates */
        if (!side) side = mv > 0 ? 1 : -1; if (fabsf(mv) > 0.05f && !push) side = mv > 0 ? 1 : -1;
        float off = OFF * side, ev = off - mv, eu, wu, wv, way = 0;
        if (push) { if (mu > -0.05f || fabsf(ev) > OUT - 0.1f * (mu > -0.25f)) push = 0; } else if (mu < -0.20f && fabsf(ev) < ENT + 0.1f * (-mu - 0.3f)) push = 1;
        if (push) { wu = mu < -0.7f ? 2.3f : VP; wv = CL(ev * KP, 1.4f); }
        else {
            float r = hypotf(mu, mv) + 1e-4f; eu = -STAND - mu; float e = hypotf(eu, ev) + 1e-4f; way = e;
            /* does the straight way pass too near the ball? */
            float t = -(mu * eu + mv * ev) / (e * e); t = t < 0 ? 0 : t > 1 ? 1 : t; float cx = mu + t * eu, cy = mv + t * ev, clear = hypotf(cx, cy), sp;
            if (clear < RING - 0.13f && mu > -STAND * 0.8f) {          /* along the ring, outwards if too near */
                float tu = -side * -mv / r, tv = -side * mu / r; tu = -fabsf(mv) / r; tv = (mv >= 0 ? 1 : -1) * mu / r;     /* tangent that lowers u */
                float k = CL((RING - r) * 4, 1); wu = tu + k * mu / r; wv = tv + k * mv / r; if (mu > 0 && fabsf(mv) < 0.03f) wv = side; sp = 2.2f;
            } else { wu = eu / e; wv = ev / e; sp = fminf(2.4f, e * 6); }
            float n = hypotf(wu, wv) + 1e-4f; wu *= sp / n; wv *= sp / n;
        }
        ux = ax * wu - ay * wv; uy = ay * wu + ax * wv; yaw = d > 1.6f ? atan2f(by, bx) : atan2f(ay, ax); if (!push && way > FACE) yaw = atan2f(uy, ux);
        ux += bvx / 0.3f * (push ? 0 : 0.3f); uy += bvy / 0.3f * (push ? 0 : 0.3f);
    }
    { float q = fmaxf(1, fmaxf(fabsf(ux) / CX, fabsf(uy) / CY)); ux /= q; uy /= q; }
    if (EXPL) { static int sd; if (!sd) srand(getpid()), sd = 1; if (rand() % 100 < EXPL) { ux += 2.4f * (rand() / (float)RAND_MAX - .5f); uy += 1.6f * (rand() / (float)RAND_MAX - .5f); yaw += 1.0f * (rand() / (float)RAND_MAX - .5f); } }
    if (CHASE) { ux -= CL(1.2f * x[X_goal_x], 1.3f); uy -= CL(1.2f * x[X_goal_y], 1.35f); }
    a[G_vel_x] = ux; a[W_vel_x] = WV; a[G_vel_y] = uy; a[W_vel_y] = WV;
    a[G_spin_z] = CL(yaw * 1.5f, 1.0f); a[W_spin_z] = 1;
    if (TAIL) {      /* what I truly want, in sensors, for whoever below chooses by it */
        a[W_aim_d] = a[W_ball_d] = a[W_charge] = a[W_holes] = a[W_pad_d] = a[W_behind] = a[W_aside] = 0;
        if (chg) { a[G_pad_d] = 0; a[W_pad_d] = 8; a[G_charge] = 1; a[W_charge] = 8; }
        else { a[G_aim_d] = 0; a[W_aim_d] = 3; a[G_holes] = 50; a[W_holes] = 6; a[G_behind] = 0.3f; a[W_behind] = 1; a[G_aside] = 0; a[W_aside] = 1; a[G_ball_d] = 0.3f; a[W_ball_d] = 1; }
        a[G_down] = 0; a[W_down] = 1;
    }
    dlog(me);
}
