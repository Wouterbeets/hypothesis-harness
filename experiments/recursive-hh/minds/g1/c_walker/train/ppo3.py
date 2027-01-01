import ctypes,numpy as np,time,torch,torch.nn as nn,sys,os,argparse
ap=argparse.ArgumentParser();ap.add_argument('--n',type=int,default=1024);ap.add_argument('--T',type=int,default=24);ap.add_argument('--it',type=int,default=100000);ap.add_argument('--out',default='a');ap.add_argument('--init',default='');ap.add_argument('--so',default='env2.so');ap.add_argument('--xml',default='fuselegs.xml');ap.add_argument('--J',type=float,default=8);ap.add_argument('--Jcap',type=float,default=60);ap.add_argument('--seed',type=int,default=1);ap.add_argument('--ent',type=float,default=.003);ap.add_argument('--w',default='');ap.add_argument('--gamma',type=float,default=.99);ap.add_argument('--lr',type=float,default=1e-3);ap.add_argument('--hours',type=float,default=100);ap.add_argument('--std',type=float,default=0);ap.add_argument('--minstd',type=float,default=.05);ap.add_argument('--threads',type=int,default=3);ap.add_argument('--std0',type=float,default=.25);ap.add_argument('--std1',type=float,default=0);ap.add_argument('--stdit',type=float,default=700);ap.add_argument('--K',default='/tmp/w/K.npy');ap.add_argument('--var',type=float,default=.3);ap.add_argument('--hid',default='192,128,96')
a=ap.parse_args();torch.set_num_threads(a.threads);torch.manual_seed(a.seed)
L=ctypes.CDLL('/tmp/w/'+a.so);P=ctypes.c_void_p;p=lambda x:x.ctypes.data_as(P);NO,NC,NA=73,78,15;NT=70;n,T=a.n,a.T
W=np.array([1,1.5,.8,.5,1.5,.03,10,.05,1e-5,.15,.2,.15,10,.3,10,.3,.3,10,10,0,0,0,0,0],float)
for kv in a.w.split(','):
    if kv: k,v=kv.split('=');W[int(k)]=float(v)
# mirror
jp=[6,7,8,9,10,11,0,1,2,3,4,5,12,13,14];js=[1,-1,-1,1,1,-1]*2+[-1,-1,1]
perm=[];sg=[]
def add(pp,ss):
    b=len(perm);perm.extend(b+i for i in pp);sg.extend(ss)
add([0,1,2],[1,-1,1]);add([0,1,2],[-1,1,-1]);add([0,1,2],[1,-1,1]);add([0,1,2],[1,-1,1]);add([3,4,5,0,1,2],[1,-1,1]*2)
for _ in range(3): add(jp,js)
add([1,0],[1,1]);add([0,1,2],[1,-1,-1]);add([0],[1]);add([0],[-1]);add([0,1],[1,-1]);add([0],[1]);assert len(perm)==NO
OP=torch.tensor(perm);OS=torch.tensor(sg,dtype=torch.float32);JP=torch.tensor(jp);JS=torch.tensor(js,dtype=torch.float32)
CP=torch.cat([OP[:NT],NT+torch.tensor([0,1,2,4,3,5,6,7])]);CS=torch.cat([OS[:NT],torch.tensor([1,-1,1,1,1.,1,1,1])])
H=[int(h) for h in a.hid.split(',')]
def mlp(i,o):
    l=[]
    for h in H: l+=[nn.Linear(i,h),nn.ELU()];i=h
    f=nn.Linear(i,o);f.weight.data*=.05;f.bias.data*=0;return nn.Sequential(*l,f)
class AC(nn.Module):
    def __init__(s):
        super().__init__();s.pi=mlp(NO,NA);s.v=mlp(NC,1);s.ls=nn.Parameter(torch.full((NA,),np.log(.4)))
        s.register_buffer('mu',torch.zeros(NO));s.register_buffer('sd',torch.ones(NO));s.register_buffer('cnt',torch.tensor(1e-2))
    def nrm(s,o): return ((o-s.mu)/s.sd).clamp(-6,6)
    def act(s,o): return .5*(s.pi(s.nrm(o))+ (s.pi(s.nrm(o[:,OP]*OS))[:,JP]*JS))
    def val(s,c):
        f=lambda c:s.v(torch.cat([((c[:,:NT]-s.mu[:NT])/s.sd[:NT]).clamp(-6,6),c[:,NT:]],1))
        return .5*(f(c)+f(c[:,CP]*CS))[:,0]
    def std(s): l=.5*(s.ls+s.ls[JP]);return l.clamp(np.log(a.minstd),np.log(s.cap)).exp()
    def upd(s,o):  # mirror-symmetrised running normaliser
        o=torch.cat([o,o[:,OP]*OS]);m=o.mean(0);v=o.var(0);k=float(s.cnt);w=max(1/(k+1),0.0) 
        s.cnt+=1;
        if k<600:
            d=m-s.mu;s.sd.copy_(((1-w)*s.sd**2+w*v+w*(1-w)*d*d).sqrt().clamp(min=.02));s.mu+=w*d
AC.cap=1.0
def widen(sd):   # from the 70 inputs of the first policy to these 73
    if sd['mu'].shape[0]==NO: return sd
    w=sd['pi.0.weight'];sd['pi.0.weight']=torch.cat([w,torch.zeros(w.shape[0],3)],1)
    w=sd['v.0.weight'];sd['v.0.weight']=torch.cat([w,torch.zeros(w.shape[0],3)],1)
    sd['mu']=torch.cat([sd['mu'],torch.tensor([0,0,.6])]);sd['sd']=torch.cat([sd['sd'],torch.tensor([.5,.5,.7])]);return sd
net=AC()
if a.init:
    net.load_state_dict(widen(torch.load(a.init)));
    if a.std>0: net.ls.data.fill_(float(np.log(a.std)))
opt=torch.optim.Adam(net.parameters(),lr=a.lr);lr=a.lr
L.env_var(ctypes.c_double(a.var));L.env_init(('/tmp/w/'+a.xml).encode(),n,a.seed);J=a.J
if os.path.exists(a.K): KK=np.load(a.K).astype('f');L.env_K(p(KK))
def setj(): L.env_set(ctypes.c_double(J),p(W))
setj()
o=np.zeros((n,NO),'f');c=np.zeros((n,NC),'f');ot=o.copy();ct=c.copy();r=np.zeros(n,'f');d=np.zeros(n,'u1');L.env_obs(p(o),p(c))
O=torch.zeros(T+1,n,NO);C=torch.zeros(T+1,n,NC);A=torch.zeros(T,n,NA);R=torch.zeros(T,n);D=torch.zeros(T,n);LP=torch.zeros(T,n);MU=torch.zeros(T,n,NA);ON=torch.ones(T,n);on=torch.ones(n)
t0=time.time();tot=0;pp=np.zeros(12);ff=np.zeros(12);tt=np.zeros(24);ap1=np.zeros(12);af1=np.zeros(12);best=0
log=open(f'/tmp/w/{a.out}.log','a');SP=np.zeros(12);SF=np.zeros(12);TS=0;ns=0
for it in range(a.it):
    if a.std1>0: AC.cap=max(a.std1,a.std0*(a.std1/a.std0)**(it/a.stdit))
    with torch.no_grad():
        std=net.std();lstd=std.log()
        for t in range(T):
            O[t]=torch.from_numpy(o);C[t]=torch.from_numpy(c);mu=net.act(O[t]);sw=torch.rand(n);on=torch.where(on>0,(sw>.03).float(),(sw<.03).float());ON[t]=on;e=torch.randn_like(mu)*on[:,None];ac=mu+std*e;A[t]=ac;MU[t]=mu;LP[t]=(-.5*e*e-lstd).sum(1)
            x=np.ascontiguousarray(ac.numpy());L.env_step(p(x),p(o),p(c),p(r),p(d),p(ot),p(ct));R[t]=torch.from_numpy(r);D[t]=torch.from_numpy((d>0).astype('f'))
            m=np.nonzero(d==2)[0]
            if len(m): R[t,m]+=a.gamma*net.val(torch.from_numpy(ct[m]))
        O[T]=torch.from_numpy(o);C[T]=torch.from_numpy(c);S=C.clone();net.upd(O[:T].reshape(-1,NO)) if it<600 and not a.init else None
        V=net.val(S.reshape(-1,NC)).view(T+1,n);G=torch.zeros(T,n);g=torch.zeros(n)
        for t in reversed(range(T)): dl=R[t]+a.gamma*V[t+1]*(1-D[t])-V[t];g=dl+a.gamma*.95*(1-D[t])*g;G[t]=g
        Ret=(G+V[:T]).reshape(-1);Adv=G.reshape(-1);Adv=(Adv-Adv.mean())/(Adv.std()+1e-6)
    fo=O[:T].reshape(-1,NO);fs=S[:T].reshape(-1,NC);fa=A.reshape(-1,NA);fl=LP.reshape(-1);fm=MU.reshape(-1,NA);fon=ON.reshape(-1);N=n*T;B=N//5;kls=0;nk=0
    for ep in range(3):
        q=torch.randperm(N)
        for b in range(0,N-B+1,B):
            i=q[b:b+B];mu=net.act(fo[i]);s=net.std();lp=(-.5*((fa[i]-mu)/s)**2-s.log()).sum(1);ra=(lp-fl[i]).exp();ad=Adv[i]
            v=net.val(fs[i]);vl=((v-Ret[i])**2).mean();loss=-(torch.min(ra*ad,ra.clamp(.8,1.2)*ad)*fon[i]).mean()/.5+.5*vl*VS if (VS:=1.0/float(Ret.var()+1)) else 0
            loss=loss-a.ent*s.log().sum()
            with torch.no_grad(): kl=float(((s/std).log()+(std**2+(fm[i]-mu)**2)/(2*s*s)-.5).sum(1).mean())
            kls+=kl;nk+=1
            if kl>.01: lr=max(3e-6,lr/1.3)
            elif kl<.003: lr=min(a.lr,lr*1.3)
            for gq in opt.param_groups: gq['lr']=lr
            opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(net.parameters(),1.);opt.step()
    EMA={k:(v.clone() if it==0 else (EMA[k]*.99+.01*v if v.is_floating_point() else v.clone())) for k,v in net.state_dict().items()}
    tot+=N;L.env_stats(p(pp),p(ff),p(tt));SP+=pp;SF+=ff;TS=TS+tt;ns+=T;ap1=.97*ap1+pp;af1=.97*af1+ff
    # curriculum: the top bins under the present maximum
    k=min(11,int(J/5));lo=max(0,k-1);f=af1[lo:k+1].sum()/max(1,ap1[lo:k+1].sum())
    if ap1[lo:k+1].sum()>20:
        if f<.35: J=min(a.Jcap,J+.15)
        elif f>.5: J=max(5,J-.15)
    setj()
    if it%25==24:
        s=f"{it+1} {tot/1e6:.1f}M {(time.time()-t0)/60:.1f}min J{J:.1f} rew{float(R.mean()):.3f} lr{lr:.1e} kl{kls/nk:.3f} std{float(net.std().mean()):.2f} ev{1-float((Ret-V[:T].reshape(-1)).var()/Ret.var()):.2f} fallrate/s {float(D.mean())*50:.3f} fell% "+' '.join('%d'%(100*x/max(1,y)) for x,y in zip(SF,SP))+' | '+' '.join('%.3f'%(x/ns) for x in TS[:19])+' verr %.2f quietfell %d cleanfell %d lost %d'%(TS[23]/ns,TS[20],TS[21],TS[22])
        print(s,file=log,flush=True);SP[:]=0;SF[:]=0;TS=0;ns=0
        torch.save(net.state_dict(),f'/tmp/w/{a.out}.pt');torch.save(EMA,f'/tmp/w/{a.out}_ema.pt')
        if it%500==499: torch.save(net.state_dict(),f'/tmp/w/{a.out}_{it+1}.pt')
        if time.time()-t0>a.hours*3600: break
