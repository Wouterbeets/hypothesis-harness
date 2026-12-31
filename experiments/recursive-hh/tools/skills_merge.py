"""Add up what several robots learned about their skills (BOX/skills.bin) into one file a level starts from.  skills_merge.py OUT WEIGHT IN..."""
import sys, numpy as np
F=13; rec=np.dtype([('n','S64'),('A','f8',(F,F)),('b','f8',(4,F))]); out,w=sys.argv[1],float(sys.argv[2]); S={}
for p in sys.argv[3:]:
    for r in np.fromfile(p,rec):
        a=S.setdefault(r['n'],[np.zeros((F,F)),np.zeros((4,F))]); a[0]+=r['A']; a[1]+=r['b']
o=np.zeros(len(S),rec)
for i,(n,(A,b)) in enumerate(S.items()): o[i]=(n,A*w,b*w)
o.tofile(out)
f=lambda c,pd,bd,ad:np.array([1,c,pd,bd,ad,c*pd,c*c,pd<.6,max(0,.15-c)*5,1/(.5+bd),c if pd<.6 else 0,max(0,1.5-ad),1/(.5+bd) if ad<1 else 0])
for n,(A,b) in S.items():
    th=np.linalg.solve(A+np.eye(F),b.T); print(n.decode(),'samples',int(A[0,0]))
    for s in((.9,2,.6,3),(.5,2,.6,3),(.2,2,.6,3),(.2,.3,2,3),(.2,.8,2,3),(.2,4,.6,3),(.08,2,.6,3),(1,.2,1.8,.6),(1,.2,3,3)): print('   charge %.2f pad %.1f ball %.1f hole %.1f -> metres %+.2f battery %+.2f holes %+.2f nearer %+.2f'%(*s,*(f(*s)@th)))
