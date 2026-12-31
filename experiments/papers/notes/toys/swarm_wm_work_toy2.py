# LIP: xdd=w2 x + u - disturbance; 5 candidate accelerations; 2 ms tick; 5 models.
import numpy as np
dt=.002; w=np.sqrt(9.81/.7); C=np.array([-6.,-3,0,3,6]); K=5
def run(mode,kind,seed,sig,push,T=1500):
    r=np.random.default_rng(seed); x,v=0.,push; g=1+.2*r.standard_normal(K); B=sig*r.standard_normal(K); BP=sig*r.standard_normal((K,K))
    ok=n=0; eff=0; worst=0
    for t in range(T):
        def e(shape):
            if kind=='white': return sig*r.standard_normal(shape)
            return (BP if len(shape)==2 else B)       # constant bias
        c=x+v/w; drift=(x+dt*v)+(v+dt*w*w*x)/w; act=dt/w*C
        if mode=='own':     s=-(drift+act*g+e((K,))/w)**2           # proposal i scored by model i
        if mode=='indep':   s=(-(drift+np.outer(g,act)+e((K,K))/w)**2).mean(0)
        if mode=='shared':  s=(-(drift+np.outer(g,act)+e((K,))[:,None]/w)**2).mean(0)
        if mode=='contrast':# measured state only for the slope; model supplies G only; damping penalty
            s=-2*c*act*g.mean()-(act*g.mean())**2*8
        u=C[np.argmax(s)]
        if abs(c)>.02: n+=1; ok+=(np.sign(u)==-np.sign(c))
        x,v=x+dt*v,v+dt*(w*w*x+u); eff+=u*u*dt; worst=max(worst,abs(x))
        if abs(x)>.35: return 0,ok/max(n,1),worst,eff
    return 1,ok/max(n,1),worst,eff
for kind in('white','bias'):
  for sig in(.01,.03,.06):
    for m in('own','indep','shared','contrast'):
        z=np.array([run(m,kind,s,sig,.8) for s in range(100)])
        print(kind,sig,m.ljust(8),'survive %.2f  right-direction %.2f  worst|x| %.3f'%tuple(z.mean(0)[:3]))
