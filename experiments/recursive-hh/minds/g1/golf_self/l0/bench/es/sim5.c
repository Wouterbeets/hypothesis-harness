// goto bench: walker with parameters. usage: sim eval PARAMS N SEED  | sim es PARAMS OUT GENS POP SIGMA SEED
#include <mujoco/mujoco.h>
#include <stdlib.h>
#include <time.h>
#include "/tmp/gw/rh/inject/walker/walker.h"
#define NP 64
static WalkerW W; static mjModel*M; static mjData*D; static int tor,pel,fl,fr; static double q0[64];
typedef struct{unsigned long s;}R; static double U(R*r){r->s=r->s*6364136223846793005ul+1442695040888963407ul;return (r->s>>20)/17592186044416.0;}
static double N(R*r){return sqrt(-2*log(U(r)+1e-12))*cos(6.2831853*U(r));}
static float cl(float x,float m){return x>m?m:x<-m?-m:x;}
#include "ctl.h"
#include "boss4.h"
static int ball;
typedef struct{double score,reach,falls,speed,t;}Res;
static void boss(const float*X,double*o){float z[15],a[48],b[48];for(int i=0;i<15;i++)z[i]=cl((X[i]-Bm[i])/Bs[i],5);
 for(int j=0;j<48;j++){float q=b0[j];for(int i=0;i<15;i++)q+=z[i]*B0[i*48+j];a[j]=tanhf(q);}for(int j=0;j<48;j++){float q=b1[j];for(int i=0;i<48;i++)q+=a[i]*B1[i*48+j];b[j]=tanhf(q);}
 static const float L[3]={2.6,1.8,1};for(int j=0;j<3;j++){float q=b2[j];for(int i=0;i<48;i++)q+=b[i]*B2[i*3+j];o[j]=L[j]*cl(q,1);}}
static Res run(const float*p,unsigned long seed,double T,int mode){
  R r={seed*7919+13};for(int i=0;i<5;i++)U(&r);mj_resetData(M,D);memcpy(D->qpos,q0,8*M->nq);Ctl c;memset(&c,0,sizeof c);
  const double k=.3;for(int s=0;s<12;s+=6){D->qpos[7+s]=-k;D->qpos[10+s]=2*k;D->qpos[11+s]=-k;}
  mj_forward(M,D);double lo=1e9;for(int g=0;g<M->ngeom;g++)if(M->geom_type[g]!=mjGEOM_PLANE&&M->geom_contype[g]==1)lo=fmin(lo,D->geom_xpos[3*g+2]-M->geom_size[3*g]);D->qpos[2]-=lo;
  double*b=D->qpos+22,*bv=D->qvel+21,far=.4+1.1*U(&r),th=6.2831853*U(&r),hx,hy;b[0]=far*cos(th);b[1]=far*sin(th);b[2]=.11;
#define HOLE {double f=2.5+2*U(&r),h=6.2831853*U(&r);hx=b[0]+f*cos(h);hy=b[1]+f*sin(h);was=f;}
  double was;HOLE mj_forward(M,D);Res z={0};double ord[3]={0};float a[15];int n=T/.01;z.t=T;
  for(int i=0;i<n;i++){
    mj_subtreeVel(M,D);const double*cm=D->subtree_com+3*pel,*cv=D->subtree_linvel+3*pel,*Rm=D->xmat+9*pel,*To=D->xmat+9*tor;double yaw=atan2(Rm[3],Rm[0]),co=cos(yaw),sn=sin(yaw);
    double mz=fmin(D->xpos[3*fl+2],D->xpos[3*fr+2]);
    if(cm[2]-mz<.5||To[8]<.7){z.falls++;z.t=i*.01;z.score-=1.5;break;}
    double ad=hypot(hx-b[0],hy-b[1]);z.score+=was-ad;was=ad;if(ad<.4){z.reach++;HOLE ad=was;}
    double dx=b[0]-cm[0],dy=b[1]-cm[1],bd=hypot(dx,dy);double w[6];mj_objectVelocity(M,D,mjOBJ_BODY,tor,w,1);
    In in;in.v[0]=(co*cv[0]+sn*cv[1])/.3;in.v[1]=(-sn*cv[0]+co*cv[1])/.3;in.v[2]=w[2];
#define FX(x,y) (co*(x)+sn*(y))
#define FY(x,y) (-sn*(x)+co*(y))
    if(i%8==0){double s=bd>2.4?2.4/bd:1,ax=(hx-b[0])/ad,ay=(hy-b[1])/ad,X=FX(dx,dy)*s,Y=FY(dx,dy)*s;double B=bd*s;float q[15]={X,Y,fmin(4,1/(B+.15)),X/(B+.1),Y/(B+.1),FX(ax,ay),FY(ax,ay),fmin(ad,3),FX(bv[0],bv[1])/.3,FY(bv[0],bv[1])/.3,(dx*ax+dy*ay)*s,(dy*ax-dx*ay)*s,in.v[0],in.v[1],in.v[2]};boss(q,ord);}
    for(int k=0;k<3;k++){in.om[k]=D->qvel[3+k];in.gr[k]=-Rm[6+k];in.cmd[k]=ord[k];}
    for(int k=0;k<15;k++)in.q[k]=D->qpos[7+k],in.dq[k]=D->qvel[6+k];in.lean[0]=To[6]/.2;in.lean[1]=To[7]/.2;in.sp[0]=w[0];in.sp[1]=w[1];in.near=bd;
    ctl(p,&c,&in,a);for(int k=0;k<15;k++)D->ctrl[k]=a[k];
    z.speed+=hypot(cv[0],cv[1])*.01;
    for(int s=0;s<5;s++)mj_step(M,D); mj_kinematics(M,D);mj_comPos(M,D);mj_comVel(M,D);
  }
  z.speed/=z.t;return z;}
static Res rungoto(const float*p,unsigned long seed,double T,int mode){
  R r={seed*7919+13};for(int i=0;i<5;i++)U(&r);double kk=1.2+1.3*U(&r),kw=1+U(&r);int far1=U(&r)<.5;mj_resetData(M,D);memcpy(D->qpos,q0,8*M->nq);Ctl c;memset(&c,0,sizeof c);
  const double k=.3;for(int s=0;s<12;s+=6){D->qpos[7+s]=-k;D->qpos[10+s]=2*k;D->qpos[11+s]=-k;} double Q[15];memcpy(Q,D->qpos+7,120);
  D->qpos[22]=40;D->qpos[24]=.11;mj_forward(M,D);double lo=1e9;for(int g=0;g<M->ngeom;g++)if(M->geom_type[g]!=mjGEOM_PLANE&&M->geom_contype[g]==1)lo=fmin(lo,D->geom_xpos[3*g+2]-M->geom_size[3*g]);D->qpos[2]-=lo;mj_forward(M,D);
  Res z={0};double gx=0,gy=0,gw=0,d0=0,ti=0;int nx=1;double ord[3]={0},nextk=0;float V[3]={0},a[15];
  double lastd=0;int n=T/.01;z.t=T;
  for(int i=0;i<n;i++){
    mj_subtreeVel(M,D);const double*cm=D->subtree_com+3*pel,*cv=D->subtree_linvel+3*pel,*Rm=D->xmat+9*pel,*To=D->xmat+9*tor;double yaw=atan2(Rm[3],Rm[0]),co=cos(yaw),sn=sin(yaw);
    double mz=fmin(D->xpos[3*fl+2],D->xpos[3*fr+2]);
    if(cm[2]-mz<.5||To[8]<.7){z.falls++;z.t=i*.01;z.score-=3;break;}
    double dx=gx-cm[0],dy=gy-cm[1],dist=hypot(dx,dy),dw=remainder(gw-yaw,2*M_PI);
    if(nx||(dist<.15&&fabs(dw)<.4)||ti>12){ if(!nx&&ti<=12)z.reach++,z.score+=.5+.4*d0; nx=0;ti=0;double far=U(&r)<.4?1.5+2.5*U(&r):.2+1.3*U(&r),th=6.2831853*U(&r);gx=cm[0]+far*cos(th);gy=cm[1]+far*sin(th);gw=yaw+(2*U(&r)-1)*(U(&r)<.3?3:1);dx=gx-cm[0];dy=gy-cm[1];dist=far;dw=remainder(gw-yaw,2*M_PI);d0=dist+.4*fabs(dw);}
    ti+=.01;
    if(i%8==0){double fx=co*dx+sn*dy,fy=-sn*dx+co*dy;ord[0]=cl(fx/.3*kk,2.5);ord[1]=cl(fy/.3*kk,1.8);ord[2]=cl(kw*dw,1);if(far1&&dist>1.2){double al=atan2(fy,fx);ord[2]=cl(kw*al,1);if(fabs(al)>.9)ord[0]*=.3;};}
    double w[6];mj_objectVelocity(M,D,mjOBJ_BODY,tor,w,1);
    In in;for(int k=0;k<3;k++){in.om[k]=D->qvel[3+k];in.gr[k]=-Rm[6+k];in.cmd[k]=ord[k];}in.v[0]=(co*cv[0]+sn*cv[1])/.3;in.v[1]=(-sn*cv[0]+co*cv[1])/.3;in.v[2]=w[2];
    for(int k=0;k<15;k++)in.q[k]=D->qpos[7+k],in.dq[k]=D->qvel[6+k];in.lean[0]=To[6]/.2;in.lean[1]=To[7]/.2;in.sp[0]=w[0];in.sp[1]=w[1];in.near=dist;
    ctl(p,&c,&in,a);           // a: joint targets for 12 legs, 3 waist
    for(int k=0;k<15;k++)D->ctrl[k]=a[k];
    z.speed+=hypot(cv[0],cv[1])*.01;
    for(int s=0;s<5;s++)mj_step(M,D); mj_kinematics(M,D);mj_comPos(M,D);mj_comVel(M,D);
  }
  {const double*cm=D->subtree_com+3*pel,*Rm=D->xmat+9*pel;double dw=remainder(gw-atan2(Rm[3],Rm[0]),2*M_PI);z.score+=fmax(-1,1-(hypot(gx-cm[0],gy-cm[1])+.4*fabs(dw))/d0)*(.35+.3*d0);}
  z.speed/=z.t;return z;}
static void rd(const char*f,float*p){memcpy(p,P0,sizeof P0);FILE*h=fopen(f,"r");if(h){for(int i=0;i<NP;i++)if(fscanf(h,"%f",p+i)!=1)break;fclose(h);}}
int main(int c,char**v){char e[500];M=mj_loadXML("/tmp/gw/rh/assets/g1_ball.xml",0,e,500);if(!M){puts(e);return 1;}D=mj_makeData(M);memcpy(q0,M->key_qpos,8*M->nq);walker_load(&W,"/tmp/gw/rh/inject/walker/walker.f32");
  tor=mj_name2id(M,mjOBJ_BODY,"torso_link");pel=mj_name2id(M,mjOBJ_BODY,"pelvis");fl=mj_name2id(M,mjOBJ_BODY,"left_ankle_roll_link");fr=mj_name2id(M,mjOBJ_BODY,"right_ankle_roll_link");
  float p[NP];rd(v[2],p);
  if(!strcmp(v[1],"eval")){int n=atoi(v[3]);for(int i=5;i+1<c;i+=2)p[atoi(v[i])]=atof(v[i+1]);Res s={0};for(int i=0;i<n;i++){Res z=run(p,atoi(v[4])+i,60,0);s.score+=z.score;s.reach+=z.reach;s.falls+=z.falls;s.speed+=z.speed*z.t;s.t+=z.t;}printf("per min: score %.2f reach %.2f falls %.2f speed %.2f\n",s.score/s.t*60,s.reach/s.t*60,s.falls/s.t*60,s.speed/s.t);{Res s={0};for(int i=0;i<2*n;i++){Res z=rungoto(p,atoi(v[4])+i,30,0);s.score+=z.score;s.reach+=z.reach;s.falls+=z.falls;s.t+=z.t;}printf("     goto: score %.2f reach %.2f falls %.2f\n",s.score/s.t*60,s.reach/s.t*60,s.falls/s.t*60);}return 0;}
  // antithetic ES with per-parameter scales and rank weights
  int G=atoi(v[4]),P=atoi(v[5]);float sg=atof(v[6]);unsigned long sd=atoi(v[7]);double secs=atof(v[8]);R r={sd};static float E[256][NP];double f[512],m[NP]={0},vv[NP]={0};struct timespec t0,t1;clock_gettime(CLOCK_MONOTONIC,&t0);
  for(int g=0;g<G;g++){double mean=0,fa=0;for(int k=0;k<P;k++){for(int j=0;j<NP;j++)E[k][j]=N(&r);for(int s=0;s<2;s++){float q[NP];for(int j=0;j<NP;j++)q[j]=p[j]+(s?-1:1)*sg*S0[j]*E[k][j];Res a=run(q,sd*100000+g*64+k%64,20,0),b=rungoto(q,sd*100000+g*64+k%64,12,0);f[2*k+s]=a.score+.3*b.score;mean+=f[2*k+s];fa+=a.falls+b.falls;}}
    double ab=0;for(int k=0;k<P;k++)ab+=fabs(f[2*k]-f[2*k+1]);ab=ab/P+1e-6;
    for(int j=0;j<NP;j++){double q=0;for(int k=0;k<P;k++)q+=(f[2*k]-f[2*k+1])/ab*E[k][j];q/=P;m[j]=.8*m[j]+.2*q;p[j]+=S0[j]*sg*.9*m[j]*1.5;(void)vv;}
    clock_gettime(CLOCK_MONOTONIC,&t1);double el=t1.tv_sec-t0.tv_sec;if(g%5==0){printf("g%d mean %.3f falls %.3f  %.0fs\n",g,mean/2/P,fa/2/P,el);fflush(stdout);FILE*h=fopen(v[3],"w");for(int j=0;j<NP;j++)fprintf(h,"%.5f ",p[j]);fclose(h);}if(el>secs)break;}
  FILE*h=fopen(v[3],"w");for(int j=0;j<NP;j++)fprintf(h,"%.5f ",p[j]);fclose(h);}
