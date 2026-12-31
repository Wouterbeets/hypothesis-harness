#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
/* inverted pendulum: th''=(g/h) sin th - u ; u = ankle accel /h. dt 2ms. h .7 m; kick at t=1s */
static unsigned long long S; static double U(){S^=S<<13;S^=S>>7;S^=S<<17;return (S>>11)*(1.0/9007199254740992.0);}
static double N(){return sqrt(-2*log(U()+1e-300))*cos(6.283185307*U());}
#define NA 21
double g=9.81,h=.7,dt=.002,umax=3.0,P11,P12,P22,R=.02;
void lqr(double D){double w=g/h,a=1,b=D,c=w*D,d=1,B=-D;P11=P22=1;P12=0;for(int i=0;i<200000;i++){
 double pa=P11*a+P12*c,pb=P11*b+P12*d,pc=P12*a+P22*c,pd=P12*b+P22*d; /*PA*/
 double s=R*D+B*B*P22,k1=B*pc/s,k2=B*pd/s; double q1=D*1.0,q2=D*.1;
 double n11=q1+a*pa+c*pc-k1*B*pc,n12=a*pb+c*pd-k1*B*pd,n22=q2+b*pb+d*pd-k2*B*pd;P11=n11;P12=n12;P22=n22;}}
double cost(double t,double w,double a,double D){return P11*t*t+2*P12*t*w+P22*w*w+R*D*a*a;}
/* mode 0 per-action independent noise; 1 noise shared across actions; 2 indep + hold H ticks and judge the H-tick outcome;
   3 indep + switch only when gain > k sigma-of-difference; 4 shared + 40% wrong gain */
int run(int mode,int H,double sv,double kick,double*sw,double*jit){double t=0,w=0,cur=0;int n=0;*jit=0;
 for(int i=0;i<5000;i++){ if(i==500)w+=kick;
  int hold=(mode==2||mode==5)?H:1;
  if(i%hold==0){double best=1e300,ba=0,cc=0,sh=N()*sv;
   for(int j=0;j<=NA;j++){double a=j<NA?umax*(j-(NA-1)/2)/((NA-1)/2):cur;double D=dt*hold;
    double e=(mode==1||mode==4||mode==5)?sh:N()*sv;double ga=mode==4?1.4:1;
    double pt=t,pw=w;for(int q=0;q<hold;q++){pw+=dt*(g/h*sin(pt)-ga*a);pt+=dt*pw;}
    double c=cost(pt,pw+e,a,D);if(j==NA)cc=c;if(c<best){best=c;ba=a;}}
   if(mode==3){double sd=2*fabs(P12*t+P22*w)*sv*1.414+P22*sv*sv*2;if(cc-best<2*sd)ba=cur;}
   if(ba!=cur)n++;*jit+=fabs(ba-cur);cur=ba;}
  w+=dt*(g/h*sin(t)-cur);t+=dt*w; if(fabs(t)>.5){*sw=n;return 0;}}
 *sw=n;return 1;}
int main(){S=88172645463325252ULL;const char*nm[]={"indep/action","shared","indep hold16","indep margin2s","shared gain x1.4","shared hold16"};
 double svs[]={0,.0014,.0043,.0143,.05};
 for(int k=0;k<5;k++){printf("vel noise %.0f mm/s\n",svs[k]*h*1000);
 for(int m=0;m<6;m++){int H=16;lqr((m==2||m==5)?dt*H:dt);printf("  %-17s",nm[m]);
  for(int z=0;z<3;z++){double kick=(double[]){.2,.4,.6}[z];int ok=0;double s=0,J=0;for(int r=0;r<200;r++){double q,j;ok+=run(m,H,svs[k],kick,&q,&j);s+=q;J+=j;}printf(" kick%.1f %3d/200 sw%5.0f",kick,ok,s/200);}puts("");}}
}
