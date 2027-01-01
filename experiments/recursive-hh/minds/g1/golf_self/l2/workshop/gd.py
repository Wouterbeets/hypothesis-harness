import numpy as np
NS=18
def states(X):
    n=len(X);F=X;c,s=np.cos(F[:,2]),np.sin(F[:,2]);rot=lambda a,b:(c*a+s*b,-s*a+c*b);wr=lambda x:np.angle(np.exp(1j*x));d=lambda u:np.r_[0,0,u[2:]-u[:-2]]/.04
    V=rot(d(F[:,0]),d(F[:,1]));w=wr(d(F[:,2])*.04)/.04
    l=rot(F[:,3]-F[:,0],F[:,4]-F[:,1]);r=rot(F[:,7]-F[:,0],F[:,8]-F[:,1]);fl=rot(d(F[:,3]),d(F[:,4]));fr=rot(d(F[:,7]),d(F[:,8]))
    S=np.c_[V[0],V[1],w,l[0],l[1],r[0],r[1],fl[0],fl[1],fr[0],fr[1],wr(F[:,6]-F[:,2]),wr(F[:,10]-F[:,2]),F[:,5],F[:,9],F[:,12],F[:,13],F[:,11]-.68]
    jump=np.r_[1,(np.hypot(np.diff(F[:,0]),np.diff(F[:,1]))>.05)|(np.diff(F[:,21])>0)].astype(bool)|(np.abs(S[:,:2]).max(1)>1.6)|(np.r_[0,np.abs(np.diff(X[:,0]))+np.abs(np.diff(X[:,1]))]==0)
    t=np.arange(n)*.02;q=(F[:,5]-F[:,9])*np.exp(-2j*np.pi*t*1.28);z=np.convolve(q,np.hanning(61),'same');ph=np.mod(np.angle(z)/(2*np.pi)+t*1.28,1)
    return S,F[:,23:26],ph,jump
OUT=[0,1,2,7,8,9,10,11,12,13,14,15,16,17]
def feats(S,C0,C1,ph): return np.c_[S*SC,C1*[2,3,1],C0*[2,3,1],np.sin(2*np.pi*ph),np.cos(2*np.pi*ph),np.sin(4*np.pi*ph),np.cos(4*np.pi*ph)]
SC=np.array([2,2,.7,6,6,6,6,.8,.8,.8,.8,4,4,20,20,5,5,20.])
def load(names):
    A=[]
    for nm in names:
        z=np.load('/tmp/l2/logs/q_%s.npz'%nm)
        for k in z: A.append(states(z[k])+(z[k],))
    return A
def pairs(A):
    X=[];Y=[]
    for S,C,ph,j,_ in A:
        J=j|np.roll(j,1)|np.roll(j,2);ok=~J;ok=ok&np.roll(ok,-1)&np.roll(ok,-2);ok[:4]=0;ok[-4:]=0;i=np.where(ok)[0]
        dp=(ph[i+2]-ph[i]+.5)%1-.5;q=(dp>0)&(dp<.12);i=i[q];dp=dp[q]
        X.append(feats(S[i],C[i],.5*(C[i+1]+C[i+2]),ph[i]));Y.append(np.c_[S[i+2][:,OUT]-S[i][:,OUT],dp*20])
    return np.concatenate(X),np.concatenate(Y)
