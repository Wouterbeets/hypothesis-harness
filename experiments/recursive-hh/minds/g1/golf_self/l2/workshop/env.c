#define NOMAIN
#include "psim.c"
#include "obs.h"
typedef struct { Sim s; Mem m; float b[3],lp; float gain; } Env; static Env*E; static int NE;
static float P[NPAR];
static void ob(Env*e,float*o){ View w; view(&e->s,&w); pol(&w,&e->m,P,e->b); obsv(&w,e->s.g+3,&e->m,e->b,o); }
/* feet z in g[13],g[14]; foot vel g[7..10] : pack */
static void ob2(Env*e,float*o){ View w; view(&e->s,&w); pol(&w,&e->m,P,e->b); float f[10]; memcpy(f,e->s.g+3,16);memcpy(f+4,e->s.g+7,16);f[8]=e->s.g[13];f[9]=e->s.g[14]; obsv(&w,f,&e->m,e->b,o); }
static void fresh(Env*e,uint64_t seed){ s_init(&e->s,seed); memset(&e->m,0,sizeof e->m); e->lp=.03f+.07f*srf(&e->s.r); e->gain=.92f+.16f*srf(&e->s.r); e->s.nz=.5f+.35f*srf(&e->s.r); e->s.kk=.14f+.16f*srf(&e->s.r); }
void env_init(int n,long seed,float*o){ memcpy(P,P0,sizeof P); P[P_FACE]=9; NE=n;E=calloc(n,sizeof*E); for(int i=0;i<n;i++){ fresh(E+i,seed*1000003+i); ob2(E+i,o+i*NO);} }
/* a: additions to the base's speeds (units) */
void env_step(const float*a,float*o,float*r,float*d,float*st){ for(int i=0;i<NE;i++){ Env*e=E+i; Sim*s=&e->s; float u[3],p0[2]; u[0]=CL(e->b[0]+a[3*i],2.7f);u[1]=CL(e->b[1]+a[3*i+1],1.7f);u[2]=CL(e->b[2]+a[3*i+2],1.f);
   float s0=s->score,c0=s->charge; int em=s->empties,ho=s->holes; pull(s,p0); for(int k=0;k<8;k++){ low(s,u,p0,e->lp); for(int q=0;q<3;q++) s->cmd[q]*=e->gain; for(int q=0;q<2;q++) s_step(s,1); }
   r[i]=s->score-s0-2.f*(s->empties-em); st[0]+=s->score-s0; st[1]+=s->holes-ho; st[2]+=s->empties-em; d[i]=0; 
   if(s->t>300+300*(i%8)/8.f){ d[i]=1; fresh(e,sru(&s->r)); }
   ob2(e,o+i*NO);} }
