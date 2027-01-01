import numpy as np,sys,mujoco
B=np.fromfile(sys.argv[1]).reshape(-1,128);a=int(sys.argv[2]);st=int(sys.argv[3])
M=mujoco.MjModel.from_xml_path(sys.argv[4] if len(sys.argv)>4 else '/tmp/mind0/rh/assets/g1_feet.xml');d=mujoco.MjData(M)
F=[mujoco.mj_name2id(M,1,x) for x in('left_ankle_roll_link','right_ankle_roll_link')]
np.set_printoptions(precision=2,suppress=True,linewidth=260)
print('com,feet in heading frame; load; actions')
for i in range(max(0,len(B)-a),len(B),st):
    d.qpos[:22]=B[i,2:24];d.qvel[:21]=B[i,24:45];d.ctrl[:]=0;mujoco.mj_forward(M,d);mujoco.mj_subtreeVel(M,d)
    R=d.xmat[1];yaw=np.arctan2(R[3],R[0]);c,s=np.cos(yaw),np.sin(yaw);Q=np.array([[c,s],[-s,c]]);com=d.subtree_com[1]
    f=[];z=[]
    for k in F: p=d.xpos[k]+.035*d.xmat[k].reshape(3,3)[:,0];f.append(Q@(p[:2]-com[:2]));z.append(p[2])
    con=[any(F[k] in (M.geom_bodyid[d.contact[j].geom[0]],M.geom_bodyid[d.contact[j].geom[1]]) and d.contact[j].dist<0 for j in range(d.ncon)) for k in(0,1)]
    print('%.2f'%B[i,0],'L',f[0],'R',f[1],'z',np.array(z),con,'yaw%.2f'%yaw,'cv',Q@d.subtree_linvel[1][:2],'act',B[i,45:60],'V',B[i,105],B[i,107])
