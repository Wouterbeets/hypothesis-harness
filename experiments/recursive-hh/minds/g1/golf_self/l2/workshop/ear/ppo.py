import torch,numpy as np,ctypes,time,sys,os,subprocess
torch.set_num_threads(int(os.environ.get('TH','1')))
tag=sys.argv[1];secs=float(sys.argv[2]);so='/tmp/l2v/env_%s.so'%tag
subprocess.check_call('gcc -O3 -march=native -ffast-math -w -shared -fPIC -o %s /tmp/l2v/env.c -lm'%so,shell=True)
L=ctypes.CDLL(so);NO=63;N=1024;T=48;G=float(os.environ.get('G','.97'));LAM=.92
fp=lambda a:a.ctypes.data_as(ctypes.c_void_p)
def net(o,h=128): return torch.nn.Sequential(torch.nn.Linear(NO,h),torch.nn.Tanh(),torch.nn.Linear(h,h),torch.nn.Tanh(),torch.nn.Linear(h,o))
HP=144;pi=net(3,HP);vf=net(1,192);ls=torch.nn.Parameter(torch.tensor([-.5,-.5,-1.]))
with torch.no_grad(): pi[-1].weight*=.01;pi[-1].bias*=0
opt=torch.optim.Adam([*pi.parameters(),*vf.parameters(),ls],lr=3e-4);it=0;ck='/tmp/l2v/ck_%s.pt'%tag
if os.path.exists(ck): z=torch.load(ck);pi.load_state_dict(z['pi']);vf.load_state_dict(z['vf']);ls.data=z['ls'];opt.load_state_dict(z['opt']);it=z['it']
elif 1:
    z=torch.load('/tmp/l2v/ck_t4.pt')
    with torch.no_grad():
        for net_,k,h in((pi,'pi',96),(vf,'vf',128)):
            a,b,c=net_[0],net_[2],net_[4];q=z[k]
            a.weight[:h,:41]=q['0.weight'];a.weight[:h,41:]=0;a.bias[:h]=q['0.bias']
            b.weight[:h,:h]=q['2.weight'];b.weight[:h,h:]=0;b.bias[:h]=q['2.bias'];c.weight[:]=0;c.weight[:,:h]=q['4.weight'];c.bias[:]=q['4.bias']
            if k=='vf': c.weight[:]=0;c.bias[:]=0
    ls.data[:]=torch.tensor([-1.2,-1.2,-1.5])
ls.data.clamp_(min=float(os.environ.get('LS0','-9')))
LR=float(os.environ.get('LR','3e-4'))
for g in opt.param_groups: g['lr']=LR
o=np.zeros((N,NO),'f4');r=np.zeros(N,'f4');d=np.zeros(N,'f4');st=np.zeros(15,'f4')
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
            nd=(Dt[t]==0).float();de=Rt[t]+G*V[t+1]*nd-V[t];g=de+G*LAM*nd*g;adv[t]=g
        ret=adv+V[:-1]
    acc.append(st.copy());X=Oz[:-1].reshape(-1,NO);a=A.reshape(-1,3);lp=LP.reshape(-1);ad=adv.reshape(-1);re=ret.reshape(-1);ad=(ad-ad.mean())/ad.std()
    for ep in range(4):
        P=torch.randperm(len(X))
        for b in P.split(8192):
            mu=pi(X[b]);l=(-.5*((a[b]-mu)/ls.exp())**2-ls).sum(1);ra=(l-lp[b]).exp();loss=-torch.min(ra*ad[b],ra.clamp(.8,1.2)*ad[b]).mean()+.5*(vf(X[b]).squeeze(1)-re[b]).pow(2).mean()-.002*ls.sum()+.002*(mu**2).mean()
            opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_([*pi.parameters(),*vf.parameters(),ls],.5);opt.step();ls.data.clamp_(min=float(os.environ.get('LSMIN','-1.9')))
        kl=(lp[b]-l).mean().item()
        if kl>.02:break
    it+=1
    if it%100==0: torch.save(dict(pi=pi.state_dict(),vf=vf.state_dict(),ls=ls.data,opt=opt.state_dict(),it=it),ck)
    if it%10==0:
        m=np.sum(acc[-10:],0).reshape(3,5);ev=1-((re-V[:-1].reshape(-1)).var()/re.var()).item();k=60/(m[:,4]*.64);print(it,'%.0fs root: pts %.2f emp %.2f V %.2f | foreman: pts %.2f emp %.2f V %.2f | any: emp %.2f V %.3f | ev %.2f kl %.3f sd %s'%(time.time()-t0,m[0,0]*k[0],m[0,2]*k[0],m[0,3]/m[0,4],m[1,0]*k[1],m[1,2]*k[1],m[1,3]/m[1,4],m[2,2]*k[2],m[2,3]/m[2,4],ev,kl,ls.exp().detach().numpy().round(2)),flush=True)
torch.save(dict(pi=pi.state_dict(),vf=vf.state_dict(),ls=ls.data,opt=opt.state_dict(),it=it),ck)
