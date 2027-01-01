import numpy as np,glob,sys
N="t height lean_x lean_y com_x com_y vel_x vel_y vel_z spin_x spin_y spin_z step_x step_y load_l load_r cop_x cop_y goal_x goal_y goal_yaw down pace ball_d ball_vx ball_vy aim_x aim_y aim_d behind aside pad_x pad_y pad_d charge holes lx ly rx ry ball_z hole_x hole_y stride ball_v lately qx qy qz q0 q1 q2 q3 bx by bvx bvy gx wx gy wy gs ws mode".split()
I={k:i for i,k in enumerate(N)}
def load(pat):
    R=[]
    for f in sorted(glob.glob(pat)):
        a=np.fromfile(f,'f4'); a=a[:len(a)//64*64].reshape(-1,64)
        if len(a)>50:R.append(a)
    return R
