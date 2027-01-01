#include <stdint.h>
#include <unistd.h>
#include "/tmp/gw/rh/src/me.h"
#include "names.h"
#include "sur3.h"
#include POL
#define CLP(v,m) fmaxf(-(m),fminf(m,v))
static void sense(Sim*s,float*x){ float c=cosf(s->yaw),n=sinf(s->yaw);
#define FX(a,b) (c*(a)+n*(b))
#define FY(a,b) (-n*(a)+c*(b))
 float dx=s->bx-s->x,dy=s->by-s->y,d=hypotf(dx,dy),f=.4f*fmaxf(1,d/.8f); x[X_goal_x]=FX(dx,dy)/f;x[X_goal_y]=FY(dx,dy)/f; float hx=s->hx-s->bx,hy=s->hy-s->by,hd=hypotf(hx,hy)+1e-6f; x[X_goal_yaw]=remainderf(atan2f(hy,hx)-s->yaw,6.2831853f)/.5f;
 x[X_vel_x]=s->g[0]/.3f;x[X_vel_y]=s->g[1]/.3f;x[X_spin_z]=s->g[2]; x[X_ball_d]=d;x[X_ball_vx]=FX(s->vx,s->vy)/.3f;x[X_ball_vy]=FY(s->vx,s->vy)/.3f;x[X_ball_v]=hypotf(s->vx,s->vy)/.3f;
 x[X_aim_x]=FX(hx,hy)/hd;x[X_aim_y]=FY(hx,hy)/hd;x[X_aim_d]=hd;x[X_behind]=(dx*hx+dy*hy)/hd;x[X_aside]=(dy*hx-dx*hy)/hd;x[X_hole_x]=FX(hx,hy)/.4f;x[X_hole_y]=FY(hx,hy)/.4f;
 float px=-s->x,py=-s->y,pd=hypotf(px,py),pf=fmaxf(1,pd/.8f)*.4f; x[X_pad_x]=FX(px,py)/pf;x[X_pad_y]=FY(px,py)/pf;x[X_pad_d]=pd;x[X_charge]=s->charge;x[X_step_x]=(s->g[3]-s->g[5])/.2f;x[X_step_y]=(s->g[4]-s->g[6]-.24f)/.1f;
 x[X_lx]=FX(0,0)+(FX(dx,dy)-s->g[3])/.1f;x[X_ly]=(FY(dx,dy)-s->g[4])/.1f;x[X_rx]=(FX(dx,dy)-s->g[5])/.1f;x[X_ry]=(FY(dx,dy)-s->g[6])/.1f; x[X_stride]=0; x[X_com_x]=-(s->g[3]+s->g[5])*5;x[X_com_y]=-(s->g[4]+s->g[6])*5; x[X_footvx_l]=s->g[7];x[X_footvy_l]=s->g[8];x[X_footvx_r]=s->g[9];x[X_footvy_r]=s->g[10];x[X_footz_l]=s->g[13]/.05f-.7f;x[X_footz_r]=s->g[14]/.05f-.7f; }
#ifndef LEANP
#define LEANP .06f
#endif
int main(int c,char**v){ int N=c>1?atoi(v[1]):64; float mins=c>2?atof(v[2]):10; long seed=c>3?atol(v[3]):1; double tot=0,sq=0,holes=0,emp=0,T=0; static float x[1024],a[1024],V[1024],was[1024]; static double qp[64],qv[64]; double md[3]={0}; double sv=0,pgain[3]={0}; long ns=0,nb=0;
 FILE*lg=getenv("SLOG")?fopen(getenv("SLOG"),"wb"):NULL;
 for(int i=0;i<N;i++){ Sim s; s_init(&s,seed*7919+i); Me me={x,V,was,a,1000,0,0}; me.qpos=qp;me.qvel=qv;me.dt=.64; 
  for(long k=0;s.t<mins*60;k++){ if(k%2==0){ sense(&s,x); if(k%16==0){ me.t=s.t;me.n=k/16; qp[0]=s.x;qp[1]=s.y;qp[3]=cos(s.yaw/2);qp[6]=sin(s.yaw/2);qp[22]=s.bx;qp[23]=s.by;qv[21]=s.vx;qv[22]=s.vy; memset(a,0,sizeof a); tick(&me); 
#ifdef LOGX
     md[(LOGX)%3]++;
#endif
    }
    float ux=a[G_vel_x]*a[W_vel_x]+CLP(1.2f*x[X_goal_x],1.3f),uy=a[G_vel_y]*a[W_vel_y]+CLP(1.2f*x[X_goal_y],1.35f); int bad=fabsf(x[X_vel_x])>1.9f||fabsf(x[X_vel_y])>1.5f||x[X_step_y]<-1.2f||srf(&s.r)<LEANP; nb+=bad; ns++;
    s.cmd[0]=bad?0:CLP(ux*.3f,.8f);s.cmd[1]=bad?0:CLP(uy*.3f,.5f);s.cmd[2]=CLP(a[G_spin_z],1); }
   s_step(&s,1); sv+=hypotf(s.g[0],s.g[1]); 
   if(lg&&k%16==15){ float r[10]={s.x,s.y,s.yaw,s.bx,s.by,s.vx,s.vy,s.hx,s.hy,s.score}; fwrite(r,4,10,lg);} }
  double m=s.score/(s.t/60); tot+=m; sq+=m*m; holes+=s.holes; emp+=s.empties; T+=s.t/60; }
 double mn=tot/N; printf("%.3f +- %.3f pts/min  holes %.2f  empties %.0f  speed %.3f bad %.2f mode %.2f %.2f %.2f\n",mn,sqrt((sq/N-mn*mn)/N),holes/T,emp,sv/ns/2,nb/(double)ns,md[0]*16/ns/2,md[1]*16/ns/2,md[2]*16/ns/2); }
