import sys
from gd import *
import ld
nm,lg=sys.argv[1:3]
L=ld.load('logs/%s_*'%lg);z=np.load('logs/q_%s.npz'%nm)
X=[];Y=[]
for k in z:
    F=z[k];n=len(F);best=min(L,key=lambda a:np.median(np.hypot(*(a[:200,[ld.I['bx'],ld.I['by']]]-F[np.minimum((a[:200,0]/.02).round().astype(int),n-1)][:,14:16]).T)))
    a=best;t=np.arange(n)*.02;q=np.clip(np.searchsorted(a[:,0],t-.011,side='right')-1,0,len(a)-1);g=lambda s:a[q,ld.I[s]]
    c,s=np.cos(F[:,2]),np.sin(F[:,2]);dx,dy=F[:,14]-F[:,0],F[:,15]-F[:,1];bx,by=c*dx+s*dy,-s*dx+c*dy;f=.4*np.maximum(1,np.hypot(bx,by)/.8)
    px,py=np.clip(1.2*bx/f,-1.3,1.3),np.clip(1.2*by/f,-1.35,1.35);S,C,ph,j=states(F);age=t-a[q,0]
    X.append(np.c_[g('gx'),g('gy'),g('gs'),px,py,S[:,0]/.3,S[:,1]/.3,S[:,2],bx,by,age]);Y.append(C/[.3,.3,1])
X=np.concatenate(X);Y=np.concatenate(Y);ok=(X[:,10]<.64);X,Y=X[ok],Y[ok]
for c in range(3):
    st=(abs(Y[:,:2]).max(1)>.01);A=np.c_[np.ones(len(X)),X[:,:10]];lim=[2.6,1.6,.98][c];m=(abs(Y[:,c])<lim)&st
    w=np.linalg.lstsq(A[m],Y[m,c],rcond=None)[0];print('cmd',c,'~ 1 gx gy gs pullx pully vx vy w bx by',w.round(2),'resid',(Y[m,c]-A[m]@w).std().round(2),'sd',Y[m,c].std().round(2))
print('zero-cmd frac',(abs(Y[:,:2]).max(1)<.01).mean())
for c,p in((0,3),(1,4)):
    for nme,r in(('ask+pull',np.clip(X[:,c]+X[:,p],*((-2.67,2.67) if c==0 else (-1.67,1.67)))),('ask',np.clip(X[:,c],-2.67,2.67))): print(nme,c,'corr',np.corrcoef(r,Y[:,c])[0,1].round(3),'rms',np.sqrt(((r-Y[:,c])**2).mean()).round(2))
