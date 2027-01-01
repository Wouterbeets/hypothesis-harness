#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#define KK .2f
#include "sur3.h"
#include "pol.h"
#define CLP(v,m) fmaxf(-(m),fminf(m,v))
static void view(const Sim*s,View*w){ float c=cosf(s->yaw),n=sinf(s->yaw);
#define FX(a,b) (c*(a)+n*(b))
#define FY(a,b) (-n*(a)+c*(b))
 float dx=s->bx-s->x,dy=s->by-s->y; w->bx=FX(dx,dy);w->by=FY(dx,dy);w->bvx=FX(s->vx,s->vy);w->bvy=FY(s->vx,s->vy);dx=s->hx-s->x;dy=s->hy-s->y;w->hx=FX(dx,dy);w->hy=FY(dx,dy);w->vx=s->g[0];w->vy=s->g[1];w->w=s->g[2];w->px=FX(-s->x,-s->y);w->py=FY(-s->x,-s->y);w->ch=s->charge; }
/* the level below, every 80 ms: u = what I asked including its own pull to the ball, which was taken off at the start of my tick */
static inline void low(Sim*s,const float*o,const float*pull0,float leanp){ float c=cosf(s->yaw),n=sinf(s->yaw),dx=s->bx-s->x,dy=s->by-s->y,f=.4f*fmaxf(1,hypotf(dx,dy)/.8f),gx=CLP(1.2f*FX(dx,dy)/f,1.3f),gy=CLP(1.2f*FY(dx,dy)/f,1.35f);
 int bad=fabsf(s->g[0])>.57f||fabsf(s->g[1])>.45f||(s->g[4]-s->g[6]-.24f)<-.12f||srf(&s->r)<leanp; s->cmd[0]=bad?0:CLP((o[0]-pull0[0]+gx)*.3f,.8f);s->cmd[1]=bad?0:CLP((o[1]-pull0[1]+gy)*.3f,.5f);s->cmd[2]=CLP(o[2],1); }
static inline void pull(const Sim*s,float*p){ float c=cosf(s->yaw),n=sinf(s->yaw),dx=s->bx-s->x,dy=s->by-s->y,f=.4f*fmaxf(1,hypotf(dx,dy)/.8f); p[0]=CLP(1.2f*FX(dx,dy)/f,1.3f);p[1]=CLP(1.2f*FY(dx,dy)/f,1.35f); }
static void life(uint64_t seed,float mins,const float*P,float*res){ Sim s; s_init(&s,seed); Mem m={0}; View w; float o[3],p0[2]; while(s.t<mins*60){ view(&s,&w); pol(&w,&m,P,o); pull(&s,p0); for(int i=0;i<8;i++){ low(&s,o,p0,.06f); for(int k=0;k<2;k++) s_step(&s,1); } } res[0]=s.score/(s.t/60);res[1]=s.holes/(s.t/60);res[2]=s.empties; }
#ifndef NOMAIN
#ifdef LIB
void evalp(const float*P,int n,float mins,long seed,float*out){ for(int i=0;i<n;i++) life(seed*7919+i,mins,P,out+3*i); }
#else
int main(int c,char**v){ /* N SEED NAME=val ... */ int N=atoi(v[1]); long sd=atol(v[2]); float P[NPAR]; memcpy(P,P0,sizeof P); for(int i=3;i<c;i++) for(int k=0;k<NPAR;k++){ int l=strlen(PN[k]); if(!strncmp(v[i],PN[k],l)&&v[i][l]=='=') P[k]=atof(v[i]+l+1); }
 double a=0,b=0,h=0,e=0; for(int i=0;i<N;i++){ float r[3]; life(sd*7919+i,10,P,r); a+=r[0];b+=r[0]*r[0];h+=r[1];e+=r[2]; } a/=N; printf("%.2f +- %.2f holes %.2f emp %.0f |",a,sqrt((b/N-a*a)/N),h/N,e); for(int i=3;i<c;i++) printf(" %s",v[i]); printf("\n"); }
#endif
#endif
