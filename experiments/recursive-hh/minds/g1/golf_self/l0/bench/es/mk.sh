#!/bin/bash
# mk.sh PARAMS OUT [COND] [TRACE 0/1] : writes a self-contained C reflex. COND: C expression when my own gait drives, else l0_019
{ echo "// onto walker"; echo "/* servo: pretrained walker + 64 numbers found by evolution (bench/es): reaches 60% more spots a minute than the bare walker */"
[ "$4" = 1 ] && { echo '#include <unistd.h>'; echo '#include "/tmp/l0/w2/tr.h"'; }
echo "static float cl(float x,float m){return x>m?m:x<-m?-m:x;}"
sed -n '/^static const float WALKER_Q0/,/^static inline void walker_act/p' /tmp/gw/rh/inject/walker/walker.h | sed '$d' | grep -v "Straight from"
echo 'static WalkerW W;'
sed 's/^static const float S0.*//; s/^ \[26\]=.*//' /tmp/l0/w2/es/ctl.h

echo "static const float P[64]={$(tr -s ' \n' ',' < $1 | sed 's/,$//')};"
cat <<'X'
static Ctl c; static int ok; static double lt=-9;
void tick(Me *me){ const float*x=me->x,*V=me->V; int nv=me->nv;
  if(!ok)ok=walker_load(&W,"/tmp/gw/rh/models/golf_self/l0/walker.walker")?1:-1; if(ok<0)return;
  if(me->t-lt>.1||me->t<lt){memset(&c,0,sizeof c);c.ph=fmod(me->t,.8)/.8;} lt=me->t;
  static const float Q[15]={-.3f,0,0,.6f,-.3f,0,-.3f,0,0,.6f,-.3f,0,0,0,0}; In in; float a[15];
  for(int i=0;i<3;i++)in.om[i]=x[X_pspin_x+i],in.gr[i]=x[X_pgrav_x+i];
  in.cmd[0]=cl(V[G_vel_x]*V[W_vel_x],2.6f);in.cmd[1]=cl(V[G_vel_y]*V[W_vel_y],1.8f);in.cmd[2]=cl(V[G_spin_z]*V[W_spin_z],1);
  in.v[0]=x[X_vel_x];in.v[1]=x[X_vel_y];in.v[2]=x[X_spin_z];
  for(int i=0;i<15;i++)in.q[i]=.3f*x[X_q_l_hip_pitch+i]+Q[i],in.dq[i]=3*x[X_dq_l_hip_pitch+i];
  in.lean[0]=x[X_lean_x];in.lean[1]=x[X_lean_y];in.sp[0]=x[X_spin_x];in.sp[1]=x[X_spin_y];in.near=x[X_ball_d];
  ctl(P,&c,&in,a);
  if(COND) for(int i=0;i<15;i++)me->a[i]=(a[i]-Q[i])/.5f;
  TR
}
X
} | sed "s/COND/${3:-1}/; s/^  TR\$/  $([ "$4" = 1 ] && echo 'trace(me);')/" > $2
gcc -O2 -fsyntax-only -std=gnu11 -I/tmp/gw/rh/src -I$(ls -d /home/user/venv/lib/python3*/site-packages/mujoco)/include -include /tmp/gw/rh/src/me.h -include /tmp/l0/w2/names.h $2 2>&1 | grep error
