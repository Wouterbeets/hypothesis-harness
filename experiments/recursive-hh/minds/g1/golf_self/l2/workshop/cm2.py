from cmpk import *
import sys
R=real(sys.argv[1])
an(R,'real');S=surr('logs/s.bin');an(S,'sur')
def sp(P,n):
    v=np.concatenate([np.hypot(*np.diff(a[:,:2],axis=0).T)/.64 for a in P]);v=v[v<1.5];d=np.concatenate([np.hypot(*(a[:,:2]-a[:,3:5]).T) for a in P]);pd=np.concatenate([np.hypot(*a[:,:2].T) for a in P]);b=np.concatenate([np.hypot(a[:,5],a[:,6]) for a in P])
    w=np.concatenate([np.angle(np.exp(1j*np.diff(a[:,2])))/.64 for a in P])
    print(n,'robot speed %.3f pct'%v.mean(),np.percentile(v,[10,50,90]).round(2),'ball_d',np.percentile(d,[10,25,50,75,90]).round(2),'near pad %.2f'%(pd<.6).mean(),'ball moving %.2f'%(b>.1).mean(),'ball v %.2f'%b.mean(),'turn %.2f'%abs(w).mean())
sp(R,'real');sp(S,'sur ')
