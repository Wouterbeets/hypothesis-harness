import numpy as np,glob,sys
NV=37;NX=91+23;W=1+NX+2*NV
R=[]
for p in glob.glob('/tmp/l0/trace/*.bin'):
    d=np.fromfile(p,'f4'); d=d[:len(d)//W*W].reshape(-1,W)
    if len(d)>500:R.append(d)
d=np.vstack(R);V=d[:,1+NX:]
print('mean weights',{i:round(float(V[:,NV+i].mean()),2) for i in range(NV) if V[:,NV+i].mean()>.04 and i<22})
ix=[5,6,10];lim=np.array([2.67,1.67,1]);A=[];B=[]
for r in R:
    v=r[:,1+NX:];c=np.clip(v[:,ix]*v[:,[NV+i for i in ix]],-lim,lim);y=r[:,[1+i for i in ix]]
    k=40;s=lambda a:np.array([np.convolve(a[:,j],np.ones(k)/k,'valid') for j in range(3)]).T
    c=s(c);y=s(y);l=20;A.append(c[:-l:20]);B.append(y[l::20])
A=np.vstack(A);B=np.vstack(B)
print('cmd mean',A.mean(0).round(2),'std',A.std(0).round(2),'got std',B.std(0).round(2))
M=np.c_[A,np.ones(len(A))];s=np.linalg.lstsq(M,B,rcond=None)[0].T;print(s.round(2));print('rms err',np.sqrt(((B-A)**2).mean(0)).round(2),'resid',np.sqrt(((B-M@s.T)**2).mean(0)).round(2))
print('sat frac',(abs(A)>lim*.95).mean(0).round(2), 'cmd~0',(abs(A)<.1).all(1).mean().round(2))
sp=np.hypot(d[:,6],d[:,7])*.3; print('speed mean',sp.mean().round(2),'charge mean',d[:,1+91+11].mean().round(2),'pad<.6',(d[:,1+91+10]<.6).mean().round(2))
