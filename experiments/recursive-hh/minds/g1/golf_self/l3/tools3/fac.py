import sys,glob,numpy as np
Y=[];X=[];F=[l.split()[0] for l in open(sys.argv[2]) if l.strip()]
for E in sys.argv[1].split(','):
  e='/tmp/l3/w/'+E; names=[l.split()[0] for l in open(e+'/arms.txt') if l.strip() and l[0]!='#']
  for f in sorted(glob.glob(e+'/tab_*')):
    h=open(f).readline().split(); d=np.genfromtxt(f,skip_header=1,invalid_raise=False); c={k:i for i,k in enumerate(h)}
    for r in np.unique(d[:,0]):
        q=d[d[:,0]==r]; a=int(q[-1,c['arm']]); T=(q[-1,1]-q[0,1])/60
        if T<5: continue
        Y.append((q[-1,c['pts']]-q[0,c['pts']]-(q[-1,c['falls']]-q[0,c['falls']]))/T); X.append([1]+[int(v)-.5 for v in names[a]])
X=np.array(X);Y=np.array(Y);A=X.T@X+np.diag([0]+[.01]*len(F));b=np.linalg.solve(A,X.T@Y);s=(Y-X@b).var()*len(Y)/max(1,len(Y)-X.shape[1]);C=np.linalg.inv(A)*s
print(len(Y),'lives mean %.2f resid sd %.2f'%(Y.mean(),s**.5))
for n,v,k in zip(F,b[1:],np.diag(C)[1:]**.5): print('%-8s %+.2f +- %.2f'%(n,v,k))
