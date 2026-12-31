# LIP balance, action = CoP offset from K random proposals + ones around; greedy one-step 2ms
import numpy as np
rng=np.random.default_rng(0)
g,h=9.81,0.7; w=np.sqrt(g/h); dt=.002; n=int(6/dt); U=.10; N=300
def ric(A,B,Q,R):
    P=Q.copy()
    for _ in range(200000):
        K=np.linalg.solve(R+B.T@P@B,B.T@P@A); Pn=Q+A.T@P@(A-B@K); Pn=(Pn+Pn.T)/2
        if np.abs(Pn-P).max()<1e-12*np.abs(Pn).max(): break
        P=Pn
    return P,K
import math
c,s=math.cosh(w*dt),math.sinh(w*dt)
A=np.array([[c,s/w],[w*s,c]]);B=np.array([[1-c],[-w*s]])
P,K=ric(A,B,np.diag([1.,0.1])*dt,np.array([[1.]])*dt)
R=dt
def V(x,kind):
    if kind=='pos': return x[...,0]**2
    if kind=='dcm': return (x[...,0]+x[...,1]/w)**2
    return np.einsum('...i,ij,...j',x,P,x)
def run(kind,noise,mode,v0,k=1,F=5):
    # noise: std m/s of velocity forecast. mode: indep per proposal | shared | gradient avg of F judges
    x=np.zeros((N,2)); x[:,1]=v0; alive=np.ones(N,bool); ch=0;last=np.zeros(N)
    props=np.linspace(-U,U,F)
    ck,sk=math.cosh(w*dt*k),math.sinh(w*dt*k)
    Ak=np.array([[ck,sk/w],[w*sk,ck]]);Bk=np.array([1-ck,-w*sk])
    for t in range(n):
        pr=(x@Ak.T)[:,None,:]+props[None,:,None]*Bk
        e=rng.normal(0,noise,(N,F)) if mode=='indep' else np.repeat(rng.normal(0,noise,(N,1)),F,1)
        pr=pr.copy(); pr[...,1]+=e; pr[...,0]+=e*dt/2
        J=V(pr,kind)+(R*k*props**2 if kind=='lqr' else 0)
        u=props[J.argmin(1)]
        if t: ch+=np.abs(u-last).mean()
        last=u
        x=x@A.T+u[:,None]*B[:,0]
        x=np.clip(x,-5,5)
        alive&=np.abs(x[:,0])<.25
    return alive.mean(),ch/n/(2*U),np.sqrt((x[alive,0]**2).mean()) if alive.any() else np.nan

print('dv spread over full action range, one tick: %.4f m/s; position spread %.2e m'%(2*U*w*s,2*U*(c-1)))
print('v0=.25 (limit %.3f)'%(U*w))
for kind in('pos','dcm','lqr'):
  for noise,mode,k in((0,'indep',1),(.001,'indep',1),(.003,'indep',1),(.01,'indep',1),(.01,'shared',1),(.05,'shared',1),(.01,'indep',8),(.01,'indep',32)):
    print(kind,noise,mode,'hold',k,'survive %.2f chatter %.2f rmsx_end %.3f'%run(kind,noise,mode,.25,k))
# identifiability: running gait-like feedback u=-Kx, tiny dither d; score one-tick velocity error of models with wrong B sign
print('--- trust test: judge models: right B with 3mm/s bias, versus flipped B unbiased')
for d in (0,.01,.03):
  x=np.array([.0,.1]);e1=[];e2=[];num=den=0
  r=np.random.default_rng(1)
  for t in range(2000):
    fb=float(-(K@x)[0]); dd=d*r.choice([-1,1]); u=float(np.clip(fb+dd,-U,U)); nx=A@x+B[:,0]*u
    f0=(A@x)[1]; meas=nx[1]+r.normal(0,.002)
    e1.append(meas-(f0+B[1,0]*u+.003)); e2.append(meas-(f0-B[1,0]*u))
    # slope of residual (vs drift+nominal feedback) on dither
    num+=dd*(meas-(f0+B[1,0]*fb)); den+=dd*dd; x=nx
  print('dither',d,'rmse rightB+bias %.5f flippedB %.5f'%(np.sqrt(np.mean(np.square(e1))),np.sqrt(np.mean(np.square(e2)))),'B est/true',(num/den/B[1,0] if den else None))
