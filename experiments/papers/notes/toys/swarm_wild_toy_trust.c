#include <stdio.h>
#include <stdlib.h>
#include <math.h>
/* 200 forecasters, 8-dim outcome, 1 good one per regime, regime switches every 500 ticks. good err 1, others err sqrt(1+d2). */
static unsigned long long S=88172645463325252ULL; static double U(){S^=S<<13;S^=S>>7;S^=S<<17;return (S>>11)*(1.0/9007199254740992.0);}
static double N(){return sqrt(-2*log(U()+1e-300))*cos(6.283185307*U());}
#define M 200
int main(){for(double off=.5;off<2.1;off*=2){
 double ew[4][M]={{0}},w[2][M],al[4]={.02,.05,.1,.3};for(int i=0;i<M;i++)w[0][i]=w[1][i]=1./M;
 double right[6]={0},lat[6]={0};int nl[6]={0},T=200000,good=0,since=0,got[6]={0};
 for(int t=0;t<T;t++){if(t%500==0){good=(good+1+(int)(U()*(M-1)))%M;since=0;for(int k=0;k<6;k++)got[k]=0;}
  double y[8];for(int d=0;d<8;d++)y[d]=N();double L[M];
  for(int i=0;i<M;i++){double e=0;for(int d=0;d<8;d++){double r=y[d]+(i==good?0:off*(((i*7+d*13)%5)-2)/1.41);e+=r*r;}L[i]=e;if(i!=good&&0)L[i]=e;}
  for(int k=0;k<4;k++)for(int i=0;i<M;i++)ew[k][i]+=al[k]*(L[i]-ew[k][i]);
  for(int k=0;k<2;k++){double a=k?0.002:0,mn=1e300,s=0;for(int i=0;i<M;i++)if(L[i]<mn)mn=L[i];
   for(int i=0;i<M;i++){w[k][i]*=exp(-.5*(L[i]-mn));if(w[k][i]<1e-300)w[k][i]=1e-300;s+=w[k][i];}for(int i=0;i<M;i++)w[k][i]=(1-a)*w[k][i]/s+a/M;}
  since++;for(int k=0;k<6;k++){int b=0;for(int i=1;i<M;i++){if(k<4?ew[k][i]<ew[k][b]:w[k-4][i]>w[k-4][b])b=i;}
   if(b==good){right[k]++;if(!got[k]){got[k]=1;lat[k]+=since;nl[k]++;}}}}
 const char*n[]={"ewma .02","ewma .05","ewma .1","ewma .3","bayes no share","fixed share .002"};
 printf("offset %.1f\n",off);for(int k=0;k<6;k++)printf("  %-17s right %.3f  mean first-hit %.1f ticks (found %d/400)\n",n[k],right[k]/T,nl[k]?lat[k]/nl[k]:-1,nl[k]);}}
