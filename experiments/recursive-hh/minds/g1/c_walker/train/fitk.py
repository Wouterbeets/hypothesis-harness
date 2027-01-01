# learn the belief's gains K by regression, on the states the policy meets with the belief in the loop
import sys
PT=sys.argv[1];ROUNDS=int(sys.argv[2]);OUT=sys.argv[3];START=sys.argv[4] if len(sys.argv)>4 else ''
sys.argv=['x','--n','1024','--init',PT,'--J','60','--K',START or 'none','--seed','77','--out','fit','--var','0']
exec(open('/tmp/w/ppo2.py').read().split("O=torch.zeros")[0]);torch.set_num_threads(3)
NR=44;cap=1500000;LR=np.zeros((cap,NR),'f');LU=np.zeros((cap,NR),'f');LI=np.zeros((cap,3),'i');L.env_logged.restype=ctypes.c_long
mj=lambda off:[off+k for k in jp]
MP=np.array([0,1,2,3,4,5]+[6+k for k in jp]+[21,22,23,24,25,26]+[27+k for k in jp]+[42,43]);MS=np.array([1,-1,1,-1,1,-1]+js+[1,-1,1,-1,1,-1]+js+[1,-1],'f')
pp=np.zeros(12);ff=np.zeros(12);tt=np.zeros(24)
def roll(n):
    nf=0
    with torch.no_grad():
        for t in range(n):
            x=np.ascontiguousarray(net.act(torch.from_numpy(o)).numpy());L.env_step(p(x),p(o),p(c),p(r),p(d),p(ot),p(ct));nf+=(d==1).sum()
    return nf
roll(100);acc={}
names=dict(pos=(0,3),tilt=(3,5),q=(6,21),v=(21,24),w=(24,27),dq=(27,42),F=(42,44))
for rd in range(ROUNDS):
    L.env_stats(p(pp),p(ff),p(tt));L.env_log(p(LR),p(LU),p(LI),ctypes.c_long(cap));t1=time.time();nf=roll(700);n=L.env_logged();L.env_stats(p(pp),p(ff),p(tt))
    R=LR[:n];U=LU[:n];I=LI[:n];g=(I[:,2]/1e6).astype('f')[:,None];KK=np.zeros((3,4,2,NR,NR),'f');KO=np.zeros_like(KK);L.env_getK(p(KO))
    z=1;m=I[:,1]==1;e=np.zeros((m.sum(),NR),'f');cc=I[m,0];Rm=R[m];gm=g[m]
    for c_ in range(4):
        q=cc==c_;e[q]=(1-gm[q])*(Rm[q]@KO[z,c_,0].T)+gm[q]*(Rm[q]@KO[z,c_,1].T)
    err=U[m]-e;print('round',rd,'rows',n,'%.0fs'%(time.time()-t1),'falls/s %.3f'%(nf/1024/14),'lost',tt[22],'rms left at z~1:',{k:round(float(np.sqrt((err[:,a:b]**2).mean())),4) for k,(a,b) in names.items()},flush=True)
    for zz in range(3):
        for c_ in range(4):
            q=(I[:,1]==zz)&(I[:,0]==c_);qm=(I[:,1]==zz)&(I[:,0]==[0,2,1,3][c_])
            X=np.concatenate([np.concatenate([R[q]*(1-g[q]),R[q]*g[q]],1),np.concatenate([R[qm][:,MP]*MS*(1-g[qm]),R[qm][:,MP]*MS*g[qm]],1)]).astype('d');Y=np.concatenate([U[q],U[qm][:,MP]*MS]).astype('d')
            A,B=X.T@X,X.T@Y
            if (zz,c_) in acc: A0,B0=acc[zz,c_];A+=.5*A0;B+=.5*B0
            acc[zz,c_]=(A,B);K=np.linalg.solve(A+np.diag(1e-3*np.diag(A)+1e-6*len(X)*np.tile(np.r_[np.full(3,1e-4),np.full(18,1e-4),np.full(6,.01),np.full(15,.09),1,1],2)+1e-9),B).T
            KK[zz,c_,0]=K[:,:NR];KK[zz,c_,1]=K[:,NR:]
    L.env_K(p(KK));np.save(OUT,KK)
