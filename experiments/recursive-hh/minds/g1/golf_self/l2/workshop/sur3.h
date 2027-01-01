/* surrogate: learned gait (linear per phase), exact shoe boxes, ball contact as an impulse, golf rules */
#include "ghyb.h"
#ifndef NOIS
#define NOIS .75f
#endif
#define DEC(v) (.146f*tanhf((v)*3.03f))
typedef struct { uint64_t s; } SR; static inline uint64_t sru(SR*r){ uint64_t z=(r->s+=0x9e3779b97f4a7c15ull); z=(z^(z>>30))*0xbf58476d1ce4e5b9ull; z=(z^(z>>27))*0x94d049bb133111ebull; return z^(z>>31);} 
static inline float srf(SR*r){return (sru(r)>>40)*(1.f/16777216);} static inline float srn(SR*r){ float a=0; uint64_t z=sru(r); for(int i=0;i<4;i++) a+=((z>>(16*i))&65535); z=sru(r); for(int i=0;i<4;i++) a+=((z>>(16*i))&65535); return (a*(1.f/65536)-4)*1.2247f; }
typedef struct { float x,y,yaw,g[18],pc[3],zz[16],ph; float bx,by,vx,vy,rx,ry; float hx,hy; float charge; float cmd[3]; float nz,kk; float score,was; int holes,empties,outs; double t; SR r; } Sim;
#ifndef KK
#define KK .3f
#endif
static void s_hole(Sim*s){ for(int k=0;k<200;k++){ s->hx=6*srf(&s->r)-3; s->hy=6*srf(&s->r)-3; float z=hypotf(s->hx-s->bx,s->hy-s->by); if(z>2.5f&&z<5) break;} s->was=hypotf(s->hx-s->bx,s->hy-s->by); }
static void s_init(Sim*s,uint64_t seed){ memset(s,0,sizeof*s); s->r.s=seed; float th=6.2832f*srf(&s->r),rr=.8f+srf(&s->r); s->x=2*srf(&s->r)-1;s->y=2*srf(&s->r)-1;s->yaw=6.28f*srf(&s->r);
 float g0[18]={0,0,0,-.03,.11,.02,-.11,0,0,0,0,0,0,.05,.05,0,0,0}; memcpy(s->g,g0,72); s->nz=NOIS;s->kk=KK; s->ph=srf(&s->r); s->bx=s->x+rr*cosf(th);s->by=s->y+rr*sinf(th);s_hole(s);s->charge=.3f+.7f*srf(&s->r);}

#define DT .04f
#ifndef NOIS
#define NOIS 1.f
#endif
static inline float tanhq(float x){ x=x>4.97f?4.97f:x<-4.97f?-4.97f:x; float q=x*x; return x*(135135+q*(17325+q*(378+q)))/(135135+q*(62370+q*(3150+q*28))); }
static const float GSC[18]={2,2,.7f,6,6,6,6,.8f,.8f,.8f,.8f,4,4,20,20,5,5,20};
/* 40 ms */
static inline int s_step(Sim*s,int noise){
  float in[25]; in[0]=1; for(int i=0;i<18;i++) in[1+i]=s->g[i]*GSC[i]; in[19]=s->cmd[0]*2;in[20]=s->cmd[1]*3;in[21]=s->cmd[2];in[22]=s->pc[0]*2;in[23]=s->pc[1]*3;in[24]=s->pc[2]; memcpy(s->pc,s->cmd,12);
  int k=(int)(s->ph*40+.5f)%40; float y[16] __attribute__((aligned(64)))={0}; for(int i=0;i<25;i++){ float v=in[i]; for(int j=0;j<16;j++) y[j]+=v*LB[k][i][j]; }
  float x[28]; memcpy(x,in+1,96); { float a=6.2831853f*(k*.025f); x[24]=sinf(a);x[25]=cosf(a);x[26]=2*x[24]*x[25];x[27]=2*x[25]*x[25]-1; }
  float h1[GH] __attribute__((aligned(64))),h2[GH] __attribute__((aligned(64))),z[32] __attribute__((aligned(64))); 
  for(int j=0;j<GH;j++) h1[j]=Gb0[j]; for(int i=0;i<28;i++){ float v=x[i]; for(int j=0;j<GH;j++) h1[j]+=v*GW0[i][j]; } for(int j=0;j<GH;j++) h1[j]=tanhq(h1[j]);
  for(int j=0;j<GH;j++) h2[j]=Gb1[j]; for(int i=0;i<GH;i++){ float v=h1[i]; for(int j=0;j<GH;j++) h2[j]+=v*GW1[i][j]; } for(int j=0;j<GH;j++) h2[j]=tanhq(h2[j]);
  for(int j=0;j<32;j++) z[j]=Gb2[j]; for(int i=0;i<GH;i++){ float v=h2[i]; for(int j=0;j<32;j++) z[j]+=v*GW2[i][j]; }
  for(int j=0;j<15;j++) y[j]+=RSD[j]*3*tanhq(z[j]/3);
  if(noise){ float e[15]; for(int i=0;i<15;i++) e[i]=srn(&s->r); for(int o=0;o<15;o++){ float q=0; for(int i=0;i<=o;i++) q+=GCH[o][i]*e[i]; s->zz[o]=GRHO[o]*s->zz[o]+sqrtf(1-GRHO[o]*GRHO[o])*q; y[o]+=s->nz*s->zz[o]*RSD[o]*expf(3*tanhq(z[15+o]/3-.3f)); } }
  float *g=s->g,c=cosf(s->yaw),sn=sinf(s->yaw); float f0[2][4],f1[2][4];
  for(int q=0;q<2;q++){ float a=g[3+2*q],b=g[4+2*q]; f0[q][0]=s->x+c*a-sn*b; f0[q][1]=s->y+sn*a+c*b; f0[q][2]=g[13+q]; f0[q][3]=s->yaw+g[11+q]; }
  g[0]+=y[0];g[1]+=y[1];g[2]+=y[2]; for(int i=0;i<11;i++) g[7+i]+=y[3+i]; float w=g[2]*DT; 
  /* my frame turns while the velocities are given in the new one: world move with the new heading, as the differences were made */
  s->yaw+=w; c=cosf(s->yaw);sn=sinf(s->yaw); s->x+=(c*g[0]-sn*g[1])*DT; s->y+=(sn*g[0]+c*g[1])*DT;
  for(int q=0;q<2;q++){ f1[q][0]=f0[q][0]+(c*g[7+2*q]-sn*g[8+2*q])*DT; f1[q][1]=f0[q][1]+(sn*g[7+2*q]+c*g[8+2*q])*DT; float a=f1[q][0]-s->x,b=f1[q][1]-s->y; g[3+2*q]=c*a+sn*b; g[4+2*q]=-sn*a+c*b; f1[q][2]=g[13+q]; f1[q][3]=s->yaw+g[11+q]; }
  for(int i=0;i<18;i++) g[i]=fmaxf(GLO[i],fminf(GHI[i],g[i]));
  s->ph+=fmaxf(0,fminf(.12f,y[14]*.05f)); if(s->ph>=1) s->ph-=1; s->t+=DT;
  float dx=s->bx-s->x,dy=s->by-s->y; int hit=0;
  if(dx*dx+dy*dy<.45f) for(int u=0;u<8;u++){ float a=(u+.5f)/8; 
    for(int q=0;q<2;q++){ float px=f0[q][0]*(1-a)+f1[q][0]*a,py=f0[q][1]*(1-a)+f1[q][1]*a,pz=f0[q][2]*(1-a)+f1[q][2]*a,yw=f1[q][3],fvx=(f1[q][0]-f0[q][0])*25,fvy=(f1[q][1]-f0[q][1])*25;
      float ex=s->bx-px,ey=s->by-py; if(ex*ex+ey*ey>.06f) continue; float cc=cosf(yw),ss=sinf(yw),lx=cc*ex+ss*ey,ly=-ss*ex+cc*ey,lz=.11f-pz-.01f;
      lx-=fmaxf(-.095f,fminf(.095f,lx)); ly-=fmaxf(-.035f,fminf(.035f,ly)); lz-=fmaxf(-.04f,fminf(.04f,lz)); float d=sqrtf(lx*lx+ly*ly+lz*lz); if(d>=.11f) continue;
      float nx=cc*lx-ss*ly,ny=ss*lx+cc*ly,hh=sqrtf(nx*nx+ny*ny); if(hh<1e-5f) continue; nx/=hh;ny/=hh; float rel=(fvx-s->vx)*nx+(fvy-s->vy)*ny;
      if(rel>0){ hit=1; s->vx+=s->kk*rel*nx; s->vy+=s->kk*rel*ny; float tr=-(fvx-s->vx)*ny+(fvy-s->vy)*nx; s->vx-=.04f*tr*ny; s->vy+=.04f*tr*nx; }
      s->bx+=nx*(.11f-d)*.2f; s->by+=ny*(.11f-d)*.2f; }
    float sx=s->rx-s->vx,sy=s->ry-s->vy,m=sqrtf(sx*sx+sy*sy); if(m>1e-5f){ float gg=fminf(6.9f*.005f,m/3.5f)/m; s->vx+=sx*gg;s->vy+=sy*gg;s->rx-=2.5f*sx*gg;s->ry-=2.5f*sy*gg; }
    float sp=sqrtf(s->vx*s->vx+s->vy*s->vy),f=sp>1e-4f?fmaxf(0,1-DEC(sp)*.005f/sp):0; s->vx*=f;s->vy*=f;s->rx*=f;s->ry*=f; s->bx+=s->vx*.005f; s->by+=s->vy*.005f; }
  else { float sp=sqrtf(s->vx*s->vx+s->vy*s->vy),f=sp>1e-4f?fmaxf(0,1-DEC(sp)*DT/sp):0; s->vx*=f;s->vy*=f;s->rx=s->vx;s->ry=s->vy; s->bx+=s->vx*DT; s->by+=s->vy*DT; }
  float far=hypotf(s->hx-s->bx,s->hy-s->by); s->score+=s->was-far; s->was=far;
  if(far<.4f){ s->holes++; s_hole(s); hit|=2; }
  if(fabsf(s->bx)>5||fabsf(s->by)>5){ s->outs++; float th=6.2832f*srf(&s->r); s->bx=2.5f*cosf(th);s->by=2.5f*sinf(th);s->vx=s->vy=s->rx=s->ry=0; s->was=hypotf(s->hx-s->bx,s->hy-s->by);}
  s->charge-=DT*(1/600.f+fminf(1,hypotf(g[0],g[1])/.6f)/90); if(hypotf(s->x,s->y)<.6f) s->charge=fminf(1,s->charge+.1f*DT);
  if(s->charge<=0){ s->empties++; s->charge=.5f; s->t+=20; }
  return hit; }
