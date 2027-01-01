# put.py POLICY Z BOX : start from states of a recorded fall, every 0.25 s before it; does this policy live 6 s?
import sys
PT,Z,BX=sys.argv[1],float(sys.argv[2]),sys.argv[3];B=np=None
import numpy as np
B=np.fromfile(BX).reshape(-1,128);TT=B[-1,0];rows=[len(B)-1-int(k*12.5) for k in range(0,200)];rows=[i for i in rows if i>=0];n_=2*len(rows)
sys.argv=['x','--n',str(n_),'--init',PT,'--so','envq2.so','--K','/tmp/w/K1.npy','--seed','4321','--out','evq','--var','0']
src=open('/tmp/w/ppo2.py').read().split("O=torch.zeros")[0].replace("L.env_var(","L.env_q(ctypes.c_double(%g));L.env_var("%Z);exec(src);torch.set_num_threads(1)
D=ctypes.c_double
for k,i in enumerate(rows):
    for s in(0,1):
        L.env_put(2*k+s,p(B[i,2:24].copy()),p(B[i,24:45].copy()),p(B[i,45:60].astype('f')),D(.4*B[i,115]),D(.4*B[i,116]),D(.5*B[i,117]),1-2*s)
L.env_obs(p(o),p(c));dead=np.zeros(n_,bool)
with torch.no_grad():
    for t in range(300):
        x=np.ascontiguousarray(net.act(torch.from_numpy(o)).numpy());L.env_step(p(x),p(o),p(c),p(r),p(d),p(ot),p(ct));dead|=d==1
dd=dead.reshape(-1,2).sum(1);print(PT,'noise',Z,'falls by seconds before the recorded fall:',[(round(float(TT-B[i,0]),2),int(q)) for i,q in zip(rows,dd) if q])
