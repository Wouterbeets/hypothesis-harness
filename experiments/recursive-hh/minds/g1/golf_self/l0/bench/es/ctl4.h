// the controller: pretrained walker + few learned numbers. cmd in order units (0.3 m/s, 0.3 m/s, rad/s)
typedef struct{double om[3],gr[3],cmd[3],v[3],q[15],dq[15],lean[2],sp[2],near;float play,bx,by,ax,ay,bvx,bvy;}In;
typedef struct{Walker w;float tg[12],f[3],pc[3],I[3];double ph;int k,on;}Ctl;
enum{GX,CX,LX,GY,LY,GW,LW,KPX,KPY,KPW,DX,DY,DW,HZ,HZV,BX,BY,BW,TP,TD,TR,TRD,TVX,TVY,LFT,MR};   // gain, curve, limit... 
static const float P0[96]={[GX]=.3,[LX]=.8,[GY]=.3,[LY]=.5,[GW]=1,[LW]=1,[HZ]=1.25,[TP]=-.1,[TD]=-.05,[TR]=-.075,[TRD]=-.035};
static const float S0[96]={[GX]=.05,[CX]=.01,[LX]=.1,[GY]=.05,[LY]=.1,[GW]=.15,[LW]=.15,[KPX]=.05,[KPY]=.05,[KPW]=.1,[DX]=.05,[DY]=.05,[DW]=.1,[HZ]=.03,[HZV]=.1,[BX]=.02,[BY]=.02,[BW]=.02,[TP]=.03,[TD]=.015,[TR]=.03,[TRD]=.015,[TVX]=.02,[TVY]=.02,
 [26]=.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,.02,
 [64]=.2,.4,.4,.15,.1,.4,.4,.15,.5,.2,.1,.5,.5,.15,.4,.15,.08,.4,.4,.1};
// 26..63: residual joint targets. Mirror symmetric: 6 joints x 6 features (side-relative): 1, |cmd vx|signed, sin, cos, lean fwd rate, lean side(signed)
static const float SG[6]={1,-1,-1,1,1,-1};
static void ctl(const float*p,Ctl*c,const In*x,float*a){
  const float g[3]={p[GX],p[GY],p[GW]},L[3]={p[LX],p[LY],p[LW]},kp[3]={p[KPX],p[KPY],p[KPW]},kd[3]={p[DX],p[DY],p[DW]},b[3]={p[BX],p[BY],p[BW]};static const float sc[3]={2,2,.25};
  float cm[3],od[3]={x->cmd[0],x->cmd[1],x->cmd[2]};
  if(x->play>0){ const float*r=p+64;float bd=hypotf(x->bx,x->by),gt=x->play*fmaxf(0,fminf(1,(1.3f-bd)/.4f)),be=x->bx*x->ax+x->by*x->ay,as=x->by*x->ax-x->bx*x->ay;      // my own eye on the ball: small corrections of the order
    float ev[8]={1,x->bx-.3f,fabsf(x->by),x->ax,x->bvx,be-.3f,fabsf(as),x->v[0]*.3f},od1[6]={x->by,x->ay,x->bvy,as,x->by*x->ax,x->v[1]*.3f},q=0,h=0,z=0;
    for(int i=0;i<8;i++)q+=r[i]*ev[i];for(int i=0;i<6;i++)h+=r[8+i]*od1[i],z+=r[14+i]*od1[i];
    od[0]=cl(od[0]+gt*cl(q,1.5f),2.6f);od[1]=cl(od[1]+gt*cl(h,1.5f),1.8f);od[2]=cl(od[2]+gt*cl(z,.8f),1); }
  for(int i=0;i<3;i++){float o=od[i];if(!c->on)c->pc[i]=o,c->f[i]=x->v[i];c->pc[i]+=.01/.25*(o-c->pc[i]);c->f[i]+=.01/.15*(x->v[i]-c->f[i]);
    float y=g[i]*o+(i==0?p[CX]*o*fabsf(o):0);y=cl(y,L[i]);y+=b[i]+kd[i]*(o-c->pc[i])+kp[i]*(o-c->f[i]);cm[i]=cl(y,L[i]*1.3);}
  c->on=1;
  c->ph+=.01*(p[HZ]+p[HZV]*fmaxf(0,hypotf(cm[0],cm[1])-.5f));c->ph-=floor(c->ph);
  float s=sin(2*M_PI*c->ph),co=cos(2*M_PI*c->ph);
  if(c->k%2==0){float o[47],y[12];for(int i=0;i<3;i++)o[i]=.25f*x->om[i],o[3+i]=x->gr[i],o[6+i]=sc[i]*cm[i];for(int i=0;i<12;i++)o[9+i]=x->q[i]-WALKER_Q0[i],o[21+i]=.05f*x->dq[i],o[33+i]=c->w.last[i];o[45]=s;o[46]=co;walker_net(&W,&c->w,o,y);for(int i=0;i<12;i++)c->tg[i]=WALKER_Q0[i]+.25f*y[i];}
  c->k++;
  for(int l=0;l<2;l++){float m=l?-1:1,ft[6]={1,cm[0],m*s,m*co,(float)x->lean[0],m*(float)x->lean[1]};for(int j=0;j<6;j++){float d=0;for(int k=0;k<6;k++)d+=p[26+6*j+k]*ft[k];a[6*l+j]=c->tg[6*l+j]+(l?SG[j]:1)*d;}}
  a[12]=0;a[13]=p[TR]*x->lean[1]+p[TRD]*x->sp[0]+p[TVY]*cm[1];a[14]=p[TP]*x->lean[0]+p[TD]*x->sp[1]+p[TVX]*cm[0];
}
