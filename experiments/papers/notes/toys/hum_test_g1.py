import numpy as np, mujoco, time, sys
from multiprocessing import Pool
D='/tmp/hum_dl/'
def w(i,s): return np.frombuffer(open(f'{D}pt/policy_lstm_1/data/{i}','rb').read(),'<f4').reshape(s).astype(np.float64)
W2,b2,W4,b4=w(2,(32,64)),w(3,(32,)),w(4,(12,32)),w(5,(12,))
Wi,Wh,bi=w(6,(256,47)),w(7,(256,64)),w(8,(256,))+w(9,(256,))
sg=lambda x:1/(1+np.exp(-x))
class Pol:
    def __init__(s): s.h=np.zeros(64); s.c=np.zeros(64)
    def __call__(s,o):
        z=Wi@o+Wh@s.h+bi; i,f,g,q=sg(z[:64]),sg(z[64:128]),np.tanh(z[128:192]),sg(z[192:])
        s.c=f*s.c+i*g; s.h=q*np.tanh(s.c)
        a=W2@s.h+b2; a=np.where(a>0,a,np.expm1(np.minimum(a,0))); return W4@a+b4
q0=np.array([-.1,0,0,.3,-.2,0]*2); kp=np.tile([100,100,100,150,40,40],2)
kd=np.tile([2,2,2,4,2,2],2)
m=mujoco.MjModel.from_xml_path(D+'g1/scene.xml')
def run(cmd,dv,tpush,mode='policy',freeze=0.0,T=None,noise=0,seed=0):
    """dv: base velocity kick at tpush. freeze: seconds after the push during which target joint angles stay frozen (late response)."""
    d=mujoco.MjData(m); d.qpos[7:]=q0; p=Pol(); a=np.zeros(12); tgt=q0.copy(); cmd=np.array(cmd,float)
    n=int(((T or tpush+5))/.002); kp_=int(tpush/.002); rng=np.random.default_rng(seed)
    for k in range(1,n+1):
        d.ctrl[:]=(tgt-d.qpos[7:])*kp-d.qvel[6:]*kd
        mujoco.mj_step(m,d)
        if k==kp_: d.qvel[0]+=dv[0]; d.qvel[1]+=dv[1]
        if k%10==0:
            q=d.qpos[3:7]; g=np.array([2*(-q[3]*q[1]+q[0]*q[2]),-2*(q[3]*q[2]+q[0]*q[1]),1-2*(q[0]**2+q[3]**2)])
            ph=(k*.002%.8)/.8*2*np.pi
            o=np.concatenate([d.qvel[3:6]*.25,g,cmd*[2,2,.25],d.qpos[7:]-q0,d.qvel[6:]*.05,a,[np.sin(ph),np.cos(ph)]])
            an=p(o)
            frozen= kp_<=k<kp_+freeze/.002
            if mode=='policy' and not frozen: a=an; tgt=a*.25+q0
            if mode=='stand': a=np.zeros(12); tgt=q0
        if d.qpos[2]<.5 or d.qpos[3]**2+d.qpos[6]**2<.5*(1+.5): return k*.002-tpush   # fell (tilt>60deg or low)
    return np.inf
def j(a): return run(*a[0],**a[1])
if __name__=='__main__':
    t=time.time(); d=mujoco.MjData(m); d.qpos[7:]=q0
    for _ in range(5000): mujoco.mj_step(m,d)
    print('mj_step us (single thread, passive)',(time.time()-t)/5000*1e6,'nv',m.nv,'mass',m.body_mass.sum())
    p=Pol(); o=np.zeros(47); t=time.time(); [p(o) for _ in range(5000)]; print('policy numpy us',(time.time()-t)/5000*1e6)
    ph=[3+.1*i for i in range(8)]; dirs=[(np.cos(t),np.sin(t)) for t in np.arange(8)*np.pi/4]
    with Pool(4) as P:
        def rate(cmd,v,**k):
            r=P.map(j,[((cmd,(v*x,v*y),tp),k) for tp in ph for x,y in dirs]); return np.mean(np.isinf(r)),np.median([z for z in r if np.isfinite(z)] or [np.nan])
        print('no push: walk/zero cmd/passive stand', [run(c,(0,0),10,mode=mo,T=20) for c,mo in(((.5,0,0),'policy'),((0,0,0),'policy'),((0,0,0),'stand'))])
        for name,cmd in(('zero-cmd',(0,0,0)),('walk .5',(.5,0,0))):
            for v in(.25,.5,.75,1,1.25,1.5,2): print(name,'dv',v,'survive %.2f  median fall time %.2f'%rate(cmd,v))
        for v in(.5,.75,1): 
            for fz in(.02,.04,.08,.12,.16,.24,.32,.48): print('walk .5 dv',v,'late',fz,'survive %.2f'%rate((.5,0,0),v,freeze=fz)[0])
