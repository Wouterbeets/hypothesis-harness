// onto walker
/* servo: pretrained walker + 64 numbers found by evolution (bench/es): reaches 60% more spots a minute than the bare walker */
static float cl(float x,float m){return x>m?m:x<-m?-m:x;}
static const float WALKER_Q0[12] = { -.1f, 0, 0, .3f, -.2f, 0, -.1f, 0, 0, .3f, -.2f, 0 };
typedef struct { float Wi[256][47], Wh[256][64], bi[256], W2[32][64], b2[32], W4[12][32], b4[12]; } WalkerW;
typedef struct { float h[64], c[64], last[12]; } Walker;    /* private memory: zero it at reset */
static inline int walker_load(WalkerW *w, const char *path) {
    FILE *f = fopen(path, "rb"); if (!f) return 0;
    int ok = fread(w, sizeof *w, 1, f) == 1; fclose(f); return ok;
}
static inline void walker_gravity(const double q[4], float g[3]) {   /* q = w x y z, free joint */
    g[0] = 2 * (-q[3] * q[1] + q[0] * q[2]); g[1] = -2 * (q[3] * q[2] + q[0] * q[1]); g[2] = 1 - 2 * (q[0] * q[0] + q[3] * q[3]);
}
static inline float walker_sg(float x) { return 1 / (1 + expf(-x)); }
static inline void walker_net(const WalkerW *w, Walker *s, const float o[47], float a[12]) {
    float z[256], y[32];
    for (int i = 0; i < 256; i++) {
        float v = w->bi[i];
        for (int j = 0; j < 47; j++) v += w->Wi[i][j] * o[j];
        for (int j = 0; j < 64; j++) v += w->Wh[i][j] * s->h[j];
        z[i] = v;
    }
    for (int i = 0; i < 64; i++) {
        s->c[i] = walker_sg(z[64 + i]) * s->c[i] + walker_sg(z[i]) * tanhf(z[128 + i]);
        s->h[i] = walker_sg(z[192 + i]) * tanhf(s->c[i]);
    }
    for (int i = 0; i < 32; i++) { float v = w->b2[i]; for (int j = 0; j < 64; j++) v += w->W2[i][j] * s->h[j]; y[i] = v > 0 ? v : expm1f(v); }
    for (int i = 0; i < 12; i++) { float v = w->b4[i]; for (int j = 0; j < 32; j++) v += w->W4[i][j] * y[j]; a[i] = v; }
    memcpy(s->last, a, sizeof s->last);
}
static WalkerW W;
// the controller: pretrained walker + few learned numbers. cmd in order units (0.3 m/s, 0.3 m/s, rad/s)
typedef struct{double om[3],gr[3],cmd[3],v[3],q[15],dq[15],lean[2],sp[2],near;}In;
typedef struct{Walker w;float tg[12],f[3],pc[3],I[3];double ph;int k,on;}Ctl;
enum{GX,CX,LX,GY,LY,GW,LW,KPX,KPY,KPW,DX,DY,DW,HZ,HZV,BX,BY,BW,TP,TD,TR,TRD,TVX,TVY,LFT,MR};   // gain, curve, limit... 
static const float P0[64]={[GX]=.3,[LX]=.8,[GY]=.3,[LY]=.5,[GW]=1,[LW]=1,[HZ]=1.25,[TP]=-.1,[TD]=-.05,[TR]=-.075,[TRD]=-.035};


// 26..63: residual joint targets. Mirror symmetric: 6 joints x 6 features (side-relative): 1, |cmd vx|signed, sin, cos, lean fwd rate, lean side(signed)
static const float SG[6]={1,-1,-1,1,1,-1};
static void ctl(const float*p,Ctl*c,const In*x,float*a){
  const float g[3]={p[GX],p[GY],p[GW]},L[3]={p[LX],p[LY],p[LW]},kp[3]={p[KPX],p[KPY],p[KPW]},kd[3]={p[DX],p[DY],p[DW]},b[3]={p[BX],p[BY],p[BW]};static const float sc[3]={2,2,.25};
  float cm[3];
  for(int i=0;i<3;i++){float o=x->cmd[i];if(!c->on)c->pc[i]=o,c->f[i]=x->v[i];c->pc[i]+=.01/.25*(o-c->pc[i]);c->f[i]+=.01/.15*(x->v[i]-c->f[i]);
    float y=g[i]*o+(i==0?p[CX]*o*fabsf(o):0);y=cl(y,L[i]);y+=b[i]+kd[i]*(o-c->pc[i])+kp[i]*(o-c->f[i]);cm[i]=cl(y,L[i]*1.3);}
  c->on=1;
  c->ph+=.01*(p[HZ]+p[HZV]*fmaxf(0,hypotf(cm[0],cm[1])-.5f));c->ph-=floor(c->ph);
  float s=sin(2*M_PI*c->ph),co=cos(2*M_PI*c->ph);
  if(c->k%2==0){float o[47],y[12];for(int i=0;i<3;i++)o[i]=.25f*x->om[i],o[3+i]=x->gr[i],o[6+i]=sc[i]*cm[i];for(int i=0;i<12;i++)o[9+i]=x->q[i]-WALKER_Q0[i],o[21+i]=.05f*x->dq[i],o[33+i]=c->w.last[i];o[45]=s;o[46]=co;walker_net(&W,&c->w,o,y);for(int i=0;i<12;i++)c->tg[i]=WALKER_Q0[i]+.25f*y[i];}
  c->k++;
  for(int l=0;l<2;l++){float m=l?-1:1,ft[6]={1,cm[0],m*s,m*co,(float)x->lean[0],m*(float)x->lean[1]};for(int j=0;j<6;j++){float d=0;for(int k=0;k<6;k++)d+=p[26+6*j+k]*ft[k];a[6*l+j]=c->tg[6*l+j]+(l?SG[j]:1)*d;}}
  a[12]=0;a[13]=p[TR]*x->lean[1]+p[TRD]*x->sp[0]+p[TVY]*cm[1];a[14]=p[TP]*x->lean[0]+p[TD]*x->sp[1]+p[TVX]*cm[0];
}
static const float P[64]={0.19681,0.00787,0.52914,0.39541,0.91725,1.51103,1.26715,0.30325,0.34881,0.05037,-0.19235,0.01257,0.37903,1.31791,0.61506,-0.03233,0.00458,-0.03906,0.06976,-0.15304,-0.16893,-0.03378,-0.08002,-0.01643,0.00000,0.00000,0.00293,0.02184,-0.01623,-0.01228,-0.06768,-0.04291,-0.06261,0.02260,-0.04729,0.01537,0.02212,0.00507,-0.00068,0.07134,0.05239,-0.00647,-0.00867,0.00271,0.07794,0.05460,0.02042,-0.05725,0.00928,-0.06686,-0.01634,0.00378,-0.05968,-0.09296,-0.04268,0.04077,-0.03389,-0.05222,-0.03994,0.00897,-0.13336,0.02636,-0.05159,-0.07920};
static Ctl c; static int ok; static double lt=-9;
void tick(Me *me){ const float*x=me->x,*V=me->V; int nv=me->nv;
  if(!ok)ok=walker_load(&W,"/tmp/gw/rh/models/golf_self/l0/walker.walker")?1:-1; if(ok<0)return;
  if(me->t-lt>.1||me->t<lt){memset(&c,0,sizeof c);c.ph=fmod(me->t,.8)/.8;} lt=me->t;
  static const float Q[15]={-.3f,0,0,.6f,-.3f,0,-.3f,0,0,.6f,-.3f,0,0,0,0}; In in; float a[15];
  for(int i=0;i<3;i++)in.om[i]=x[X_pspin_x+i],in.gr[i]=x[X_pgrav_x+i];
  in.cmd[0]=cl(V[G_vel_x]*V[W_vel_x],2.6f);in.cmd[1]=cl(V[G_vel_y]*V[W_vel_y],1.8f);in.cmd[2]=cl(V[G_spin_z]*V[W_spin_z],1);
  in.v[0]=x[X_vel_x];in.v[1]=x[X_vel_y];in.v[2]=x[X_spin_z];
  for(int i=0;i<15;i++)in.q[i]=.3f*x[X_q_l_hip_pitch+i]+Q[i],in.dq[i]=3*x[X_dq_l_hip_pitch+i];
  in.lean[0]=x[X_lean_x];in.lean[1]=x[X_lean_y];in.sp[0]=x[X_spin_x];in.sp[1]=x[X_spin_y];in.near=x[X_ball_d];
  ctl(P,&c,&in,a);
  if(1) for(int i=0;i<15;i++)me->a[i]=(a[i]-Q[i])/.5f;
  
}
