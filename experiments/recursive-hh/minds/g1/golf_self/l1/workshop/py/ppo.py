# learn in the imagination. ppo.py out.pt mins dynA dynB [init.pt] -- logs...
import sys; from env import *
class Pi(nn.Module):
    def __init__(s,no,H=160,na=3):
        super().__init__(); s.a=nn.Linear(no,H); s.b=nn.Linear(H,H); s.c=nn.Linear(H,na); s.c.weight.data*=.05; s.va=nn.Linear(no,H); s.vb=nn.Linear(H,H); s.vc=nn.Linear(H,1); s.ls=nn.Parameter(torch.tensor([-1.1,-1.1,-1.1]))
        s.register_buffer('mu',torch.zeros(no)); s.register_buffer('sd',torch.ones(no))
    def pi(s,o): o=((o-s.mu)/s.sd).clamp(-5,5); x=Fn.leaky_relu(s.a(o),.05); x=Fn.leaky_relu(s.b(x),.05); return s.c(x)
    def v(s,o): o=((o-s.mu)/s.sd).clamp(-5,5); x=Fn.leaky_relu(s.va(o),.05); x=Fn.leaky_relu(s.vb(x),.05); return s.vc(x)[:,0]
SC=torch.tensor([1.,1.,1.]); LOt=torch.tensor([-2.,-1.7,-1.]); HIt=torch.tensor([2.7,1.7,1.])
def act(u): return torch.minimum(torch.maximum(u,LOt),HIt)
FL=[1,6,12,15,19,22,33,35,36,38,39,40,42,47]
MB=None
def mirO(O):       # left and right swapped
    M=O.clone(); M[:,FL]*=-1; M[:,7:9]=O[:,9:11]*torch.tensor([1.,-1]); M[:,9:11]=O[:,7:9]*torch.tensor([1.,-1]); S=O[:,51:106].numpy(); M[:,51:106]=torch.from_numpy(mir(S)); M[:,106:109]=O[:,106:109]*torch.tensor([1.,-1,-1]); return M
def clone(P_,files,mins):
    Xs=[];As=[]
    for f in files:
        z=load([f]); 
        if not z or len(z[0])<200: continue
        Z=raw_states([f],1); z=z[0]; d=split(z); t=d['t']; i=np.arange(1,len(z)-20); ok=(t[i]-t[i-1]<.3)&(z[i,1+D['down']]<5)&(t[np.minimum(i+12,len(z)-1)]-t[i]<1.5); i=i[ok]; A=np.stack([d['cmd'][i+k] for k in (2,3,4)]).mean(0); Xs.append(obs(torch.from_numpy(Z))); As.append(torch.from_numpy(A.astype(np.float32)))
    X=torch.cat(Xs); A=torch.cat(As); P_.mu.copy_(X.mean(0)); P_.sd.copy_(X.std(0)+.05); opt=torch.optim.Adam(list(P_.a.parameters())+list(P_.b.parameters())+list(P_.c.parameters()),1e-3); t0=time.time(); n=0
    while time.time()-t0<mins*60:
        i=torch.randint(len(X),(512,)); x=X[i]; a=A[i]
        if n&1: x=mirO(x); a=a*torch.tensor([1.,-1,-1])
        l=Fn.smooth_l1_loss(P_.pi(x),a); opt.zero_grad(); l.backward(); opt.step(); n+=1
    print('cloned',n,'loss',float(l),flush=True)
def evaluate(P_,E,steps=150):
    s0=E.Z; E.Z=E.fresh(E.N); E.stat=torch.zeros(8)
    with torch.no_grad():
        for k in range(steps): E.step(act(P_.pi(obs(E.Z))))
    z=E.say(); E.Z=s0; return z
def learn(P_,E,mins,out,T=24,epochs=3,mb=4096,lr0=5e-4,lam=.95,clip=.2,ent=.0,kl_t=.015,warm=20):
    opt=torch.optim.Adam(P_.parameters(),lr0,eps=1e-5); t0=time.time(); it=0; lastsay=0; lrk=.5; hN=E.N//2; MA=torch.tensor([1.,-1,-1])
    while True:
        u=(time.time()-t0)/(mins*60)
        if u>1: break
        Os=[];Us=[];Ls=[];Rs=[];Ds=[];Vs=[];Ms=[]
        with torch.no_grad():
            sd=P_.ls.exp()
            for k in range(T):
                o=obs(E.Z); o=torch.cat([o[:hN],mirO(o[hN:])]); m=P_.pi(o); e=torch.randn_like(m); a=m+sd*e; Os.append(o); Us.append(a); Ls.append((-.5*e*e-P_.ls).sum(1)); Vs.append(P_.v(o)); a2=act(a); r,g=E.step(torch.cat([a2[:hN],a2[hN:]*MA])); Ms.append(~E.m); Rs.append(r); Ds.append(g)
            o=obs(E.Z); Vs.append(P_.v(torch.cat([o[:hN],mirO(o[hN:])]))); adv=torch.zeros(E.N); A=[]
            for k in range(T-1,-1,-1): dl=Rs[k]+Ds[k]*Vs[k+1]-Vs[k]; adv=dl+Ds[k]*lam*adv; A.append(adv)
            A=torch.stack(A[::-1]); O=torch.cat(Os); U=torch.cat(Us); Lp=torch.cat(Ls); V=torch.stack(Vs[:-1]); Rt=(A+V).reshape(-1); ev=1-((Rt-V.reshape(-1)).var()/Rt.var()); A=A.reshape(-1); Mk=torch.cat(Ms).float(); A=(A-(A*Mk).sum()/Mk.sum())/(A.std()+1e-6)*Mk; n=len(O)
            i=torch.randint(E.N,(E.N//50,)); E.Z[i]=E.fresh(len(i))
        kl=0
        for g in opt.param_groups: g['lr']=lr0*lrk*(1-.9*u)
        for ep in range(epochs):
            pm=torch.randperm(n)
            for j in range(0,n,mb):
                q=pm[j:j+mb]; o=O[q]; a=U[q]
                m=P_.pi(o); lp=(-.5*((a-m)/P_.ls.exp())**2-P_.ls).sum(1); d=lp-Lp[q]; ra=torch.exp(d.clamp(-4,4)); pl=-torch.minimum(ra*A[q],ra.clamp(1-clip,1+clip)*A[q]).mean(); vl=((P_.v(o)-Rt[q])**2).mean(); over=((m-act(m))**2).mean()
                loss=(pl if it>=warm else 0*pl)+.5*vl-ent*P_.ls.sum()*(it>=warm)+.05*over; opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(P_.parameters(),1.); opt.step(); P_.ls.data.clamp_(-2.3,-.3)
                with torch.no_grad(): kl+=float((ra-1-d).mean())/(n/mb*epochs)
        if it>warm: lrk=max(.1,lrk/1.3) if kl>kl_t*1.5 else min(3,lrk*1.15) if kl<kl_t/1.5 else lrk
        it+=1
        if time.time()-lastsay>75: lastsay=time.time(); print('%d %.0fs %s | ev %.2f kl %.3f lr %.1f sd %s | greedy %s'%(it,time.time()-t0,E.say(),ev,kl,lrk,P_.ls.exp().detach().numpy().round(2),evaluate(P_,E)),flush=True); torch.save(P_.state_dict(),out)
    torch.save(P_.state_dict(),out); print('end',it,evaluate(P_,E,300),flush=True)
if __name__=='__main__':
    import os; ev=lambda k,d: float(os.environ.get(k,d)); a=sys.argv; out,mins,pa,pb,init=a[1:6]; files=sorted(sum([glob.glob(p) for p in a[6:]],[])); torch.manual_seed(int(ev('SEED',1))); E=prepare(pa,pb,files,2048,ev('G',20)); E.Rn*=ev('BN',.5); E.Rf*=ev('BN',.5); E.Ek*=ev('KN',.85); HIt[0]=ev('VX',2.7); HIt[1]=ev('VYM',1.7); LOt[1]=-ev('VYM',1.7); E.lim=ev('ACC',2)*.08/.3; P_=Pi(obs(E.Z[:4]).shape[1])
    if init!='-': P_.load_state_dict(torch.load(init)); P_.ls.data.fill_(-1.7)
    else: clone(P_,files,2); print('the clone:',evaluate(P_,E,300),flush=True); torch.save(P_.state_dict(),out.replace('.pt','_bc.pt'))
    learn(P_,E,float(mins),out,lr0=ev('LR',5e-4),warm=int(ev('WARM',20)))
