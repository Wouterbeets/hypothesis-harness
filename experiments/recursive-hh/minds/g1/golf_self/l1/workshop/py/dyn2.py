import sys,time; sys.path.insert(0,'/tmp/l1/py'); from dyn import *; import torch, pickle, glob; torch.set_num_threads(1)
import os; DD=os.environ.get('DD','/tmp/l1/d')
import torch.nn as nn, torch.nn.functional as Fn
def one(z):     # all rows of a life log, no filter; index = tick
    d=split(z); n=len(z); i=np.arange(1,n-K); S=state(d); t=d['t']
    fell=(t[i+K]-t[i])>.08*K+.3; i2=np.minimum(i+15,n-1); soon=(t[i2]-t[i])>.08*(i2-i)+.3; clean=(t[i]-t[i-1])<.3
    c,s=np.cos(d['yaw'][i]),np.sin(d['yaw'][i]); rot=lambda v: np.stack([c*v[:,0]+s*v[:,1],-s*v[:,0]+c*v[:,1]],1)
    dp=rot(d['pos'][i+K]-d['pos'][i]); dy=np.remainder(d['yaw'][i+K]-d['yaw'][i]+np.pi,2*np.pi)-np.pi
    db=rot(d['b'][i+K]-d['b'][i]); bve=rot(d['bvw'][i+K]); cd,cv=coast(d['bv'][i],.08*K); jump=np.linalg.norm(db,axis=1)>1.5
    cm=np.concatenate([d['cmd'][i-1]]+[d['cmd'][i+k] for k in range(K)],1)
    x=np.concatenate([S[i],d['ph'][i],d['rel'][i],d['bv'][i],cm],1).astype(np.float32)
    y=np.concatenate([S[i+K]-S[i],dp/.1,dy[:,None]/.2,(db-cd)/.1,(bve-cv)/.2],1).astype(np.float32)
    return x,y,fell.astype(np.float32)+10*soon,clean&~jump,rot,d
def dataset(files,virt=True):
    X=[];Y=[];F=[];VX=[];VY=[];by={}
    for f in files:
        z=load([f]); 
        if not z or len(z[0])<50: continue
        x,y,fe,ok,rot,d=one(z[0]); X.append(x[ok]);Y.append(y[ok]);F.append(fe[ok]); by[f]=(x,ok,fe,d)
    if virt:
        for vf in sorted(glob.glob(DD+'/v_*')):
            s=vf.split('_')[-1]; fl=sorted(glob.glob(DD+'/a_%s_*'%s)); w=np.fromfile(vf,np.float32).reshape(-1,11)
            for j,f in enumerate(fl):
                if f not in by: continue
                x,ok,fe,d=by[f]; u=w[w[:,0]==j]; r=u[:,1].astype(int)-1; u=u[(r<len(x))]; r=r[r<len(x)]; g=ok[r]&(fe[r]%2==0); u=u[g]; r=r[g]
                xx=x[r].copy(); i=r+1; c,s_=np.cos(d['yaw'][i]),np.sin(d['yaw'][i]); rt=lambda v: np.stack([c*v[:,0]+s_*v[:,1],-s_*v[:,0]+c*v[:,1]],1)
                xx[:,57:59]=rt(u[:,2:4]-d['pos'][i]); xx[:,59:61]=rt(u[:,4:6]); cd,cv=coast(xx[:,59:61],.08*K)
                VX.append(xx); VY.append(np.concatenate([(rt(u[:,6:8]-u[:,2:4])-cd)/.1,(rt(u[:,8:10])-cv)/.2],1).astype(np.float32))
    cat=lambda L: np.concatenate(L) if L else None
    return cat(X),cat(Y),cat(F),cat(VX),cat(VY)
class Dyn(nn.Module):
    def __init__(s,ni,H=160):
        super().__init__(); s.a=nn.Linear(ni,H); s.b=nn.Linear(H,H); s.c=nn.Linear(H,64); s.c.weight.data*=.1     # 62 means, fall logit, log sigma of the kick
    def forward(s,x): x=Fn.leaky_relu(s.a(x),.05); x=Fn.leaky_relu(s.b(x),.05); return s.c(x)
def train(files,mins,H=160,seed=0,virt=True,hold=12,lr0=2e-3,init=None,ys=None):
    Q=None; tr=[f for i,f in enumerate(files) if i%hold or hold==0]; va=[f for i,f in enumerate(files) if i%hold==0] if hold else files[:3]
    X,Y,F,VX,VY=dataset(tr,virt); Xv,Yv,Fv,_,_=dataset(va,False); torch.manual_seed(seed); r=np.random.default_rng(seed); So=(F>=10)*1.; F=F%2*1.; Sv=(Fv>=10)*1.; Fv=Fv%2*1.; print(len(X),'rows, falls',int(F.sum()/5),flush=True)
    dist=np.linalg.norm(X[:,57:59],axis=1); moved=(np.abs(Y[:,58:62]).max(1)>.3); p=.35+(dist<.75)+2.5*moved+1.5*So; cp=np.cumsum(p/p.sum()); iw=torch.from_numpy((p.mean()/p).astype(np.float32))
    n=len(X); ys=Y.std(0)+1e-3 if ys is None else ys; ys[58:62]=1.; T=lambda a: torch.from_numpy(a.astype(np.float32)); A=T(np.concatenate([inp(X),inp(mirX(X))])); B=T(np.concatenate([Y,mirY(Y)])/ys); Fm=T(np.concatenate([F,F])); Sm=T(np.concatenate([So,So]))
    if VX is not None: 
        vm=VX.copy(); vm=mirX(vm); m=np.array([1,-1,1,-1],np.float32); VA=T(np.concatenate([inp(VX),inp(vm)])); VB=T(np.concatenate([VY,VY*m])); nv=len(VX)
    net=Dyn(A.shape[1],H) if init is None else init; opt=torch.optim.Adam(net.parameters(),lr0,weight_decay=1e-6); t0=time.time(); k=0; lw=torch.full((58,),.3); lw[55:58]=1.5
    ix=T(inp(Xv)); mv=(np.abs(Yv[:,58:62]).max(1)>.3)&(Fv==0); nq=(np.linalg.norm(Xv[:,57:59],axis=1)<.75)&(Fv==0)
    def nll(o,t):   # student-ish kick loss: gaussian with learnt spread on dv, positions follow
        ls=o[:,63].clamp(-2.5,1.5); e=o[:,58:62]-t; return ((e**2).sum(1)*.5*torch.exp(-2*ls)+4*ls*.5*2)
    def rep():
        with torch.no_grad(): o=net(ix)
        P=o[:,:62].numpy()*ys; a=Fv==0; e=P-Yv; R2=1-(e[a]**2).mean(0)/Yv[a].var(0); eb=np.linalg.norm(e[:,60:62],axis=1)*.2; yy=np.linalg.norm(Yv[:,60:62],axis=1)*.2
        q=nll(o,T(Yv[:,58:62]))[torch.from_numpy(nq)].mean().item(); ll=Fn.binary_cross_entropy_with_logits(o[:,62],T(Sv)).item()
        print('%d %.0fs body %.3f pos %.3f yaw %.3f | moved %d dv rms %.3f of %.3f med %.3f | nll near %.3f | fall %.4f'%(k,time.time()-t0,R2[:51].mean(),R2[55:57].mean(),R2[57],mv.sum(),np.sqrt((eb[mv]**2).mean()),np.sqrt((yy[mv]**2).mean()),np.median(eb[mv]),q,ll),flush=True)
    nxt=.2
    while True:
        u=(time.time()-t0)/(mins*60)
        if u>1: break
        for g in opt.param_groups: g['lr']=lr0*(1-u)+2e-5
        i=torch.from_numpy(np.minimum(np.searchsorted(cp,r.random(256)),n-1)+n*(r.random(256)<.5)); o=net(A[i]); al=1-Fm[i]
        L=((Fn.smooth_l1_loss(o[:,:58],B[i,:58],reduction='none')*lw).sum(1)*al).mean()+(nll(o,B[i,58:62])*al).mean()*.5+2*(Fn.binary_cross_entropy_with_logits(o[:,62],Sm[i],reduction='none')*iw[i%n]).mean()
        if VX is not None: j=torch.from_numpy(r.integers(0,2*nv,128)); L=L+.25*nll(net(VA[j]),VB[j]).mean()
        opt.zero_grad(); L.backward(); opt.step(); k+=1
        if u>nxt: rep(); nxt+=.2
    rep(); return net,ys
if __name__=='__main__':
    files=sorted(sum([glob.glob(p) for p in sys.argv[4:]],[])); I=os.environ.get('INIT'); init=ys0=None
    if I: sd,ys0=torch.load(I,weights_only=False); init=Dyn(84,sd['a.bias'].shape[0]); init.load_state_dict(sd)
    net,ys=train(files,float(sys.argv[2]),virt=int(sys.argv[3]),H=int(__import__("os").environ.get("H","192")),seed=int(os.environ.get('SEED','0')),init=init,ys=ys0); torch.save((net.state_dict(),ys),sys.argv[1])
