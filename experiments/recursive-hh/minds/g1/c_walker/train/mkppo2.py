s=open('/tmp/w/ppo.py').read()
def R(a,b,n=1):
    global s
    assert s.count(a)>=1,a[:70]
    s=s.replace(a,b) if n==0 else s.replace(a,b,n)
R("default='env.so'","default='env2.so'");R("default='fuse.xml'","default='fuselegs.xml'");R("default=4)","default=3)")
R("ap.add_argument('--hid'","ap.add_argument('--K',default='/tmp/w/K.npy');ap.add_argument('--var',type=float,default=.3);ap.add_argument('--hid'")
R("NO,NC,NA=70,5,15","NO,NC,NA=73,78,15;NT=70")
R(".3,.3,10,0,0,0,0,0,0],float)",".3,.3,10,10,0,0,0,0,0],float)")
R("add([0],[1]);add([0],[-1]);assert","add([0],[1]);add([0],[-1]);add([0,1],[1,-1]);add([0],[1]);assert")
R("CP=torch.cat([OP,NO+torch.tensor([0,1,2,4,3])]);CS=torch.cat([OS,torch.tensor([1,-1,1,1,1.])])","CP=torch.cat([OP[:NT],NT+torch.tensor([0,1,2,4,3,5,6,7])]);CS=torch.cat([OS[:NT],torch.tensor([1,-1,1,1,1.,1,1,1])])")
R("s.v=mlp(NO+NC,1)","s.v=mlp(NC,1)")
R("f=lambda c:s.v(torch.cat([s.nrm(c[:,:NO]),c[:,NO:]],1))","f=lambda c:s.v(torch.cat([((c[:,:NT]-s.mu[:NT])/s.sd[:NT]).clamp(-6,6),c[:,NT:]],1))")
R("net.load_state_dict(torch.load(a.init));","net.load_state_dict(widen(torch.load(a.init)));")
R("AC.cap=1.0","""AC.cap=1.0
def widen(sd):   # from the 70 inputs of the first policy to these 73
    if sd['mu'].shape[0]==NO: return sd
    w=sd['pi.0.weight'];sd['pi.0.weight']=torch.cat([w,torch.zeros(w.shape[0],3)],1)
    w=sd['v.0.weight'];sd['v.0.weight']=torch.cat([w,torch.zeros(w.shape[0],3)],1)
    sd['mu']=torch.cat([sd['mu'],torch.tensor([0,0,.6])]);sd['sd']=torch.cat([sd['sd'],torch.tensor([.5,.5,.7])]);return sd""")
R("L.env_init(","L.env_var(ctypes.c_double(a.var));L.env_init(")
R("J=a.J\n","J=a.J\nif os.path.exists(a.K): KK=np.load(a.K).astype('f');L.env_K(p(KK))\n")
R("torch.cat([torch.from_numpy(ot[m]),torch.from_numpy(ct[m])],1)","torch.from_numpy(ct[m])")
R("S=torch.cat([O,C],2)","S=C.clone()")
R("S.reshape(-1,NO+NC)","S.reshape(-1,NC)",0)
R("fs=S[:T].reshape(-1,NC)","fs=S[:T].reshape(-1,NC)") if "fs=S[:T].reshape(-1,NC)" in s else R("fs=S[:T].reshape(-1,NO+NC)","fs=S[:T].reshape(-1,NC)")
R("TS[:18]","TS[:19]");R("' verr %.2f'%(TS[23]/ns)","' verr %.2f quietfell %d cleanfell %d lost %d'%(TS[23]/ns,TS[20],TS[21],TS[22])")
open('/tmp/w/ppo2.py','w').write(s)
