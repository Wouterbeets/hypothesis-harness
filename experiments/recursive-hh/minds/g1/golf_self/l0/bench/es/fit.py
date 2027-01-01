import numpy as np,glob,os
W=249;np.random.seed(0)
names="height lean_x lean_y com_x com_y vel_x vel_y vel_z spin_x spin_y spin_z step_x step_y load_l load_r cop_x cop_y goal_x goal_y goal_yaw down pace".split()
aux="ball_d ball_vx ball_vy aim_x aim_y aim_d behind aside pad_x pad_y pad_d charge holes lx ly rx ry ball_z hole_x hole_y stride ball_v lately".split()
ix=lambda n:1+(names.index(n) if n in names else 91+aux.index(n))
Xs=[];Ys=[];Es=[]
for e,p in enumerate(sorted(glob.glob('trace/*.bin'))):
    d=np.fromfile(p,'f4');d=d[:len(d)//W*W].reshape(-1,W)[::3]
    c=lambda n:d[:,ix(n)]
    w=d[:,115:243][:,82+23:128]; g=d[:,115:243]
    play=(c('charge')>.45)&(c('pad_d')>.0)&(c('charge')<.98)
    bx,by=c('goal_x')*1,c('goal_y')*1; bd=c('ball_d'); n=np.hypot(bx,by)+1e-6; bx,by=bx/n*bd,by/n*bd
    X=np.c_[bx,by,np.clip(1/(bd+.15),0,4),bx/(bd+.1),by/(bd+.1),c('aim_x'),c('aim_y'),np.minimum(c('aim_d'),3),c('ball_vx'),c('ball_vy'),c('behind'),c('aside'),c('vel_x'),c('vel_y'),c('spin_z')]
    Y=np.c_[g[:,5]*g[:,42],g[:,6]*g[:,43],g[:,10]*g[:,47]]
    m=play&(bd<2.5);Xs.append(X[m]);Ys.append(Y[m]);Es+= [e]*m.sum()
X=np.concatenate(Xs);Y=np.concatenate(Ys);E=np.array(Es);print(X.shape)
mu,sd=X.mean(0),X.std(0);Z=(X-mu)/sd;tr=E%5!=0;te=~tr;H=48
def init(a,b): return np.random.randn(a,b)/np.sqrt(a)
P=[init(15,H),np.zeros(H),init(H,H),np.zeros(H),init(H,3)*.3,np.zeros(3)];m=[0*p for p in P];v=[0*p for p in P]
lim=np.array([2.6,1.8,1.]);Yc=np.clip(Y,-lim,lim)/lim
def fw(Z):
    a=np.tanh(Z@P[0]+P[1]);b=np.tanh(a@P[2]+P[3]);return a,b,b@P[4]+P[5]
I=np.nonzero(tr)[0]
for t in range(1,16001):
    i=np.random.choice(I,256);a,b,o=fw(Z[i]);e=(o-Yc[i]);ga=np.clip(e,-.5,.5)/256
    gb=ga@P[4].T*(1-b*b);gg=gb@P[2].T*(1-a*a)
    G=[Z[i].T@gg,gg.sum(0),a.T@gb,gb.sum(0),b.T@ga,ga.sum(0)];lr=.002*(1-t/16001)+1e-5
    for k in range(6): m[k]=.9*m[k]+.1*G[k];v[k]=.999*v[k]+.001*G[k]**2;P[k]-=lr*m[k]/(1-.9**t)/(np.sqrt(v[k]/(1-.999**t))+1e-8)
o=fw(Z)[2]
print('R2 train',1-((o-Yc)[tr]**2).sum(0)/((Yc[tr]-Yc[tr].mean(0))**2).sum(0),'test',1-((o-Yc)[te]**2).sum(0)/((Yc[te]-Yc[te].mean(0))**2).sum(0))
with open('es/boss.h','w') as f:
    def w(n,a): f.write('static const float %s[]={%s};\n'%(n,','.join('%.5ff'%q for q in a.ravel())))
    w('Bm',mu);w('Bs',sd)
    for k,q in zip(['B0','b0','B1','b1','B2','b2'],P): w(k,q)
