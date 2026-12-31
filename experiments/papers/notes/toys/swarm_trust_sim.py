# Toy: N experts; error_i(t)=scale-normalised |residual| ; before tau expert group A accurate, after tau group B (5%) accurate.
# Residuals have shared component (common-mode) and AR(1) rho. Metrics: ticks until chosen expert is a good one, wrong picks & switches in steady state.
import numpy as np, sys
N=200;T=1200;tau=600;R=200
def run(rho,ratio,shared,seed):
    g=np.random.default_rng(seed)
    e=np.zeros((T,N));x=g.normal(size=N);c=g.normal()
    k=np.sqrt(1-rho**2)
    for t in range(T):
        x=rho*x+k*g.normal(size=N);c=rho*c+k*g.normal()
        e[t]=np.sqrt(1-shared)*x+np.sqrt(shared)*c
    s=np.full((T,N),ratio);s[:tau,:20]=1;s[tau:,20:30]=1
    return .5*(e*s)**2
def pick(M,L):
    n=L.shape[1];ch=np.zeros(T,int)
    if M.startswith('ewma'):
        a=float(M[4:]);C=np.zeros(n)
        for t in range(T): C+=a*(L[t]-C);ch[t]=C.argmin()
    if M.startswith('hyst'):
        a,h=map(float,M[4:].split(','));C=np.zeros(n);c=0
        for t in range(T):
            C+=a*(L[t]-C);j=C.argmin()
            if C[j]*(1+h)<C[c]: c=j
            ch[t]=c
    if M.startswith('fs'):
        eta,al=map(float,M[2:].split(','));w=np.full(n,1/n)
        for t in range(T):
            w=w*np.exp(-eta*np.minimum(L[t],8));w/=w.sum();w=(1-al)*w+al/n;ch[t]=w.argmax()
    if M.startswith('anh'):
        d=float(M[3:]);Rg=np.zeros(n);C=np.zeros(n)
        for t in range(T):
            P=lambda r,c:np.exp(np.minimum(np.maximum(r,0)**2/(3*c),500))
            w=P(Rg+1,C+1)-P(Rg-1,C+1);w=w/w.sum() if w.sum()>0 else np.full(n,1/n)
            l=np.minimum(L[t],8)/8;r=w@l-l;Rg=d*Rg+r;C=d*C+abs(r);ch[t]=Rg.argmax()
    if M.startswith('cus'):
        # per-expert reset: EWMA slow + CUSUM alarm of incumbent -> flush all to fast window
        a,h=map(float,M[3:].split(','));C=np.zeros(n);S=0;c=0;fast=0
        for t in range(T):
            S=max(0,S+min(L[t,c],8)-1.0)
            if S>h: fast=5;S=0;C=L[max(0,t-2):t+1].mean(0)
            b=.3 if fast else a;fast=max(0,fast-1)
            C+=b*(L[t]-C);j=C.argmin()
            if C[j]*1.5<C[c] or fast: c=j
            ch[t]=c
    return ch
Ms=['ewma0.5','ewma0.2','ewma0.05','hyst0.2,0.5','hyst0.05,0.5','fs0.5,0.001','fs1,0.001','anh1','anh0.95','cus0.05,6','cus0.05,12']
for rho,ratio,sh in [(0,3,0),(.8,3,0),(.8,3,.8),(0,10,0),(.8,10,0),(0,1.5,0)]:
    print('rho',rho,'ratio',ratio,'shared',sh)
    for M in Ms:
        D=[];W=[];S=[]
        for s in range(R//5):
            ch=pick(M,run(rho,ratio,sh,s))
            ok=(ch[tau:]>=20)&(ch[tau:]<30);D.append(ok.argmax() if ok.any() else 600)
            W.append((ch[200:tau]>=20).mean());S.append((np.diff(ch[200:tau])!=0).mean()*500)
        print(f'  {M:13s} delay med {np.median(D):5.0f} p95 {np.percentile(D,95):5.0f}  wrong {np.mean(W):.3f} switches/s {np.mean(S):.1f}')
