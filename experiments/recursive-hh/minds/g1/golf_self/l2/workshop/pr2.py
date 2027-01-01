# exact films -> logs/q_NAME.npz : per robot list of state arrays
import mujoco,numpy as np,sys,os
M=mujoco.MjModel.from_xml_path('/tmp/gw/rh/assets/g1_ball.xml');D=mujoco.MjData(M);id=lambda n:mujoco.mj_name2id(M,mujoco.mjtObj.mjOBJ_BODY,n)
L,R_,P,T=id('left_ankle_roll_link'),id('right_ankle_roll_link'),id('pelvis'),id('torso_link')
def proc(f):
    z=np.fromfile(f,'f8');z=z[:len(z)//64*64].reshape(-1,64);n=len(z);F=np.zeros((n,18))
    for i in range(n):
        D.qpos[:]=z[i,:29];mujoco.mj_kinematics(M,D);mujoco.mj_comPos(M,D);c=D.subtree_com[1];R=D.xmat[P]
        r=[c[0],c[1],np.arctan2(R[3],R[0])]
        for b in(L,R_):m=D.xmat[b];p=D.xpos[b];r+=[p[0]+.035*m[0],p[1]+.035*m[3],p[2],np.arctan2(m[3],m[0])]
        r+=[c[2],D.xmat[T][6],D.xmat[T][7],m[6],0];F[i,:len(r)]=r
    # F: com xy yaw | L xyz yaw | R xyz yaw | comz leanx leany ; B: ball xyz, vel xy, hole xy, falls, charge ; W: cmd3 phase
    return np.c_[F[:,:14],z[:,22:25],z[:,29+21:29+23],z[:,56:60],z[:,60:64]].astype('f8')   # 14+3+2+4+4=27
for a in sys.argv[1:]:
    X=[proc('logs/f_%s.%d'%(a,k)) for k in range(4) if os.path.exists('logs/f_%s.%d'%(a,k))]
    np.savez('logs/q_%s.npz'%a,**{'r%d'%k:x for k,x in enumerate(X)});print(a,[len(x) for x in X])
    for k in range(4):
        if os.path.exists('logs/f_%s.%d'%(a,k)): os.remove('logs/f_%s.%d'%(a,k))
