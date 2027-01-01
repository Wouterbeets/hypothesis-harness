import sys; sys.path.insert(0,'/tmp/l1/py'); from val import *
fs=sorted(glob.glob(sys.argv[1])); T=np.zeros(6); K=[];tot=0;holes=0;prog=0;ch=[];W=[]
for f in fs:
    F,r,dt,h,z=rows(f); d=split(z); dist=np.linalg.norm(d['rel'],axis=1); m=d['mp'][:,0]; bv=np.linalg.norm(d['bvw'],axis=1); n=len(z); tot+=n*.08/60; holes+=h.sum(); prog+=r.sum()
    T+=[ (m==1).sum(), ((m==0)&(dist>1.2)).sum(), ((m==0)&(dist<=1.2)&(z[:,1+D['behind']]<.15)).sum(), ((m==0)&(dist<=1.2)&(z[:,1+D['behind']]>=.15)).sum(),0,n]
    dv=np.linalg.norm(np.diff(d['bvw'],axis=0),axis=1); i=0
    while i<n-30:
        if dv[i]>.1:
            j=i+8     # a kick and its follow-ups within 0.6 s
            a=z[j]; b=z[i]; hx=np.array([0,0]); x=z[j,1:]; v=d['bv'][j]; aim=x[[D['aim_x'],D['aim_y']]]; sp=np.hypot(*v); ang=np.arctan2(aim[0]*v[1]-aim[1]*v[0],aim@v); K.append((m[i],sp,ang,x[D['aim_d']],dist[i], np.linalg.norm(d['bvw'][i]), x[D['charge']])); i=j+4
        i+=1
K=np.array(K); print('%.0f min, holes/min %.2f, points/min %.2f'%(tot,holes/tot,prog/tot)); print('share of time: pad %.2f, far from ball %.2f, near but beside/before %.2f, near behind %.2f'%tuple(T[:4]/T[5]))
k=K[K[:,0]==0]; print('kicks/min %.1f per hole %.1f; while going to the pad %.1f/min'%(len(k)/tot,len(k)/holes,(K[:,0]==1).sum()/tot)); print('speed after quantiles',np.quantile(k[:,1],[.1,.25,.5,.75,.9]).round(2)); print('angle |.| quantiles',np.quantile(np.abs(k[:,2]),[.25,.5,.75,.9]).round(2), 'share |ang|<atan(.4/d): %.2f'%np.mean(np.abs(k[:,2])<np.arctan(.4/k[:,3])))
roll=k[:,1]**2/.34; print('roll length/dist median %.2f'%np.median(roll/k[:,3]), 'would sink: %.2f'%np.mean((np.abs(k[:,2])<np.arctan(.4/k[:,3]))&(roll>k[:,3]-.4)))
