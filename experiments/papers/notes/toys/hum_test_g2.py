import sys; sys.path.insert(0,'/tmp/hum_test')
import g1; from g1 import *
def run2(cmd,v,tp,k_gain=0.,delay=0.,cold=False,split=1,win=.6,hold=1):
    """k_gain: after the push command walking velocity = cmd + k_gain*base velocity error for win s. cold: zero LSTM memory delay s after push. hold: policy decided every hold*20ms"""
    d=mujoco.MjData(m); d.qpos[7:]=q0; p=Pol(); a=np.zeros(12); tgt=q0.copy(); cmd=np.array(cmd,float); kp_=int(tp/.002)
    for k in range(1,int((tp+5)/.002)+1):
        d.ctrl[:]=(tgt-d.qpos[7:])*kp-d.qvel[6:]*kd; mujoco.mj_step(m,d)
        if k==kp_: d.qvel[:2]+=v
        if cold and k==kp_+int(delay/.002): p=Pol()
        if k%10==0:
            q=d.qpos[3:7]; g=np.array([2*(-q[3]*q[1]+q[0]*q[2]),-2*(q[3]*q[2]+q[0]*q[1]),1-2*(q[0]**2+q[3]**2)])
            c=cmd.copy()
            if k_gain and kp_<=k<kp_+win/.002:
                R=np.zeros(9); mujoco.mju_quat2Mat(R,q); vb=R.reshape(3,3).T@d.qvel[:3]; c[:2]=np.clip(cmd[:2]+k_gain*(vb[:2]-cmd[:2]),-1.5,1.5)
            ph=(k*.002%.8)/.8*2*np.pi
            an=p(np.concatenate([d.qvel[3:6]*.25,g,c*[2,2,.25],d.qpos[7:]-q0,d.qvel[6:]*.05,a,[np.sin(ph),np.cos(ph)]]))
            if (k//10)%hold==0: a=an; tgt=a*.25+q0
        if d.qpos[2]<.5 or d.qpos[3]**2+d.qpos[6]**2<.75: return 0
    return 1
def jj(a): return run2(*a[0],**a[1])
if __name__=='__main__':
    ph=[3+.05*i for i in range(16)]; dirs=[(np.cos(t),np.sin(t)) for t in np.arange(8)*np.pi/4]
    with Pool(4) as P:
        for v in(1.,1.5,2.):
            for name,k in [('base',{}),('cmd=+.5v',dict(k_gain=.5)),('cmd=+1v',dict(k_gain=1.)),('cmd=-.5v',dict(k_gain=-.5)),('cold@0',dict(cold=True)),('cold@.1',dict(cold=True,delay=.1)),('decide 40ms',dict(hold=2)),('decide 60ms',dict(hold=3))]:
                r=P.map(jj,[(((.5,0,0),(v*x,v*y),tp),k) for tp in ph for x,y in dirs]); print('dv',v,name,'survive %.3f'%np.mean(r),'n',len(r),flush=True)
