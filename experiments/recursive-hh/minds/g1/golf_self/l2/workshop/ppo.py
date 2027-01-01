import torch,numpy as np,ctypes,time,sys,os,subprocess
torch.set_num_threads(int(os.environ.get('TH','1')))
tag=sys.argv[1];secs=float(sys.argv[2]);so='/tmp/l2/env_%s.so'%tag
subprocess.check_call('gcc -O3 -march=native -ffast-math -w -shared -fPIC -o %s /tmp/l2/env.c -lm'%so,shell=True)
L=ctypes.CDLL(so);NO=41;N=1024;T=48;G=float(os.environ.get('G','.97'));LAM=.92
fp=lambda a:a.ctypes.data_as(ctypes.c_void_p)
def net(o,h=128): return torch.nn.Sequential(torch.nn.Linear(NO,h),torch.nn.Tanh(),torch.nn.Linear(h,h),torch.nn.Tanh(),torch.nn.Linear(h,o))
pi=net(3,96);vf=net(1,128);ls=torch.nn.Parameter(torch.tensor([-.5,-.5,-1.]))
with torch.no_grad(): pi[-1].weight*=.01;pi[-1].bias*=0
opt=torch.optim.Adam([*pi.parameters(),*vf.parameters(),ls],lr=3e-4);it=0;ck='/tmp/l2/ck_%s.pt'%tag
if os.path.exists(ck): z=torch.load(ck);pi.load_state_dict(z['pi']);vf.load_state_dict(z['vf']);ls.data=z['ls'];opt.load_state_dict(z['opt']);it=z['it']
ls.data.clamp_(min=float(os.environ.get('LS0','-9')))
LR=float(os.environ.get('LR','3e-4'))
for g in opt.param_groups: g['lr']=LR
o=np.zeros((N,NO),'f4');r=np.zeros(N,'f4');d=np.zeros(N,'f4');st=np.zeros(3,'f4')
L.env_init(N,ctypes.c_long(it+int(time.time())%100000),fp(o));t0=time.time();M=torch.tensor([2.,1.5,1.]);acc=[]
while time.time()-t0<secs:
    O=np.zeros((T+1,N,NO),'f4');A=torch.zeros(T,N,3);LP=torch.zeros(T,N);R=np.zeros((T,N),'f4');DN=np.zeros((T,N),'f4');st[:]=0
    with torch.no_grad():
        for t in range(T):
            O[t]=o;mu=pi(torch.from_numpy(o));a=mu+ls.exp()*torch.randn(N,3);A[t]=a;LP[t]=(-.5*((a-mu)/ls.exp())**2-ls).sum(1)
            u=(a*M).numpy().astype('f4');L.env_step(fp(u),fp(o),fp(r),fp(d),fp(st));R[t]=r;DN[t]=d
        O[T]=o;Oz=torch.from_numpy(O);V=vf(Oz.reshape(-1,NO)).reshape(T+1,N)
        adv=torch.zeros(T,N);g=torch.zeros(N);Rt=torch.from_numpy(R);Dt=torch.from_numpy(DN)
        for t in range(T-1,-1,-1):
            nd=1-Dt[t];de=Rt[t]+G*V[t+1]*nd-V[t];g=de+G*LAM*nd*g;adv[t]=g
        ret=adv+V[:-1]
    acc.append(st.copy()*60/(T*N*.64));X=Oz[:-1].reshape(-1,NO);a=A.reshape(-1,3);lp=LP.reshape(-1);ad=adv.reshape(-1);re=ret.reshape(-1);ad=(ad-ad.mean())/ad.std()
    for ep in range(4):
        P=torch.randperm(len(X))
        for b in P.split(8192):
            mu=pi(X[b]);l=(-.5*((a[b]-mu)/ls.exp())**2-ls).sum(1);ra=(l-lp[b]).exp();loss=-torch.min(ra*ad[b],ra.clamp(.8,1.2)*ad[b]).mean()+.5*(vf(X[b]).squeeze(1)-re[b]).pow(2).mean()-.002*ls.sum()+.002*(mu**2).mean()
            opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_([*pi.parameters(),*vf.parameters(),ls],.5);opt.step();ls.data.clamp_(min=float(os.environ.get('LSMIN','-1.9')))
        kl=(lp[b]-l).mean().item()
        if kl>.02:break
    it+=1
    if it%10==0:
        m=np.mean(acc[-10:],0);ev=1-((re-V[:-1].reshape(-1)).var()/re.var()).item();print(it,'%.0fs pts %.2f holes %.2f emp %.3f ev %.2f kl %.3f sd %s'%(time.time()-t0,*m,ev,kl,ls.exp().detach().numpy().round(2)),flush=True)
torch.save(dict(pi=pi.state_dict(),vf=vf.state_dict(),ls=ls.data,opt=opt.state_dict(),it=it),ck)
