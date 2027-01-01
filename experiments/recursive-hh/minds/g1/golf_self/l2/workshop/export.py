# export.py TAG OUT.c : one self-contained reflex
import torch,sys,re
z=torch.load('/tmp/l2/ck_%s.pt'%sys.argv[1]);p=z['pi'];out=sys.argv[2]
f=lambda t:','.join('%.5g'%v for v in t.reshape(-1).tolist())
W=[(p['%d.weight'%k],p['%d.bias'%k]) for k in(0,2,4)];H=W[0][0].shape[0];NO=W[0][0].shape[1]
pol=open('/tmp/l2/pol.h').read();obs=open('/tmp/l2/obs.h').read()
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
    float P[NPAR], b[3], o[NO], f[10], h1[H], h2[H], d[3]; memcpy(P, P0, sizeof P); P[P_FACE] = 9;
    float e = 0.4f * fmaxf(1, x[X_ball_d] / 0.8f), pe = 0.4f * fmaxf(1, x[X_pad_d] / 0.8f);
    w.bx = x[X_goal_x] * e; w.by = x[X_goal_y] * e; w.bvx = x[X_ball_vx] * 0.3f; w.bvy = x[X_ball_vy] * 0.3f; w.hx = w.bx + x[X_hole_x] * 0.4f; w.hy = w.by + x[X_hole_y] * 0.4f;
    w.vx = x[X_vel_x] * 0.3f; w.vy = x[X_vel_y] * 0.3f; w.w = x[X_spin_z]; w.px = x[X_pad_x] * pe; w.py = x[X_pad_y] * pe; w.ch = x[X_charge];
    { float cx = -0.1f * x[X_com_x], cy = -0.1f * x[X_com_y], sx = 0.1f * x[X_step_x], sy = 0.05f * x[X_step_y] + 0.12f; f[0] = cx + sx; f[1] = cy + sy; f[2] = cx - sx; f[3] = cy - sy; }   /* lx.. are cut at 1 m, so not from them */
    f[4] = x[X_footvx_l]; f[5] = x[X_footvy_l]; f[6] = x[X_footvx_r]; f[7] = x[X_footvy_r]; f[8] = (x[X_footz_l] + 0.7f) * 0.05f; f[9] = (x[X_footz_r] + 0.7f) * 0.05f;
    pol(&w, &mem, P, b); obsv(&w, f, &mem, b, o);
    for (int i = 0; i < H; i++) { float q = B0[i]; for (int j = 0; j < NO; j++) q += W0[i * NO + j] * o[j]; h1[i] = tanhf(q); }
    for (int i = 0; i < H; i++) { float q = B1[i]; for (int j = 0; j < H; j++) q += W1[i * H + j] * h1[j]; h2[i] = tanhf(q); }
    for (int i = 0; i < 3; i++) { float q = B2[i]; for (int j = 0; j < H; j++) q += W2[i * H + j] * h2[j]; d[i] = NET * q; }
    float ux = CL(b[0] + 2 * d[0], 2.7f), uy = CL(b[1] + 1.5f * d[1], 1.7f);
    a[G_vel_x] = ux - CL(1.2f * x[X_goal_x], 1.3f); a[G_vel_y] = uy - CL(1.2f * x[X_goal_y], 1.35f); a[W_vel_x] = a[W_vel_y] = 1; a[G_spin_z] = CL(b[2] + d[2], 1.f); a[W_spin_z] = 1;
//LOG
}
'''
open(out,'w').write(s)
s2=s.replace('static Mem mem;','static Mem mem;\n#include <unistd.h>\n#define LOGX mem.push+2*mem.chg\n#include "/tmp/l2/log.h"').replace('//LOG','dlog(me);')
open(out.replace('.c','_log.c'),'w').write(s2)
