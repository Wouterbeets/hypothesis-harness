/* what the net sees: same from surrogate and from real channels */
#define NO 41
static void obsv(const View*w,const float*g,const Mem*m,const float*b,float*o){ /* g: foot l xy, r xy (m, from my com), foot vel l xy r xy, foot z l r */
  int n=0; float hx=w->hx-w->bx,hy=w->hy-w->by,hd=hypotf(hx,hy)+1e-4f,bd=hypotf(w->bx,w->by)+1e-4f,pd=hypotf(w->px,w->py)+1e-4f,bs=hypotf(w->bvx,w->bvy);
  o[n++]=CL(w->bx/.4f,3);o[n++]=CL(w->by/.4f,3);o[n++]=w->bx/bd;o[n++]=w->by/bd;o[n++]=bd*.5f;
  o[n++]=w->bvx*2;o[n++]=w->bvy*2;o[n++]=hx/hd;o[n++]=hy/hd;o[n++]=hd*.4f;o[n++]=bs*2;
  o[n++]=-(w->bx*hx+w->by*hy)/hd;o[n++]=CL((w->bx*hy-w->by*hx)/hd*4,3); { float al=(hx*w->bvx+hy*w->bvy)/(bs+.05f),ac=(hx*w->bvy-hy*w->bvx)/(bs+.05f); o[n++]=al*.5f;o[n++]=CL(ac*1.5f,3);o[n++]=CL(reachof(bs)-al,4)*.5f; }
  o[n++]=w->vx*2;o[n++]=w->vy*2;o[n++]=w->w;o[n++]=w->px/pd;o[n++]=w->py/pd;o[n++]=pd*.4f;o[n++]=w->ch*2-1;o[n++]=w->ch<.25f?1-4*w->ch:0;
  o[n++]=m->chg;o[n++]=m->push;o[n++]=m->side;o[n++]=b[0]*.4f;o[n++]=b[1]*.5f;o[n++]=b[2];
  for(int i=0;i<4;i++) o[n++]=g[i]*6; for(int i=4;i<8;i++) o[n++]=CL(g[i],2.5f); o[n++]=(g[8]-.045f)*25;o[n++]=(g[9]-.045f)*25; /* 40 */
  o[n++]=atan2f(hy,hx)*.5f; }
