from ld import *
def an(P,name):  # list of arrays x y yaw bx by vx vy hx hy
    ks=[];T=0;out=[]
    for a in P:
        T+=len(a)*.64/60
        bv=np.hypot(a[:,5],a[:,6]);k=np.where((bv[1:]>bv[:-1]*.8+.12))[0]+1
        for i in k:
            if i<2 or i+6>=len(a):continue
            h=a[i-1,7:9]-a[i-1,3:5];
            if np.hypot(*(a[i,7:9]-a[i-1,7:9]))>.05: continue
            d=np.angle((a[i,5]+1j*a[i,6])/(h[0]+1j*h[1]))
            me=a[i-1,:2]-a[i-1,3:5];hd=np.hypot(*h);beh=-(me@h)/hd
            ks.append((d,bv[i],beh,(me[0]*h[1]-me[1]*h[0])/hd,bv[i-1],np.hypot(*(a[min(i+2,len(a)-1),5:7]-a[i,5:7]))))
    K=np.array(ks);p=K[:,2]>.1
    print(name,'kicks/min %.1f from behind %.1f'%(len(K)/T,p.sum()/T),'abs ang pct behind',np.percentile(abs(K[p,0]),[25,50,75,90]).round(2),'speed',np.percentile(K[p,1],[10,50,90]).round(2),'| not behind v',K[~p,1].mean().round(2))
    print('   v-cos mean behind %.3f  all gain rate %.3f'%((K[p,1]*np.cos(K[p,0])).mean(),(K[:,1]**2*np.cos(K[:,0])).sum()/T))
def real(pat):
    o=[]
    for a in load(pat):
        g=lambda k:a[:,I[k]]
        yaw=2*np.arctan2(g('q3'),g('q0'));c,s=np.cos(yaw),np.sin(yaw);hx,hy=g('hole_x')*.4,g('hole_y')*.4
        o.append(np.c_[g('qx'),g('qy'),yaw,g('bx'),g('by'),g('bvx'),g('bvy'),g('bx')+c*hx-s*hy,g('by')+s*hx+c*hy])
    return o
def surr(f):
    a=np.fromfile(f,'f4').reshape(-1,10);j=np.where(np.diff(a[:,9])<-8)[0]
    return [a[i:i+937] for i in range(0,len(a)-936,938)]
if __name__=='__main__':
    an(real('logs/x[12]*'),'real');an(surr('logs/s.bin'),'sur')
