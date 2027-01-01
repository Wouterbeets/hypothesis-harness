# my imagination: the learned body and ball, thousands of lives at once
import sys; sys.path.insert(0,'/tmp/l1/py'); from val import *
import math
DECf=.17
def raw_states(files,every=3):
    S=[];P_=[]
    for f in files:
        z=load([f])
        if not z or len(z[0])<200: continue
        z=z[0]; d=split(z); i=np.arange(1,len(z)-20,every); t=d['t']; ok=(t[i]-t[i-1]<.3)&(z[i,1+D['down']]<5)&(t[np.minimum(i+12,len(z)-1)]-t[i]<1.5); i=i[ok]; s=state(d); x=d['x']; c,q=np.cos(d['yaw']),np.sin(d['yaw'])
        ax,ay,ad=x[:,D['aim_x']],x[:,D['aim_y']],x[:,D['aim_d']]; hx=d['b'][:,0]+(c*ax-q*ay)*ad; hy=d['b'][:,1]+(q*ax+c*ay)*ad
        S.append(np.concatenate([s[i],d['ph'][i],d['cmd'][i-1],d['pos'][i],d['yaw'][i,None],d['b'][i],d['bvw'][i],hx[i,None],hy[i,None],d['charge'][i,None]],1).astype(np.float32))
    return np.concatenate(S)
# columns: 0:55 S, 55:57 ph, 57:60 cp, 60 X 61 Y 62 yaw, 63:65 b, 65:67 bv world, 67:69 hole, 69 charge
def rot(c,s,v): return torch.stack([c*v[:,0]+s*v[:,1],-s*v[:,0]+c*v[:,1]],1)
def unrot(c,s,v): return torch.stack([c*v[:,0]-s*v[:,1],s*v[:,0]+c*v[:,1]],1)
def coast_t(bv,T):
    s=bv.norm(dim=1,keepdim=True)+1e-9; t=torch.clamp(s/DECf,max=T); return bv*((s*t-.5*DECf*t*t)/s), bv*(torch.clamp(s-DECf*T,min=0)/s)
def seg_t(a,b): d=b-a; t=(-(a*d).sum(1)/((d*d).sum(1)+1e-9)).clamp(0,1); return (a+t[:,None]*d).norm(dim=1)
def frame(Z):
    c,s=torch.cos(Z[:,62]),torch.sin(Z[:,62]); return c,s,rot(c,s,Z[:,63:65]-Z[:,60:62]),rot(c,s,Z[:,65:67])
def obs(Z,fr=None):
    c,s,rel,bv=fr or frame(Z); h=rot(c,s,Z[:,67:69]-Z[:,63:65]); r=rel.norm(dim=1,keepdim=True); go,_=coast_t(bv,60); R=rel+go; hr=h-go; rr=R.norm(dim=1,keepdim=True); hd=h.norm(dim=1,keepdim=True); hrd=hr.norm(dim=1,keepdim=True); bs=bv.norm(dim=1,keepdim=True)
    nr=torch.exp(-r*r/.36); near=seg_t(h,hr)[:,None]; u=hr/(hrd+.01); be=(R*u).sum(1,keepdim=True); as_=(-R[:,0]*u[:,1]+R[:,1]*u[:,0])[:,None]; u0=h/(hd+.01); be0=(rel*u0).sum(1,keepdim=True); as0=(-rel[:,0]*u0[:,1]+rel[:,1]*u0[:,0])[:,None]
    S=Z[:,:55]; pd=Z[:,60:62].norm(dim=1,keepdim=True); p=-rot(c,s,Z[:,60:62]); ch=Z[:,69:70]; gw=unrot(c,s,go); e0=Z[:,63:65].abs().amax(1,keepdim=True); e1=(Z[:,63:65]+gw).abs().amax(1,keepdim=True); hw=-rot(c,s,Z[:,67:69])
    return torch.cat([rel/(r+.1),torch.log(r+.1),r/2,nr,nr*rel/.3,nr*(rel/.2-S[:,51:53]),nr*(rel/.2-S[:,53:55]),bv,bs,R/(rr+.1),torch.log(rr+.1),rr/2,h/(hd+.1),hd/2,hr/(hrd+.2),hrd/2,torch.log(hrd+.2),near/2,torch.sigmoid((.4-near)/.08),torch.sigmoid((.5-near)/.3),
        be.clamp(-3,3),as_.abs().clamp(0,3),torch.exp(-as_**2/.02)*(be>0),torch.exp(-as_**2/.1-(be-.5)**2/.1),be0.clamp(-2,2),as0.clamp(-2,2),S[:,5:7]*.6,S[:,10:11],S[:,1:3],Z[:,55:57],p/(pd+.3),pd/2,ch,(.5-ch).clamp(0,1)*pd,hw/3,e0/3,e1/3,torch.sigmoid((e1-4.9)/.15),S.clamp(-4,4),Z[:,57:60]],1)
NO=110
def dynin(Z,cmd,rel,bv):
    d=rel.norm(dim=1,keepdim=True); near=(1.6-d).clamp(0,1); g=lambda u: u.clamp(-.6,.6)/.2
    return torch.cat([Z[:,:57].clamp(-4,4),g(rel-.2*Z[:,51:53])*near,g(rel-.2*Z[:,53:55])*near,g(rel)*near,near,bv/.5*near,Z[:,57:60],cmd],1)
def slew_t(cp,w,lim=2*.08/.3):
    out=[]; q=cp
    for j in range(5):
        d=w[:,:2]-q[:,:2]; m=d.norm(dim=1,keepdim=True)+1e-9; q=torch.cat([q[:,:2]+d*torch.clamp(lim/m,max=1),w[:,2:3]],1); out.append(q)
    return torch.cat(out,1),q
class Env:
    def __init__(s,nets,bank,N,G=20.,seed=0,noise=1.):
        s.nets=nets; s.bank=bank; s.N=N; s.g=math.exp(-.4/G); s.k=0; s.lim=2*.08/.3; s.noise=noise; s.Z=s.fresh(N); s.stat=torch.zeros(8)
    def fresh(s,n):
        Z=s.bank[torch.randint(len(s.bank),(n,))].clone(); Z[:,69]=torch.rand(n)*.9+.1; return torch.cat([Z[:,:70],torch.zeros(n,1)],1)
    def holes(s,b):
        n=len(b); H=torch.rand(n,12,2)*6-3; d=(H-b[:,None]).norm(dim=2); ok=((d>2.5)&(d<5)).float(); i=(ok+torch.rand(n,12)*.01).argmax(1); return H[torch.arange(n),i]
    def resid(s,net,ys,files):       # what the belief misses, kept as whole vectors
        pass
    def step(s,w):       # w: wished vx vy (walker units) and spin, for 0.4 s. returns reward, discount
        Z=s.Z; c,q,rel,bv=frame(Z); pd=Z[:,60:62].norm(dim=1); m=(Z[:,70]>.5)&(Z[:,69]<.95)|(Z[:,69]<pd/.6*.0128+.1)|((Z[:,69]<.5)&(pd<.9)); s.m=m; Z[:,70]=m.float()
        if m.any():       # going to charge is a habit, not a choice
            g=-rot(c,q,Z[:,60:62]); u=g/(pd[:,None]+.01); sp=torch.clamp(1.8*pd,max=.7)*(pd>.25)/.3; dy=torch.atan2(u[:,1],u[:,0])*(pd>.7); hw=torch.stack([u[:,0]*sp,(u[:,1]*sp).clamp(-1.6,1.6),(2*dy).clamp(-.7,.7)],1); w=torch.where(m[:,None],hw,w)
        cmd,last=slew_t(Z[:,57:60],w,s.lim); x=dynin(Z,cmd,rel,bv); n=s.N; h=n//2; k=s.k&1; s.k+=1
        o=torch.cat([s.nets[k][0](x[:h]),s.nets[1-k][0](x[h:])]); sc=torch.cat([s.nets[k][1].expand(h,-1),s.nets[1-k][1].expand(n-h,-1)]); o58=o[:,:58]*sc
        near=rel.norm(dim=1)<.75; i=torch.randint(20000,(n,)); rb=torch.where(near[:,None],s.Rn[i],s.Rf[i])*s.noise; ek=s.Ek[torch.randint(len(s.Ek),(n,))]*s.noise; sg=torch.exp(o[:,63:64].clamp(-2.5,1.5))
        o58=o58+rb; cd,cv=coast_t(bv,.4); db=cd+.1*(o[:,58:60]+ek[:,:2]*sg); nv=cv+.2*(o[:,60:62]+ek[:,2:]*sg); far=(rel.norm(dim=1)>1.3)[:,None]; quiet=(o[:,58:62].abs().amax(1,keepdim=True)<.15)&(sg<.15); far=far|quiet; db=torch.where(far,cd,db); nv=torch.where(far,cv,nv)
        Y=Z.clone(); Y[:,:55]=torch.minimum(torch.maximum(Z[:,:55]+o58[:,:55],s.lo),s.hi); Y[:,55:57]=-Z[:,55:57]; Y[:,57:60]=last; Y[:,60:62]=Z[:,60:62]+unrot(c,q,.1*o58[:,55:57]); Y[:,62]=Z[:,62]+.2*o58[:,57]; nb=Z[:,63:65]+unrot(c,q,db); Y[:,65:67]=unrot(c,q,nv)
        hb=Z[:,67:69]-Z[:,63:65]; ha=Z[:,67:69]-nb; sunk=seg_t(hb,ha)<.4; r=torch.where(sunk,hb.norm(dim=1)-.4,hb.norm(dim=1)-ha.norm(dim=1)); Y[:,63:65]=nb; 
        if sunk.any(): Y[sunk,67:69]=s.holes(nb[sunk])
        out=nb.abs().amax(1)>5
        if out.any(): m=int(out.sum()); th=torch.rand(m)*6.2832; Y[out,63:65]=2.5*torch.stack([torch.cos(th),torch.sin(th)],1); Y[out,65:67]=0
        v=(Y[:,5:7]+Z[:,5:7]).norm(dim=1)*.15; ch=Z[:,69]-.4*(1/600+torch.clamp(v/.6,max=1)/90); ch=torch.where(Y[:,60:62].norm(dim=1)<.6,(ch+.04).clamp(max=1),ch); disc=torch.full((n,),s.g)
        fall=torch.rand(n)<torch.sigmoid(o[:,62])/3; empty=ch<=0
        if fall.any(): m=int(fall.sum()); Y[fall,:60]=s.calm[torch.randint(len(s.calm),(m,)),:60]; Y[fall,57:60]=0; r=r-fall.float(); disc=torch.where(fall,disc*s.g**7.5,disc)
        ch=torch.where(empty,torch.full_like(ch,.5),ch); disc=torch.where(empty,disc*s.g**50,disc); Y[:,69]=ch; s.Z=Y; s.stat+=torch.tensor([n,float(r.sum()),float(sunk.sum()),float(fall.sum()),float(empty.sum()),float(out.sum()),float((Y[:,60:62].norm(dim=1)<.6).sum()),0]); return r,disc
    def say(s): t=s.stat; m=t[0]*.4/60; z='points/min %.2f holes %.2f falls %.3f empty %.3f outs %.3f atpad %.2f'%(t[1]/(m+7.5*.4/60*t[3]+20/60*t[4]),t[2]/m,t[3]/m,t[4]/m,t[5]/m,t[6]/t[0]); s.stat=torch.zeros(8); return z
def load_dyn(p):
    sd,ys=torch.load(p,weights_only=False); net=Dyn(84,sd['a.bias'].shape[0]); net.load_state_dict(sd); return net,torch.from_numpy(ys[:58].astype(np.float32))
def prepare(pa,pb,files,N,G=20.):
    A,B=load_dyn(pa),load_dyn(pb); bank=torch.from_numpy(raw_states(files)); E=Env([A,B],bank,N,G)
    X,Y,F,_,_=dataset(files[::3],False); g=(F==0); X=X[g];Y=Y[g]; 
    with torch.no_grad(): o=torch.cat([A[0](t) for t in torch.from_numpy(inp(X)).split(8192)]); oy=o[:,:58]*A[1]
    R=torch.from_numpy(Y[:,:58])-oy; near=torch.from_numpy(np.linalg.norm(X[:,57:59],axis=1)<.75); pick=lambda m: R[torch.nonzero(m)[:,0]][torch.randint(int(m.sum()),(20000,))]; E.Rn=pick(near); E.Rf=pick(~near)
    sg=torch.exp(o[:,63:64].clamp(-2.5,1.5)); act=near&((o[:,63]>-1.5)|(torch.from_numpy(np.abs(Y[:,58:62]).max(1))>.3)); E.Ek=((torch.from_numpy(Y[:,58:62])-o[:,58:62])/sg)[act].clamp(-5,5); S=bank[:,:55]; E.lo=torch.quantile(S[torch.randint(len(S),(100000,))],.0005,dim=0); E.hi=torch.quantile(S[torch.randint(len(S),(100000,))],.9995,dim=0)
    sp=(S[:,5:7].norm(dim=1)<.8)&(S[:,8:11].norm(dim=1)<.8); E.calm=bank[sp]; print('bank',len(bank),'kicks',len(E.Ek),'kick resid std',E.Ek.std(0),'calm',len(E.calm),flush=True); return E
