import numpy as np,glob
names="height lean_x lean_y com_x com_y vel_x vel_y vel_z spin_x spin_y spin_z step_x step_y load_l load_r cop_x cop_y goal_x goal_y goal_yaw down pace".split()
aux="ball_d ball_vx ball_vy aim_x aim_y aim_d behind aside pad_x pad_y pad_d charge holes lx ly rx ry ball_z hole_x hole_y stride ball_v lately".split()
W=249;D=[]
for p in sorted(glob.glob('trace/*.bin')):
    d=np.fromfile(p,'f4');D.append(d[:len(d)//W*W].reshape(-1,W))
A=np.concatenate(D);x=A[:,1:115];V=A[:,115:243];nv=37
ch=lambda n:x[:,names.index(n)] if n in names else x[:,91+aux.index(n)]
g=V[:,:37];w=V[:,37:74];ga=V[:,82:105];wa=V[:,105:128]
print('mean weights'); 
for i in range(37): 
    if w[:,i].mean()>.01: print((names+['q%d'%k for k in range(15)])[i],'w %.2f g mean %.2f sd %.2f'%(w[:,i].mean(),g[:,i].mean(),g[:,i].std()))
for i in range(23):
    if wa[:,i].mean()>.001: print(aux[i],'w %.2f g %.2f sd %.2f'%(wa[:,i].mean(),ga[:,i].mean(),ga[:,i].std()))
o=np.c_[g[:,5]*w[:,5],g[:,6]*w[:,6],g[:,10]*w[:,10]];
print('order pct vx',np.percentile(o[:,0],[1,10,25,50,75,90,99]).round(2),'vy',np.percentile(o[:,1],[1,10,25,50,75,90,99]).round(2),'wz',np.percentile(o[:,2],[1,10,25,50,75,90,99]).round(2))
k=np.ones(20)/20
v=np.c_[ch('vel_x'),ch('vel_y'),ch('spin_z')]
for i,n in enumerate(['vx','vy','wz']):
    a=np.convolve(o[:,i],k,'same')[::10];b=np.convolve(v[:,i],k,'same')
    best=max((np.corrcoef(a,np.roll(b,-l)[::10])[0,1],l) for l in range(0,40,3))
    b=np.roll(b,-best[1])[::10];s=np.polyfit(a,b,1);print(n,'corr %.2f lag %.2fs slope %.2f off %.2f resid %.2f'%(best[0],best[1]*.04,*s,(b-np.polyval(s,a)).std()))
bd=ch('ball_d');pd=ch('pad_d');ad=ch('aim_d');c=ch('charge');bv=ch('ball_v')
prog=np.r_[0,-np.diff(ad)];prog[abs(prog)>.3]=0;dt=.04;n=len(ad)
print('progress m/min',prog.sum()/(n*dt/60),'time on pad %.2f near ball(<.5) %.2f mid %.2f far(>1.5) %.2f'%((pd<.6).mean(),(bd<.5).mean(),((bd>=.5)&(bd<1.5)).mean(),(bd>1.5).mean()))
for lo,hi in [(0,.3),(.3,.4),(.4,.5),(.5,.7),(.7,1),(1,1.5),(1.5,3),(3,9)]:
    m=(bd>=lo)&(bd<hi);print('ball_d %.1f-%.1f share %.2f prog %.2f  speed %.2f m/s behind %.2f |aside| %.2f orders %.2f %.2f'%(lo,hi,m.mean(),prog[m].sum()/(n*dt/60),.3*np.hypot(v[m,0],v[m,1]).mean(),ch('behind')[m].mean(),abs(ch('aside')[m]).mean(),o[m,0].mean(),abs(o[m,1]).mean()))
print('walk speed m/s mean',.3*np.hypot(v[:,0],v[:,1]).mean(),'charge mean',c.mean())
