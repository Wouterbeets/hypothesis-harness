/* base policy. All in metres, my heading. out: wished speed in units (0.3 m/s), spin */
typedef struct { float bx,by,bvx,bvy,hx,hy,vx,vy,w,px,py,ch; } View;
typedef struct { int chg,push,side; } Mem;
enum { P_OFF,P_STAND,P_ENT,P_OUT,P_KP,P_VP,P_LEAD,P_RING,P_CHL,P_CHD,P_CHH,P_FACE,P_OPP,P_SPD,P_TMAX,P_WAIT,P_BEH,P_FAR,P_SINKM,P_YK,P_VFAR,P_EDGE,NPAR };
static const char *PN[NPAR]={"OFF","STAND","ENT","OUT","KP","VP","LEAD","RING","CHL","CHD","CHH","FACE","OPP","SPD","TMAX","WAIT","BEH","FAR","SINKM","YK","VFAR","EDGE"};
static float P0[NPAR]={.09,.31,.06,.25,6,1.8,.25,.48,.10,.03,.95,1.2,.5,.45,3,.6,.2,1.6,.3,1.5,2.3,.05};
#define CL(v,m) ((v)>(m)?(m):(v)<-(m)?-(m):(v))
static inline float decel(float v){ return .146f*tanhf(v*3.03f); }      /* measured: rolling friction .146, but nearly viscous below .3 m/s */
static inline float reachof(float v){ float q=sqrtf(v*v+.1089f); return (.5f*v*q+.05445f*logf((v+q)/.33f))/.146f; }
static inline void rollto(const View*w,float t,float*x,float*y,float*vx,float*vy){ float v0=hypotf(w->bvx,w->bvy)+1e-5f,v=v0,s=0,h=t/8; for(int i=0;i<8;i++){ float m=v-decel(v)*h*.5f; if(m<0) m=0; s+=m*h; v-=decel(m)*h; if(v<0) v=0; } *x=w->bx+w->bvx/v0*s;*y=w->by+w->bvy/v0*s;*vx=w->bvx/v0*v;*vy=w->bvy/v0*v; }
static void pol(const View*w,Mem*m,const float*P,float*out){
  float pd=hypotf(w->px,w->py),ch=w->ch,ux,uy,yaw,bsp=hypotf(w->bvx,w->bvy);
  float hx=w->hx-w->bx,hy=w->hy-w->by,hd=hypotf(hx,hy)+1e-4f;
  /* does it sink by itself? */
  float reach=reachof(bsp),al=bsp>.05f?(hx*w->bvx+hy*w->bvy)/bsp:0,ac=bsp>.05f?fabsf(hx*w->bvy-hy*w->bvx)/bsp:9; int sink=al>0&&ac<P[P_SINKM]&&reach>al-sqrtf(fmaxf(0,.16f-ac*ac))+.05f;
  if(ch<P[P_CHL]+P[P_CHD]*pd) m->chg=1;
  if(pd<.6f&&ch<.7f) m->chg=1; if(sink&&ch<P[P_OPP]-.15f*pd) m->chg=1; if(ch>P[P_CHH]) m->chg=0;
  if(m->chg){ float s=pd<.35f?0:fminf(2.4f,pd*4)/(pd+1e-3f); ux=w->px*s;uy=w->py*s; yaw=pd>1?atan2f(w->py,w->px):0; m->push=0; }
  else {
    float bx,by,bvx,bvy,tb=.2f;
    if(m->push) rollto(w,.2f,&bx,&by,&bvx,&bvy);
    else { tb=.3f; for(int i=0;i<4;i++){ rollto(w,tb,&bx,&by,&bvx,&bvy); float ax=w->hx-bx,ay=w->hy-by,n=hypotf(ax,ay)+1e-4f; float tx=bx-ax/n*P[P_STAND],ty=by-ay/n*P[P_STAND]; float d=hypotf(tx,ty); tb=CL((d-.05f)/P[P_SPD],P[P_TMAX]); if(tb<.2f) tb=.2f; } 
      if(sink){ float tt=al/fmaxf(bsp*.7f,.1f); rollto(w,fminf(tt+.5f,4),&bx,&by,&bvx,&bvy); } }
    float cbx=bx,cby=by; bx-=w->vx*P[P_LEAD]; by-=w->vy*P[P_LEAD];
    hx=w->hx-cbx;hy=w->hy-cby; if(sink){ hx=bx;hy=by; }
    float far=hypotf(hx,hy)+1e-4f,ax=hx/far,ay=hy/far,mu=-(bx*ax+by*ay),mv=-(-bx*ay+by*ax);
    if(!m->side) m->side=mv>0?1:-1; if(fabsf(mv)>.05f&&!m->push) m->side=mv>0?1:-1;
    float off=P[P_OFF]*m->side,ev=off-mv,eu,wu,wv,way=0;
    if(sink){ m->push=0; float e=-P[P_WAIT]-mu; wu=CL(e*4,2); wv=0; way=fabsf(e); }
    else {
      if(m->push){ if(mu>-.05f||fabsf(ev)>P[P_OUT]-.1f*(mu>-.25f)) m->push=0; } else if(mu<-P[P_BEH]&&fabsf(ev)<P[P_ENT]+.1f*(-mu-.3f)) m->push=1;
      if(m->push){ wu=mu<-.7f?P[P_VFAR]:P[P_VP]; wv=CL(ev*P[P_KP],1.4f); }
      else { float r=hypotf(mu,mv)+1e-4f; eu=-P[P_STAND]-mu; float e=hypotf(eu,ev)+1e-4f,sp; way=e;
        float t=-(mu*eu+mv*ev)/(e*e); t=t<0?0:t>1?1:t; float cx=mu+t*eu,cy=mv+t*ev,clear=hypotf(cx,cy);
        if(clear<P[P_RING]-.13f&&mu>-P[P_STAND]*.8f){ float tu=-fabsf(mv)/r,tv=(mv>=0?1:-1)*mu/r,k=CL((P[P_RING]-r)*4,1); wu=tu+k*mu/r;wv=tv+k*mv/r; if(mu>0&&fabsf(mv)<.03f) wv=m->side; sp=2.2f; }
        else { wu=eu/e;wv=ev/e; sp=fminf(2.4f,e*6); }
        float n=hypotf(wu,wv)+1e-4f; wu*=sp/n;wv*=sp/n; } }
    ux=ax*wu-ay*wv;uy=ay*wu+ax*wv; float bd=hypotf(w->bx,w->by); yaw=bd>P[P_FAR]?atan2f(by,bx):atan2f(ay,ax); if(!m->push&&way>P[P_FACE]) yaw=atan2f(uy,ux);
    float vf=m->push?1:.3f; if(sink) vf=0; ux+=bvx/.3f*vf;uy+=bvy/.3f*vf; }
  float q=fmaxf(1,fmaxf(fabsf(ux)/2.7f,fabsf(uy)/1.7f)); out[0]=ux/q;out[1]=uy/q;out[2]=CL(yaw*P[P_YK],1.f); }
