import sys,glob,numpy as np
for f in sorted(glob.glob('/tmp/l3/w/'+sys.argv[1]+'/tab_*')):
    h=open(f).readline().split(); d=np.genfromtxt(f,skip_header=1,invalid_raise=False); c={k:i for i,k in enumerate(h)}
    for r in np.unique(d[:,0]):
        q=d[d[:,0]==r]; print(f[-4:],int(r),' '.join('%.1f'%v for v in q[::4,c['aim_d']]),'| ch',' '.join('%.0f'%(v*10) for v in q[::4,c['charge']]))
