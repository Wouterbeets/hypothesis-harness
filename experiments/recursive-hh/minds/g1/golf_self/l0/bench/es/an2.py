import numpy as np,glob
W=249;A=np.concatenate([(lambda d:d[:len(d)//W*W].reshape(-1,W))(np.fromfile(p,'f4')) for p in glob.glob('trace3/*.bin')])[::5]
aux="ball_d ball_vx ball_vy aim_x aim_y aim_d behind aside pad_x pad_y pad_d charge holes lx ly rx ry ball_z hole_x hole_y stride ball_v lately".split()
c=lambda n:A[:,1+91+aux.index(n)];wa=A[:,115+105:115+128];
wb,wp,wbh,wad,wc=[wa[:,aux.index(n)] for n in ('ball_d','pad_d','behind','aim_d','charge')]
o=np.c_[A[:,115+5]*A[:,115+42],A[:,115+6]*A[:,115+43]]
pd=np.c_[c('pad_x'),c('pad_y')];cos=(o*pd).sum(1)/(np.linalg.norm(o,axis=1)*np.linalg.norm(pd,axis=1)+1e-6)
b=np.c_[A[:,18],A[:,19]];cb=(o*b).sum(1)/(np.linalg.norm(o,axis=1)*np.linalg.norm(b,axis=1)+1e-6)
ch=c('charge')
for lo in np.arange(0,1,.1):
    m=(ch>=lo)&(ch<lo+.1);print('charge %.1f n%d  wball %.2f wpad %.2f wbehind %.2f waim %.2f wch %.2f | cos pad %.2f ball %.2f'%(lo,m.sum(),wb[m].mean(),wp[m].mean(),wbh[m].mean(),wad[m].mean(),wc[m].mean(),cos[m].mean(),cb[m].mean()))
print(np.corrcoef(cos,wp)[0,1],np.corrcoef(cos,wb)[0,1],np.percentile(wb,[5,25,50,75,95]),np.percentile(wp,[5,25,50,75,95]))
for a,bb in [(0,.05),(.05,.5),(.5,1),(1,2),(2,9)]:
    m=(wp>=a)&(wp<bb);print('wpad',a,bb,m.mean(),'cospad',cos[m].mean(),'wball',wb[m].mean())
