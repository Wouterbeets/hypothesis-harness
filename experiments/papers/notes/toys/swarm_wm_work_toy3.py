# Trust from absolute error vs trust from action-contrast error. Models: accurate drift/wrong G  vs  biased drift/right G.
import numpy as np
exec(open('/tmp/swarm_wm_work/toy2.py').read().split('def run')[0])
def run(trust,seed,T=1500,probe=0.):
    r=np.random.default_rng(seed); x,v=0.,.8
    g=np.array([-1.,-.5,1.,.9,1.1]); b=np.array([.0005,.0005,.03,-.03,.03]) # m/s bias per tick
    E=np.ones(5)*1e-6; ok=n=0; G=g.copy(); pu=0; pd=None; up=None; W=np.zeros(5)
    for t in range(T):
        c=x+v/w
        p=1/(E+1e-9); p/=p.sum()
        ge=(p*g).sum()
        u=C[np.argmax(-2*c*(dt/w*C)*ge-(dt/w*C*ge)**2*8)]
        if probe and r.random()<probe: u=r.choice(C)
        nv=v+dt*(w*w*x+u)+.0005*r.standard_normal()
        pred=v+dt*(w*w*x+g*u)+b
        res=nv-pred
        if trust=='absolute': E=.98*E+.02*res**2
        else:  # differenced residual vs differenced action: constant bias cancels
            if up is not None and u!=up: E=.95*E+.05*(res-pd)**2/((u-up)*dt)**2
            pd=res; up=u
        if abs(c)>.02: n+=1; ok+=np.sign(u)==-np.sign(c)
        x,v=x+dt*v,nv
        if abs(x)>.35: return 0,ok/max(n,1)
    return 1,ok/max(n,1)
for tr in('absolute','contrast'):
  for pr in(0.,.1): print(tr,'probe',pr,np.mean([run(tr,s,probe=pr) for s in range(100)],0))
