# evq.py POLICY K z hours [n]: standing lives, no shove, 330 s each. falls and how long after the start
import sys
PT,KF,Z,H=sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4]);n_=max(1,int(H*3600/330))
sys.argv=['x','--n',str(n_),'--init',PT,'--so','envq.so','--K',KF,'--seed','4321','--out','evq','--var','0']
src=open('/tmp/w/ppo2.py').read().split("O=torch.zeros")[0].replace("L.env_var(","L.env_q(ctypes.c_double(%g));L.env_var("%Z);exec(src);torch.set_num_threads(1)
at=[];alive=np.ones(n_,bool)
with torch.no_grad():
    for t in range(16500):
        x=np.ascontiguousarray(net.act(torch.from_numpy(o)).numpy());L.env_step(p(x),p(o),p(c),p(r),p(d),p(ot),p(ct));k=(d==1)&alive
        if k.any(): at+=[round(t*.02,1)]*int(k.sum());alive&=~k
print(PT,'noise',Z,'lives',n_,'of 330 s, fell',len(at),'at',at,flush=True)
