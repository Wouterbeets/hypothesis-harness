# vm.py EXP LADDER : mean root V per arm (without `down`), and the mean of every channel the root names
import sys,glob,numpy as np
e='/tmp/l3/w/'+sys.argv[1]; names=[l.split()[0] for l in open(e+'/arms.txt') if l.strip() and l[0]!='#']
root=[(l.split()[1],float(l.split()[2]),float(l.split()[3])) for l in open('/tmp/gw/rh/ladders/golf_wishes/%s.cfg'%sys.argv[2]) if l.startswith('root') and ' down ' not in l]
S={}
for f in sorted(glob.glob(e+'/tab_*')):
    h=open(f).readline().split(); d=np.genfromtxt(f,skip_header=1,invalid_raise=False); c={k:i for i,k in enumerate(h)}
    for r in np.unique(d[:,0]):
        q=d[(d[:,0]==r)&(d[:,1]>40)]
        if len(q)<20: continue
        v=-sum(w*2*(np.sqrt(1+(q[:,c[k]]-g)**2)-1) for k,g,w in root); T=(q[-1,1]-q[0,1])/60
        S.setdefault(0 if len(names)==1 else int(q[-1,c['arm']]),[]).append([v.mean()]+[q[:,c[k]].mean() for k,_,_ in root]+[(q[-1,c[k]]-q[0,c[k]])/T for k in ('pts','empties','falls','outs')])
print('%-10s lives  V        '%'arm',' '.join(k for k,_,_ in root),'| pts empties falls outs')
for a in sorted(S):
    z=np.array(S[a]); print('%-10s %2d %7.2f +- %.2f  '%(names[a],len(z),z[:,0].mean(),z[:,0].std(ddof=1)/len(z)**.5 if len(z)>1 else 0),' '.join('%.2f'%v for v in z[:,1:].mean(0)))
