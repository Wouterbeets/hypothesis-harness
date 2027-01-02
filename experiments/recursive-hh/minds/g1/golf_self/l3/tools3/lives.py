import sys,glob,numpy as np
e='/tmp/l3/w/'+sys.argv[1]; names=[l.strip()[:70] for l in open(e+'/arms.txt') if l.strip() and l[0]!='#']
for f in sorted(glob.glob(e+'/tab_*')):
    h=open(f).readline().split(); d=np.genfromtxt(f,skip_header=1,invalid_raise=False); c={k:i for i,k in enumerate(h)}
    for r in np.unique(d[:,0]):
        q=d[d[:,0]==r]; p=q[:,c['pts']]; n=len(q)//5
        print(f[-4:],int(r),'%5.2f'%(p[-1]/q[-1,1]*60),[ '%.0f'%((p[min(len(q)-1,(i+1)*n)]-p[i*n])*60/(n*5.12)) for i in range(5)],'emp',int(q[-1,c['empties']]),'outs',int(q[-1,c['outs']]),names[0 if len(names)==1 else int(q[-1,c["arm"]])])
