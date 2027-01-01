/* what my parent asks, as numbers the net can use: for each channel its share of all weights, and how far I am from what is asked.
 * channels: aim_d holes charge ball_d pad_d ball_v behind aside vel_x vel_y spin_z */
#define NC 11
static inline float missv(float d){ return 2*(sqrtf(1+d*d)-1); }
static inline float shares(const float*W,float*sh){ float s=0; for(int i=0;i<NC;i++) s+=W[i]; for(int i=0;i<NC;i++) sh[i]=s>1e-3f?W[i]/s:0; return s; }
static const float VS[NC]={.4f,1,2,.7f,.5f,.6f,1,1.5f,.6f,.8f,1};
static inline void vobs(const float*G,const float*W,const float*x,float*o){ float sh[NC]; shares(W,sh); for(int i=0;i<NC;i++){ o[2*i]=sh[i]*2; float e=W[i]>0?(G[i]-x[i])*VS[i]:0; o[2*i+1]=e>1.5f?1.5f:e<-1.5f?-1.5f:e; } }
/* how much of the golf of my base I use: all of it when a hole or a ball nearer to the hole is a fair part of what is asked */
static inline float golfy(const float*G,const float*W,const float*x){ float sh[NC]; shares(W,sh); float q=(G[1]>x[1]+.3f?sh[1]:-3*sh[1])+(G[0]<x[0]-.1f?sh[0]:-3*sh[0]); q*=6; return q<0?0:q>1?1:q; }
/* a speed or a turn my parent names outright is where I start from, in place of my base */
static inline void plain(const float*G,const float*W,float*b){ float sh[NC]; shares(W,sh); for(int i=0;i<3;i++){ float q=3*sh[8+i]; if(q>1) q=1; b[i]+=q*(G[8+i]-b[i]); } }
