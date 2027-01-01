import sys; sys.path.insert(0,'/tmp/l1/py'); from dyn2 import *; import ctypes as C
L=C.CDLL('/tmp/l1/pl/lib.so'); P=lambda a: a.ctypes.data_as(C.c_void_p)
def flat(sd,names=('a','b','c')): return np.concatenate([np.concatenate([sd[n+'.weight'].T.contiguous().numpy().ravel(),sd[n+'.bias'].numpy()]) for n in names]).astype(np.float32)
if __name__=='__main__':
    sd,ys=torch.load(sys.argv[1],weights_only=False); w=flat(sd); ys=np.append(ys,[1,1]).astype(np.float32); f=sorted(glob.glob(sys.argv[2]))[0]; z=load([f])[0].copy(); n=len(z); F=np.zeros((n,84),np.float32); print('inputs',L.dyn_feats(P(z),n,P(F)))
    x,y,fe,ok,_,d=one(z); G=inp(x); print('max diff',np.abs(G-F[1:n-K]).max(0).round(3).max())
    for H in (1,2,3,4):
        E=[];B=[];E0=[]
        for i in range(5,n-40,7):
            if z[i+5*H,0]-z[i-1,0]>.08*5*H+.3: continue
            o=np.zeros(5); L.chain(P(z),i,H,P(w),P(ys),P(o)); q=z[i+5*H]; E.append(np.hypot(o[0]-q[115],o[1]-q[116])); nb=np.hypot(o[3]-q[122],o[4]-q[123]); mv=np.hypot(z[i,122]-q[122],z[i,123]-q[123]); near=np.hypot(z[i,122]-z[i,115],z[i,123]-z[i,116])<.8
            if near and mv>.05: B.append((nb,mv))
        B=np.array(B); print(H,'pos err',np.sqrt(np.mean(np.square(E))).round(3),'ball err near',np.sqrt((B**2).mean(0)).round(3),np.median(B,0).round(3))
