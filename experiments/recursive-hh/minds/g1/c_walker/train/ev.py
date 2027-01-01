import ctypes,numpy as np,torch,sys,re
src=open('/tmp/w/ppo.py').read()
pt,xml,J=sys.argv[1],sys.argv[2],float(sys.argv[3]);so=sys.argv[4] if len(sys.argv)>4 else 'env.so'; sys.argv=['x','--n','512','--xml',xml,'--so',so,'--init','/tmp/w/'+pt+'.pt','--J',str(J),'--out','evtmp']+(['--hid',sys.argv[5]] if len(sys.argv)>5 else [])
exec(src.split("O=torch.zeros")[0]);torch.set_num_threads(2)
pp=np.zeros(12);ff=np.zeros(12);tt=np.zeros(24);nf=0
with torch.no_grad():
    for t in range(1000):
        x=np.ascontiguousarray(net.act(torch.from_numpy(o)).numpy());L.env_step(p(x),p(o),p(c),p(r),p(d),p(ot),p(ct));nf+=(d==1).sum()
        if t==20: nf=0
L.env_stats(p(pp),p(ff),p(tt));print(xml,'J',J,'falls per env-second',nf/512/19.6,'fell%',(100*ff/np.maximum(1,pp)).astype(int),'terms',(tt[:18]/1000).round(3),'verr',tt[23]/1000)
