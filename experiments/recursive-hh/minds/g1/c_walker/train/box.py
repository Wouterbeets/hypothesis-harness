import numpy as np,sys
B=np.fromfile(sys.argv[1]).reshape(-1,128);a=int(sys.argv[2]) if len(sys.argv)>2 else 150;st=int(sys.argv[3]) if len(sys.argv)>3 else 5
t=B[:,0];q=B[:,2:24];v=B[:,24:45];act=B[:,45:60];me=B[:,60:75]
h=B[:,75:90];o=B[:,90:105];V=B[:,105:115];g=B[:,115:118]
print('stood_in',B[0,1],B[-1,1],'rows',len(B))
n=['lhp','lhr','lhy','lk','lap','lar','rhp','rhr','rhy','rk','rap','rar','wy','wr','wp']
for i in range(max(0,len(B)-a),len(B),st):
    R=1-2*(q[i,4]**2+q[i,5]**2)
    w=' '.join(f'{n[j]}*{h[i,j]:.2f}{o[i,j]:+.2f}' for j in range(15) if h[i,j]!=1 or o[i,j]!=0)
    print(f't{t[i]:.3f} z{q[i,2]:.2f} up{R:.2f} v{v[i,0]:+.2f}{v[i,1]:+.2f} |dq|{abs(v[i,6:]).max():.1f} sat{(abs(act[i])>.99).sum()} V{np.round(V[i],2)} goal{np.round(g[i],2)} wire:{w}')
