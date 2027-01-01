import sys; sys.path.insert(0,'/tmp/l1/py'); from feat import *; from net import Net
K=5; DEC=.17
def coast(bv,T):
    s=np.linalg.norm(bv,axis=1,keepdims=True)+1e-9; t=np.minimum(T,s/DEC); return bv/s*(s*t-.5*DEC*t*t), bv/s*np.maximum(0,s-DEC*T)
def state(d):   # 55 body numbers: 51 + feet relative to the pelvis
    x=d['x']; l=d['rel']-.1*x[:,D['lx']:D['lx']+2]; r=d['rel']-.1*x[:,D['rx']:D['rx']+2]
    return np.concatenate([d['body'],l/.2,r/.2],1)
def mir(S): return np.concatenate([mirror_body(S[:,:51]),S[:,53:55]*[1,-1],S[:,51:53]*[1,-1]],1).astype(np.float32)
def make(L):
    X=[];Y=[];F=[];N=[]
    for z in L:
        d=split(z); n=len(z); i=np.arange(1,n-K); S=state(d); t=d['t']
        fell=(t[i+K]-t[i])>.08*K+.5; clean0=(t[i]-t[i-1])<.5
        c,s=np.cos(d['yaw'][i]),np.sin(d['yaw'][i]); rot=lambda v: np.stack([c*v[:,0]+s*v[:,1],-s*v[:,0]+c*v[:,1]],1)
        dp=rot(d['pos'][i+K]-d['pos'][i]); dy=np.remainder(d['yaw'][i+K]-d['yaw'][i]+np.pi,2*np.pi)-np.pi
        db=rot(d['b'][i+K]-d['b'][i]); bve=rot(d['bvw'][i+K]); cd,cv=coast(d['bv'][i],.08*K)
        jump=np.linalg.norm(db,axis=1)>1.5; ok=clean0&~jump
        cm=np.concatenate([d['cmd'][i-1]]+[d['cmd'][i+k] for k in range(K)],1)
        x=np.concatenate([S[i],d['ph'][i],d['rel'][i],d['bv'][i],cm],1)
        y=np.concatenate([S[i+K]-S[i],dp/.1,dy[:,None]/.2,(db-cd)/.1,(bve-cv)/.2],1)
        X.append(x[ok]);Y.append(y[ok]);F.append(fell[ok])
    return np.concatenate(X).astype(np.float32),np.concatenate(Y).astype(np.float32),np.concatenate(F).astype(np.float32)
def mirX(X):
    M=X.copy(); M[:,:55]=mir(X[:,:55]); M[:,55:57]*=-1; M[:,57:61]*=np.array([1,-1,1,-1]); M[:,61:]*=np.tile([1,-1,-1],K+1); return M
def mirY(Y):
    M=Y.copy(); M[:,:55]=mir(Y[:,:55]); M[:,55:]*=np.array([1,-1,-1,1,-1,1,-1]); return M
def inp(X):     # raw -> net input (also done in C)
    b=X[:,57:59]; l=b-.2*X[:,51:53]; r=b-.2*X[:,53:55]; dd=np.linalg.norm(b,axis=1,keepdims=True); near=np.clip(1.6-dd,0,1)
    g=lambda u: np.clip(u,-.6,.6)/.2
    return np.concatenate([np.clip(X[:,:57],-4,4),g(l)*near,g(r)*near,g(b)*near,near,X[:,59:61]/.5*near,X[:,61:]],1).astype(np.float32)
