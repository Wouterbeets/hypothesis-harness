#define NOMAIN
#include "psim.c"
#include "obs.h"
#include "v.h"
#define NV (NO+2*NC)
typedef struct { Sim s; Mem m; float b[3],lp,gain; float hc; float G[NC],W[NC]; int kind,chg,tk; } Env; static Env*E; static int NE; static float P[NPAR];
static void chans(Env*e,float*x){ View w; view(&e->s,&w); float hx=w.hx-w.bx,hy=w.hy-w.by,hd=hypotf(hx,hy)+1e-6f; x[0]=hd;x[1]=e->hc;x[2]=w.ch;x[3]=hypotf(w.bx,w.by);x[4]=hypotf(w.px,w.py);x[5]=hypotf(w.bvx,w.bvy)/.3f;x[6]=(w.bx*hx+w.by*hy)/hd;x[7]=(w.by*hx-w.bx*hy)/hd;x[8]=w.vx/.3f;x[9]=w.vy/.3f;x[10]=w.w; }
static void foreman(Env*e,const float*x){ float c=x[2],pd=x[4],need=.13f+.035f*pd; if(!e->chg&&(c<need||(pd<.6f&&c<.6f))) e->chg=1; if(e->chg&&c>.93f) e->chg=0; memset(e->W,0,sizeof e->W);
 if(e->chg){ e->G[4]=0;e->W[4]=10;e->G[2]=1;e->W[2]=10; } else { e->G[2]=1;e->W[2]=1;e->G[0]=0;e->W[0]=1;e->G[3]=.2f;e->W[3]=x[3]>1.2f?3:.6f;e->G[7]=0;e->W[7]=1;e->G[6]=.3f;e->W[6]=1;e->G[1]=50;e->W[1]=5; } }
static float lgn(SR*r,float s){ return expf(s*srn(r)); }
static float FG[NC],FW[NC]; static int FK; void fix(const float*g,const float*w,int k){ memcpy(FG,g,sizeof FG);memcpy(FW,w,sizeof FW);FK=k; }
static void wish(Env*e){ e->tk=0; e->kind=FK; memcpy(e->G,FG,sizeof FG);memcpy(e->W,FW,sizeof FW); return;  SR*r=&e->s.r; float u=srf(r); memset(e->W,0,sizeof e->W); memset(e->G,0,sizeof e->G); e->tk=0;
 if(u<.35f){ e->kind=0; e->G[1]=50;e->G[2]=1; e->W[0]=.5f*lgn(r,.6f);e->W[1]=3.2f*lgn(r,.5f);e->W[2]=4.5f*lgn(r,.5f);e->W[3]=.15f*lgn(r,.8f); }
 else if(u<.5f) e->kind=1;
 else { e->kind=2; int n=1+(int)(3*srf(r)); for(int k=0;k<n;k++){ static const int pick[16]={0,0,1,2,3,3,4,4,5,6,7,8,8,9,10,10}; int i=pick[(int)(15.999f*srf(r))]; float w=5*lgn(r,.6f),g=0,z=srf(r);
   switch(i){ case 0: g=z<.5f?0:5*srf(r); break; case 1: g=z<.5f?50:0; break; case 2: g=1; break; case 3: g=z<.3f?0:3*srf(r); break; case 4: g=z<.5f?0:4*srf(r); break; case 5: g=z<.4f?0:3*srf(r); break; case 6: g=z<.5f?.35f:3*srf(r)-1.5f; break; case 7: g=z<.5f?0:2*srf(r)-1; break; case 8: g=3.6f*srf(r)-1.2f; break; case 9: g=2.4f*srf(r)-1.2f; break; case 10: g=1.4f*srf(r)-.7f; }
   if(z>=.95f) g=0; e->G[i]=g;e->W[i]=w; } if(srf(r)<.4f){ e->G[2]=1; e->W[2]=3*lgn(r,.5f); } } }
static float val(const Env*e,const float*x){ float sh[NC],v=0; shares(e->W,sh); for(int i=0;i<8;i++) if(sh[i]>0) v-=sh[i]*missv(x[i]-e->G[i]); return v; }
static void ob2(Env*e,float*o){ View w; view(&e->s,&w); float x[NC]; chans(e,x); pol(&w,&e->m,P,e->b); float k=golfy(e->G,e->W,x); for(int i=0;i<3;i++) e->b[i]*=k; plain(e->G,e->W,e->b); float f[10]; memcpy(f,e->s.g+3,16);memcpy(f+4,e->s.g+7,16);f[8]=e->s.g[13];f[9]=e->s.g[14]; obsv(&w,f,&e->m,e->b,o); vobs(e->G,e->W,x,o+NO); }
static void fresh(Env*e,uint64_t seed){ s_init(&e->s,seed); memset(&e->m,0,sizeof e->m); e->hc=8*srf(&e->s.r); e->chg=0; e->lp=.03f+.07f*srf(&e->s.r); e->gain=.92f+.16f*srf(&e->s.r); e->s.nz=.5f+.35f*srf(&e->s.r); e->s.kk=.14f+.16f*srf(&e->s.r); wish(e); }
static int only=-1; void env_only(int k){ only=k; }
void env_init(int n,long seed,float*o){ memcpy(P,P0,sizeof P); P[P_FACE]=9; NE=n;E=calloc(n,sizeof*E); for(int i=0;i<n;i++){ fresh(E+i,seed*1000003+i); ob2(E+i,o+i*NV);} }
/* st: per kind: score, holes, empties, V, ticks */
void env_step(const float*a,float*o,float*r,float*d,float*st){ for(int i=0;i<NE;i++){ Env*e=E+i; Sim*s=&e->s; float mv[3]={0},u[3],p0[2],x0[NC],x1[NC]; u[0]=CL(e->b[0]+a[3*i],2.7f);u[1]=CL(e->b[1]+a[3*i+1],1.7f);u[2]=CL(e->b[2]+a[3*i+2],1.f);
   if(e->kind==1&&e->tk%8==0){ chans(e,x0); foreman(e,x0); }
   chans(e,x0); float v0=val(e,x0); float s0=s->score; int em=s->empties,ho=s->holes; pull(s,p0); for(int k=0;k<8;k++){ low(s,u,p0,e->lp); for(int q=0;q<3;q++) s->cmd[q]*=e->gain; for(int q=0;q<2;q++){ s_step(s,1); for(int z=0;z<3;z++) mv[z]+=s->g[z]/16; } }
   e->hc=e->hc*.99787f+(s->holes-ho); chans(e,x1); float v1=val(e,x1); int emp=s->empties-em;
   float sh[NC]; shares(e->W,sh); mv[0]/=.3f;mv[1]/=.3f; r[i]=5*(v1-v0)-4*emp; for(int z=0;z<3;z++) if(sh[8+z]>0){ float q=sh[8+z]*missv((mv[z]-e->G[8+z])*(z==2?2:1)); r[i]-=1.5f*q; v1-=q; } float*q=st+5*e->kind; q[0]+=s->score-s0;q[1]+=s->holes-ho;q[2]+=emp;q[3]+=v1;q[4]++; d[i]=0;
   if(s->t>300+300*(i%8)/8.f){ d[i]=1; fresh(e,sru(&s->r)); } else if(++e->tk>8&&srf(&s->r)<(e->kind==2?.02f:.006f)){ d[i]=2; wish(e); if(e->kind==1){ chans(e,x1); foreman(e,x1);} }
   ob2(e,o+i*NV);} }

void means(float*m){ for(int i=0;i<NE;i++){ float x[NC]; chans(E+i,x); for(int k=0;k<NC;k++) m[k]+=x[k]; } }
