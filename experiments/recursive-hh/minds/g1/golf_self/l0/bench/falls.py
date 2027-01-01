import numpy as np,glob
NV=37;NX=91+23;W=1+NX+2*NV;a0=91
R=[]
for p in glob.glob('/tmp/l0/trace/*.bin')+glob.glob('/tmp/l0/keep/*.bin'):
    d=np.fromfile(p,'f4'); d=d[:len(d)//W*W].reshape(-1,W)
    if len(d)>100:R.append(d)
def feat(d,i):
    x=d[i,1:1+NX];v=d[i,1+NX:]; w=d[max(0,i-50):i]
    c=np.clip(v[[5,6,10]]*v[[NV+5,NV+6,NV+10]],-3,3); b=d[max(0,i-50),1+NX:];c0=np.clip(b[[5,6,10]]*b[[NV+5,NV+6,NV+10]],-3,3)
    return [x[a0],np.hypot(*x[a0+13:a0+15]),np.hypot(*x[a0+15:a0+17]),x[a0+21],*c,np.abs(c-c0).sum(),x[5],x[6],x[10],x[12],abs(x[1]),abs(x[2]),np.minimum(np.hypot(w[:,1+a0+13],w[:,1+a0+14]),np.hypot(w[:,1+a0+15],w[:,1+a0+16])).min()]
names='ball_d lfoot-ball rfoot-ball ball_v cx cy cz dcmd vx vy wz step_y |lx| |ly| minfootball1s'.split()
F=[];B=[];rng=np.random.default_rng(0)
for d in R:
    t=d[:,0]; gap=np.nonzero(np.diff(t)>2.5)[0]
    # file end is a fall too when the cell was reborn
    for g in gap:
        if np.diff(t)[g]<6: F.append([feat(d,max(0,g-k)) for k in (50,30)])
    for i in rng.integers(60,len(d),400): B.append(feat(d,i))
F=np.array(F);B=np.array(B);print('files',len(R),'falls',len(F))
for j,n in enumerate(names):
    print('%14s  base med %.2f [%.2f %.2f]'%(n,*np.percentile(B[:,j],[50,10,90])), ' 1.0s before %.2f [%.2f %.2f]  0.6s before %.2f [%.2f %.2f]'%(*np.percentile(F[:,0,j],[50,10,90]),*np.percentile(F[:,1,j],[50,10,90])) if len(F) else '')
