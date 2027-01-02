import sys,glob,numpy as np
e='/tmp/l3/w/'+sys.argv[1]; names=[l.split()[0] for l in open(e+'/arms.txt') if l.strip() and l[0]!='#']
only=sys.argv[2].split(',') if len(sys.argv)>2 else names
R=[]
for f in sorted(glob.glob(e+'/tab_*')):
    h=open(f).readline().split(); d=np.genfromtxt(f,skip_header=1,invalid_raise=False); c={k:i for i,k in enumerate(h)}
    for r in np.unique(d[:,0]):
        q=d[d[:,0]==r]
        if names[int(q[-1,c['arm']])] not in only: continue
        for a,b in zip(q[:-1],q[1:]):
            g=lambda k:a[c[k]]; 
            s='charging' if g('pad_d')<.6 and b[c['charge']]>g('charge') else 'topad' if g('w.pad_d')>5 else 'far' if g('ball_d')>1.2 else 'wrong' if g('behind')<0 else 'aside' if abs(g('aside'))>.25 else 'ready'
            R.append((s,b[c['pts']]-a[c['pts']],g('ball_d'),b[c['outs']]-a[c['outs']],g('aim_d'),np.hypot(b[c['vel_x']],b[c['vel_y']])*.3))
n=len(R); print('ticks',n,'outs/min',sum(r[3] for r in R)/n*60/5.12)
for s in ['charging','topad','far','wrong','aside','ready']:
    z=[r for r in R if r[0]==s]
    if z: print('%-9s %4.1f%% of time, %6.2f points/min while there'%(s,100*len(z)/n,np.mean([r[1] for r in z])*60/5.12),'ball_d %.2f aim_d %.2f speed %.2f'%(np.mean([r[2] for r in z]),np.mean([r[4] for r in z]),np.mean([r[5] for r in z])))
