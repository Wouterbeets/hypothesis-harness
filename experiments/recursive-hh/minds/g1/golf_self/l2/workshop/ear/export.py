# export.py TAG OUT.c : one self-contained reflex
import torch,sys,re
z=torch.load('/tmp/l2v/ck_%s.pt'%sys.argv[1]);p=z['pi'];out=sys.argv[2]
f=lambda t:','.join('%.5g'%v for v in t.reshape(-1).tolist())
W=[(p['%d.weight'%k],p['%d.bias'%k]) for k in(0,2,4)];H=W[0][0].shape[0];NO=W[0][0].shape[1]
pol=open('/tmp/l2v/pol.h').read();obs=open('/tmp/l2v/obs.h').read()+open('/tmp/l2v/v.h').read()
s='''#include "me.h"
/* l2 %s: a small net (learned by PPO in my own surrogate of walker + ball, 65 k ticks a step) on top of the base policy below. Iteration %d */
'''%(sys.argv[3] if len(sys.argv)>3 else 'net',z['it'])+pol+obs
s+='enum{H=%d};\n'%H
for i,(w,b) in enumerate(W): s+='static const float W%d[]={%s};\nstatic const float B%d[]={%s};\n'%(i,f(w),i,f(b))
s+='''
static Mem mem; 
#ifndef NET
#define NET 1
#endif
void tick(Me *me) {
    const float *x = me->x; float *a = me->a; View w; for (int i = 0; i <= W_lately; i++) a[i] = me->V[i];   /* what `onto rest` would give; that line is left out because a newcomer onto a retired rest is refused */
    float P[NPAR], b[3], o[NO + 2 * NC], f[10], h1[H], h2[H], d[3]; memcpy(P, P0, sizeof P); P[P_FACE] = 9;
    float e = 0.4f * fmaxf(1, x[X_ball_d] / 0.8f), pe = 0.4f * fmaxf(1, x[X_pad_d] / 0.8f);
    w.bx = x[X_goal_x] * e; w.by = x[X_goal_y] * e; w.bvx = x[X_ball_vx] * 0.3f; w.bvy = x[X_ball_vy] * 0.3f; w.hx = w.bx + x[X_hole_x] * 0.4f; w.hy = w.by + x[X_hole_y] * 0.4f;
    w.vx = x[X_vel_x] * 0.3f; w.vy = x[X_vel_y] * 0.3f; w.w = x[X_spin_z]; w.px = x[X_pad_x] * pe; w.py = x[X_pad_y] * pe; w.ch = x[X_charge];
    { float cx = -0.1f * x[X_com_x], cy = -0.1f * x[X_com_y], sx = 0.1f * x[X_step_x], sy = 0.05f * x[X_step_y] + 0.12f; f[0] = cx + sx; f[1] = cy + sy; f[2] = cx - sx; f[3] = cy - sy; }   /* lx.. are cut at 1 m, so not from them */
    f[4] = x[X_footvx_l]; f[5] = x[X_footvy_l]; f[6] = x[X_footvx_r]; f[7] = x[X_footvy_r]; f[8] = (x[X_footz_l] + 0.7f) * 0.05f; f[9] = (x[X_footz_r] + 0.7f) * 0.05f;
    pol(&w, &mem, P, b); 
    { static const int c[NC] = { G_aim_d, G_holes, G_charge, G_ball_d, G_pad_d, G_ball_v, G_behind, G_aside, G_vel_x, G_vel_y, G_spin_z }, q[NC] = { W_aim_d, W_holes, W_charge, W_ball_d, W_pad_d, W_ball_v, W_behind, W_aside, W_vel_x, W_vel_y, W_spin_z }, z[NC] = { X_aim_d, X_holes, X_charge, X_ball_d, X_pad_d, X_ball_v, X_behind, X_aside, X_vel_x, X_vel_y, X_spin_z };
      float g[NC], k[NC], y[NC]; for (int i = 0; i < NC; i++) g[i] = me->V[c[i]], k[i] = me->V[q[i]], y[i] = x[z[i]]; float j = golfy(g, k, y); for (int i = 0; i < 3; i++) b[i] *= j; plain(g, k, b); obsv(&w, f, &mem, b, o); vobs(g, k, y, o + NO); }      /* what my parent asks is an input like any other */
    for (int i = 0; i < H; i++) { float q = B0[i]; for (int j = 0; j < NO + 2 * NC; j++) q += W0[i * (NO + 2 * NC) + j] * o[j]; h1[i] = tanhf(q); }
    for (int i = 0; i < H; i++) { float q = B1[i]; for (int j = 0; j < H; j++) q += W1[i * H + j] * h1[j]; h2[i] = tanhf(q); }
    for (int i = 0; i < 3; i++) { float q = B2[i]; for (int j = 0; j < H; j++) q += W2[i * H + j] * h2[j]; d[i] = NET * q; }
    float ux = CL(b[0] + 2 * d[0], 2.7f), uy = CL(b[1] + 1.5f * d[1], 1.7f);
    a[G_vel_x] = ux - CL(1.2f * x[X_goal_x], 1.3f); a[G_vel_y] = uy - CL(1.2f * x[X_goal_y], 1.35f); a[W_vel_x] = a[W_vel_y] = 1; a[G_spin_z] = CL(b[2] + d[2], 1.f); a[W_spin_z] = 1;
//LOG
}
'''
open(out,'w').write(s)
