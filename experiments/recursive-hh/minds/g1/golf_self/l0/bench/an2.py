import numpy as np,glob,sys
NV=37;NX=91+23;W=1+NX+2*NV
C=[];Y=[];T=0;raw=[]
for p in glob.glob('/tmp/l0/trace/*.bin'):
    d=np.fromfile(p,'f4'); d=d[:len(d)//W*W].reshape(-1,W)
    if len(d)<300: continue
    T+=len(d)*.02
    c=d[:,1+NX+np.array([5,6,10])]; y=d[:,1+np.array([5,6,10])]
    raw.append(d); j=np.r_[0,np.nonzero(np.abs(np.diff(c,axis=0)).sum(1)>1e-4)[0]+1,len(d)]
    for a,b in zip(j[:-1],j[1:]):
        if b-a>150: C.append(c[a]);Y.append(np.r_[y[b-80:b].mean(0), np.abs(d[b-80:b,2:4]).mean()])   # last 1.6 s
C=np.array(C);Y=np.array(Y);E=Y[:,:3]-C
print('%s: %d segs, %.0f s. rms err vx %.2f vy %.2f wz %.2f | bias %s'%(sys.argv[1],len(C),T,*np.sqrt((E**2).mean(0)),E.mean(0).round(2)))
A=np.c_[C,np.ones(len(C))];s=np.linalg.lstsq(A,Y[:,:3],rcond=None)[0].T;print(s.round(2))
z=np.abs(C).sum(1)==0
if z.sum(): print('stand still: got',Y[z,:3].mean(0).round(2),'abs',np.abs(Y[z,:3]).mean(0).round(2))
for lo in np.arange(-4,4.6,.67):
    m=(abs(C[:,0]-lo)<.335)&(abs(C[:,1])<.8)
    if m.sum()>2: print('  vx %.1f->%.2f'%(C[m,0].mean(),Y[m,0].mean()),end='')
print()
