import sys; sys.path.insert(0,'/tmp/hum_test')
from g1 import *
def roll(a):
    th,v,tp=a   # th: x vel gain, y vel gain, x lean gain, y lean gain, action residual gains: vel->ankle/hip pitch, vel->hip roll ; window
    d=mujoco.MjData(m); d.qpos[7:]=q0; p=Pol(); a=np.zeros(12); tgt=q0.copy(); cmd=np.array([.5,0,0.]); kp_=int(tp/.002); N=int((tp+4)/.002)
    for k in range(1,N+1):
        d.ctrl[:]=(tgt-d.qpos[7:])*kp-d.qvel[6:]*kd; mujoco.mj_step(m,d)
        if k==kp_: d.qvel[:2]+=v
        if k%10==0:
            q=d.qpos[3:7]; g=np.array([2*(-q[3]*q[1]+q[0]*q[2]),-2*(q[3]*q[2]+q[0]*q[1]),1-2*(q[0]**2+q[3]**2)]); c=cmd.copy(); res=np.zeros(12)
            if k>=kp_:
                R=np.zeros(9); mujoco.mju_quat2Mat(R,q); e=(R.reshape(3,3).T@d.qvel[:3])[:2]-cmd[:2]; f=np.exp(-(k-kp_)*.002/max(.05,.5+.3*th[6]))
                c[:2]=np.clip(cmd[:2]+f*.5*(th[:2]*e+th[2:4]*g[:2]*3),-1.5,1.5)
                res[[4,10]]=f*.2*th[4]*e[0]; res[[1,7]]=f*.2*th[5]*e[1]
            ph=(k*.002%.8)/.8*2*np.pi
            a=p(np.concatenate([d.qvel[3:6]*.25,g,c*[2,2,.25],d.qpos[7:]-q0,d.qvel[6:]*.05,a,[np.sin(ph),np.cos(ph)]])); tgt=a*.25+q0+res
        if d.qpos[2]<.5 or d.qpos[3]**2+d.qpos[6]**2<.75: return (k-kp_)/(N-kp_)*.5
    return 1.
def tasks(rng,n): 
    A=rng.uniform(0,2*np.pi,n); V=rng.uniform(1.25,2.25,n); return [((V[i]*np.cos(A[i]),V[i]*np.sin(A[i])),rng.uniform(3,3.8)) for i in range(n)]
if __name__=='__main__':
    rng=np.random.default_rng(1); test=tasks(np.random.default_rng(999),400); mu=np.zeros(7); sd=np.ones(7)*.6; t0=time.time(); steps=0
    with Pool(4) as P:
        ev=lambda th,T:np.array(P.map(roll,[(th,*t) for t in T],chunksize=4))
        b=ev(np.zeros(7),test); print('test base',(b==1).mean(),'eval s',time.time()-t0,flush=True); gen=0
        while time.time()-t0<430:
            T=tasks(rng,40); C=mu+sd*rng.standard_normal((12,7)); C[0]=mu
            r=np.array(P.map(roll,[(c,*t) for c in C for t in T],chunksize=8)).reshape(12,40).mean(1); el=C[np.argsort(-r)[:4]]
            mu=.5*mu+.5*el.mean(0); sd=np.maximum(.7*sd+.3*el.std(0),.08); gen+=1; print(gen,round(time.time()-t0),'best %.3f mean-cand %.3f'%(r.max(),r[0]),mu.round(2),flush=True)
        e=ev(mu,test); print('test ES',(e==1).mean(),'fixed',((e==1)&(b<1)).sum(),'regressed',((e<1)&(b==1)).sum())
