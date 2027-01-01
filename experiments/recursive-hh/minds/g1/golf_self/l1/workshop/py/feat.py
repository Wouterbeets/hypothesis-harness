import numpy as np, glob, sys
W=142; NX=114
# x layout
def idx():
    t=["height","lean_x","lean_y","com_x","com_y","vel_x","vel_y","vel_z","spin_x","spin_y","spin_z","step_x","step_y","load_l","load_r","cop_x","cop_y","goal_x","goal_y","goal_yaw","down","pace"]
    d={n:i for i,n in enumerate(t)}
    d['q']=22; d['dq']=37; d['fz']=52; d['fv']=54; d['ff']=58; d['last']=66; d['ps']=81; d['aux']=91
    a=["ball_d","ball_vx","ball_vy","aim_x","aim_y","aim_d","behind","aside","pad_x","pad_y","pad_d","charge","holes","lx","ly","rx","ry","ball_z","hole_x","hole_y","stride","ball_v","lately"]
    for i,n in enumerate(a): d[n]=91+i
    return d
D=idx()
def load(pats):
    L=[]
    for p in pats:
        for f in sorted(glob.glob(p)):
            z=np.fromfile(f,dtype=np.float32); z=z[:len(z)//W*W].reshape(-1,W); L.append(z)
    return L
# body state (NB numbers), all in yaw frame
def split(z):
    t=z[:,0].astype(np.float64); x=z[:,1:1+NX]; q=z[:,1+NX:1+NX+7]; b=z[:,122:125]; v=z[:,125:131]; bv=z[:,131:137]; cmd=z[:,137:140]; mp=z[:,140:142]
    yaw=np.arctan2(2*(q[:,3]*q[:,6]+q[:,4]*q[:,5]),1-2*(q[:,5]**2+q[:,6]**2))
    c,s=np.cos(yaw),np.sin(yaw); rx=b[:,0]-q[:,0]; ry=b[:,1]-q[:,1]
    rel=np.stack([c*rx+s*ry,-s*rx+c*ry],1); bvr=np.stack([c*bv[:,0]+s*bv[:,1],-s*bv[:,0]+c*bv[:,1]],1)
    body=np.concatenate([x[:,[0,1,2,3,4,5,6,7,8,9,10,11,12,13,14]],x[:,22:37],x[:,37:52],x[:,52:58]],1)   # 51
    return dict(t=t,x=x,pos=q[:,:2].astype(np.float64),yaw=yaw.astype(np.float64),b=b[:,:2].astype(np.float64),bvw=bv[:,:2],rel=rel,bv=bvr,body=body,cmd=cmd,mp=mp,ph=np.stack([np.sin(2*np.pi*t/.8),np.cos(2*np.pi*t/.8)],1).astype(np.float32),charge=x[:,D['charge']],aim_d=x[:,D['aim_d']])
# mirror of body: signs and swaps
JS=np.array([1,-1,-1,1,1,-1])
def mirror_body(B):
    M=np.empty_like(B); sg=np.array([1,1,-1,1,-1,1,-1,1,-1,1,-1,-1,1]); M[:,:13]=B[:,:13]*sg; M[:,13]=B[:,14]; M[:,14]=B[:,13]
    for o in (15,30):
        M[:,o:o+6]=B[:,o+6:o+12]*JS; M[:,o+6:o+12]=B[:,o:o+6]*JS; M[:,o+12:o+15]=B[:,o+12:o+15]*np.array([-1,-1,1])
    M[:,45]=B[:,46]; M[:,46]=B[:,45]; M[:,47:49]=B[:,49:51]*[1,-1]; M[:,49:51]=B[:,47:49]*[1,-1]
    return M
NB=51
