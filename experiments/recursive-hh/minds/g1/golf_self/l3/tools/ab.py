import sys,numpy as np
from an import *
E=load(sys.argv[1]);na=int(max(e[:,4].max() for e in E))+1;P=[[] for _ in range(na)]
for e in E:
    d,mv,_=pts(e);f=e[:-1,4];i=0
    while i<len(d):
        j=i
        while j<len(d) and f[j]==f[i] and j-i<12:j+=1
        if j-i>=6: P[int(f[i])].append((d[i+1:j].sum()+0,(j-i-1)*5.12/60,mv[i+1:j].sum()))
        i=j
for a in range(na):
    p=np.array(P[a]);m=p[:,0].sum()/p[:,1].sum();r=p[:,0]-m*p[:,1];se=np.sqrt((r**2).sum())/p[:,1].sum()
    print('arm',a,'minutes %.0f pts/min %.2f +- %.2f holes %.2f'%(p[:,1].sum(),m,se,p[:,2].sum()/p[:,1].sum()))
