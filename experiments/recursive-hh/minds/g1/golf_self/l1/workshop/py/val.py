# fitted value of a policy from its logs: reward = metres won - falls, discounted over G seconds, TD(lambda) through a slow copy of the net
import sys; sys.path.insert(0,'/tmp/l1/py'); from chk import *
VI=L.vi(); VH=64
def rows(f):
    z=load([f])
    if not z or len(z[0])<200: return None
    z=z[0].copy(); n=len(z); F=np.zeros((n,VI),np.float32); L.val_feats(P(z),n,P(F)); t=z[:,0].astype(float); ad=z[:,1+D['aim_d']]; bs=np.linalg.norm(z[:,131:133],axis=1)
    dt=np.diff(t); dd=ad[:-1]-ad[1:]; hole=dd<-1.0; bj=np.linalg.norm(z[1:,122:124]-z[:-1,122:124],axis=1)>.6      # a new hole, or the ball put back
    nh=np.abs(ad[1:]-ad[:-1])>.35; r=np.where(nh&~bj,np.maximum(0,ad[:-1]-.4),np.where(bj,0,dd)); r=r-(dt>1.)*(dt<10)
    return F,r.astype(np.float32),dt,(nh&~bj),z
def mirV(F):
    M=F.copy()
    for i in (1,6,12,15,19,22,33,35,36,38,39,40,42): M[:,i]*=-1
    a=F[:,7:9]; b=F[:,9:11]; M[:,7:9]=b*[1,-1]; M[:,9:11]=a*[1,-1]
    return M
class VN(nn.Module):
    def __init__(s,ni,H=VH): super().__init__(); s.a=nn.Linear(ni,H); s.b=nn.Linear(H,H); s.c=nn.Linear(H,1); s.c.weight.data*=.1
    def forward(s,x): x=Fn.leaky_relu(s.a(x),.05); x=Fn.leaky_relu(s.b(x),.05); return s.c(x)[:,0]
NAMES=None
def order():     # which inputs flip sign when left and right are swapped: found by mirroring a synthetic state, see lib
    return None
def fit(files,mins,G=12.,lam=.9,rounds=3,init=None,weights=None,seed=0,hold=8):
    D_=[(f,rows(f)) for f in files]; D_=[(f,d) for f,d in D_ if d]; tr=[d for i,(f,d) in enumerate(D_) if i%hold]; va=[d for i,(f,d) in enumerate(D_) if i%hold==0]
    torch.manual_seed(seed); net=VN(VI) if init is None else init; opt=torch.optim.Adam(net.parameters(),1e-3,weight_decay=1e-5); T=torch.from_numpy; r_=np.random.default_rng(seed)
    def targets(ds,lam):
        out=[]
        for F,r,dt,h,z in ds:
            with torch.no_grad(): v=net(T(F)).numpy()
            g=np.exp(-dt/G); R=np.zeros(len(F),np.float32); R[-1]=v[-1]; 
            for i in range(len(r)-1,-1,-1): l_=lam**(dt[i]/.4) if lam<1 else 1; R[i]=r[i]+g[i]*((1-l_)*v[i+1]+l_*R[i+1])
            out.append(R)
        return np.concatenate(out)
    A=np.concatenate([d[0] for d in tr]); Am=mirV(A); Av=np.concatenate([d[0] for d in va]); hv=np.concatenate([np.r_[False,d[3]] for d in tr]); t0=time.time()
    for k in range(rounds):
        y=targets(tr,1. if k==0 and init is None else lam); tx=T(np.concatenate([A,Am])); ty=T(np.r_[y,y]); n=len(ty); t1=time.time(); q=0
        while time.time()-t1<mins*60/rounds:
            for g in opt.param_groups: g['lr']=1e-3*(1-(time.time()-t0)/(mins*60+5))+2e-5
            i=T(r_.integers(0,n,512)); loss=((net(tx[i])-ty[i])**2).mean(); opt.zero_grad(); loss.backward(); opt.step(); q+=1
        yv=targets(va,1.); 
        with torch.no_grad(): p=net(T(Av)).numpy(); pm=net(T(mirV(Av))).numpy()
        print('round',k,q,'steps; R2 on full returns of unseen robots %.3f  (sd %.2f, mean %.2f) after a hole %.2f mirror diff %.3f'%(1-((p-yv)**2).mean()/yv.var(),yv.std(),yv.mean(),y[hv].mean(),np.abs(p-pm).mean()),flush=True)
    return net,float(y[hv].mean())
if __name__=='__main__':
    files=sorted(sum([glob.glob(p) for p in sys.argv[3:]],[])); net,vh=fit(files,float(sys.argv[2])); torch.save((net.state_dict(),vh),sys.argv[1])
