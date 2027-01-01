import sys,glob,numpy as np
# cols t chg need end F0..8(4-12) bx by hx hy(13-16) ball_d aim behind aside pad_d charge holes ball_v vel_x down (17-26)
def load(pat):
    eps=[]
    for fn in sorted(glob.glob('/tmp/l3/w2/logs/'+pat)):
        cur=[]
        for l in open(fn):
            try:r=list(map(float,l.split()))
            except:continue
            if len(r)!=27: continue
            if cur and r[0]<cur[-1][0]-.1: eps.append(np.array(cur));cur=[]
            cur.append(r)
        if cur: eps.append(np.array(cur))
    return [e for e in eps if len(e)>20]
def pts(e):
    a,b=e[:-1],e[1:]; d=a[:,18]-b[:,18]
    mv=np.hypot(a[:,15]-b[:,15],a[:,16]-b[:,16])>.1   # hole changed
    new0=np.hypot(b[:,15]-a[:,15],b[:,16]-a[:,16])
    d=np.where(mv,a[:,18]-.4+new0-b[:,18],d)
    jump=np.hypot(a[:,13]-b[:,13],a[:,14]-b[:,14]); edge=(np.abs(b[:,13:15]).max(1)<2.6)&(np.abs(a[:,13:15]).max(1)>3.8)&(jump>1.5)
    d[edge]=0
    return d,mv,edge
if __name__=='__main__':
    E=load(sys.argv[1]); R=[];tot=0;mins=0;ed=0;ho=0
    X=[];Y=[]
    tb={k:[0,0.] for k in('charge','far','wrong','aside','ready')}
    bouts=[]
    for e in E:
        d,mv,edge=pts(e);tot+=d.sum();mins+=(e[-1,0]-e[0,0])/60;ed+=edge.sum();ho+=mv.sum()
        for i in range(len(d)):
            r=e[i];k='charge' if r[1] else 'far' if r[17]>1.2 else 'wrong' if r[19]<.05 else 'aside' if abs(r[20])>.3 else 'ready'
            tb[k][0]+=1;tb[k][1]+=d[i]
        i=0
        while i<len(e):
            if e[i,1]:
                j=i
                while j<len(e) and e[j,1]:j+=1
                if j<len(e):bouts.append((e[j,0]-e[i,0],e[i,21],e[i,22],e[i:j+1,22].min(),e[j,22],e[i-1,3] if i else .93, e[i-1,2]))
                i=j
            else:i+=1
        n=3
        for i in range(0,len(e)-n-1):
            if (e[i:i+n,4:13]==e[i,4:13]).all() and (i==0 or (e[i-1,4:13]!=e[i,4:13]).any()) and not e[i:i+n,1].any():
                f=e[i,4:13]; s=e[i]
                X.append([1,f[0]==1,f[0]==2,f[1],f[2]==1,f[2]==2,f[3],f[4],f[5],f[7],f[8],f[6], min(s[17],3),s[19],abs(s[20]),s[18],s[22]]);Y.append(d[i:i+n+1].sum()*60/(5.12*(n)))
    print('robots',len(E),'min %.0f'%mins,'pts/min est %.2f'%(tot/mins),'holes/min %.2f'%(ho/mins),'outs/min %.3f'%(ed/mins))
    N=sum(v[0] for v in tb.values())
    for k,v in tb.items():print('  %-7s %.2f of ticks, %.2f m/min in it'%(k,v[0]/N,v[1]/max(v[0],1)*60/5.12))
    b=np.array(bouts)
    if len(b):
        print('bouts/min %.2f'%(len(b)/mins),'secs %.1f pad_d %.2f c0 %.2f cmin %.2f c1 %.2f'%tuple(b.mean(0)[:5]),'low',np.sort(b[:,3])[:5])
        for z in(.75,.93):
            m=abs(b[:,5]-z)<.01
            if m.any():print('  end',z,'n',m.sum(),'secs %.1f pad_d %.2f c0 %.2f cmin %.2f c1 %.2f'%tuple(b[m].mean(0)[:5]))
    X=np.array(X,float);Y=np.array(Y);nm='1 ball0 ball2 behind.5 wb.3 wb3 aim3 nofar haste k2.5 holes10 PASS d behind aside aim charge'.split()
    keep=[i for i in range(X.shape[1]) if i==0 or X[:,i].std()>0]; X=X[:,keep]
    C=np.linalg.pinv(X.T@X);B=C@X.T@Y;r=Y-X@B;se=np.sqrt(np.diag(C)*r.var())
    print('blocks',len(Y),'mean %.2f sd %.2f'%(Y.mean(),Y.std()))
    for k,i in enumerate(keep):print('  %-9s %+.2f +- %.2f'%(nm[i],B[k],se[k]))
