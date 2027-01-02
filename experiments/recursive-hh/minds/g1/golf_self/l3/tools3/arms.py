import sys,glob,numpy as np
e='/tmp/l3/w/'+sys.argv[1]; names=[l.split()[0] for l in open(e+'/arms.txt') if l.strip() and l[0]!='#']
S={}
for f in sorted(glob.glob(e+'/tab_*')):
    h=open(f).readline().split(); d=np.genfromtxt(f,skip_header=1,invalid_raise=False); c={k:i for i,k in enumerate(h)}
    for r in np.unique(d[:,0]):
        q=d[d[:,0]==r]; a=int(q[-1,c['arm']]); T=(q[-1,1]-q[0,1])/60
        if T<5: continue
        S.setdefault(a,[]).append([(q[-1,c['pts']]-q[0,c['pts']]-(q[-1,c['falls']]-q[0,c['falls']]))/T,(q[-1,c['reached']]-q[0,c['reached']])/T,(q[-1,c['empties']]-q[0,c['empties']])/T,q[-1,c['falls']]/T,np.mean(q[:,c['charge']]),np.mean(q[:,c['pad_d']]<.6)])
print('arm lives points +- | holes empties falls charge atpad')
for a in sorted(S):
    z=np.array(S[a]); print('%-10s %3d %6.2f +- %.2f | '%(names[a],len(z),z[:,0].mean(),z[:,0].std(ddof=1)/len(z)**.5 if len(z)>1 else 0),' '.join('%.3f'%v for v in z[:,1:].mean(0)))
