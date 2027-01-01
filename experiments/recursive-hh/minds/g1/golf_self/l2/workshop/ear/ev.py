import torch,numpy as np,ctypes,sys,subprocess
torch.set_num_threads(1);subprocess.check_call('gcc -O3 -march=native -ffast-math -w -shared -fPIC -o ev.so env_ev.c -lm',shell=True)
L=ctypes.CDLL('./ev.so');fp=lambda a:a.ctypes.data_as(ctypes.c_void_p);N=128;ck=sys.argv[1]
z=torch.load(ck)['pi'];k=z['0.weight'].shape[1]
def pi(o):
    h=torch.tanh(o[:,:k]@z['0.weight'].T+z['0.bias']);h=torch.tanh(h@z['2.weight'].T+z['2.bias']);return h@z['4.weight'].T+z['4.bias']
M=torch.tensor([2.,1.5,1.])
names='aim_d holes charge ball_d pad_d ball_v behind aside vel_x vel_y spin_z'.split()
W={'root':{'aim_d':(0,.5),'holes':(50,3.2),'charge':(1,4.5),'ball_d':(0,.15)},'foreman':{},'opp':{'aim_d':(5,3),'holes':(0,3.2),'charge':(1,4.5)},'far':{'ball_d':(2,5),'charge':(1,1)},'pad':{'pad_d':(0,5)},'fwd':{'vel_x':(1,5)},'still':{'ball_v':(0,3),'ball_d':(.5,3),'charge':(1,1)}}
for w,d in W.items():
    G=np.zeros(11,'f4');Q=np.zeros(11,'f4')
    for c,(g,q) in d.items(): G[names.index(c)]=g;Q[names.index(c)]=q
    L.fix(fp(G),fp(Q),1 if w=='foreman' else 0)
    o=np.zeros((N,63),'f4');r=np.zeros(N,'f4');D=np.zeros(N,'f4');st=np.zeros(15,'f4');m=np.zeros(11,'f4');L.env_init(N,ctypes.c_long(77),fp(o))
    T=500
    for t in range(T):
        with torch.no_grad(): u=(pi(torch.from_numpy(o))*M).numpy().astype('f4')
        L.env_step(fp(u),fp(o),fp(r),fp(D),fp(st)); 
        if t>=60: L.means(fp(m))
    s=st.reshape(3,5).sum(0);f=60/(s[4]*.64);m/=(T-60)*N
    print('%-8s pts %6.2f empty %.3f | '%(w,s[0]*f,s[2]*f),' '.join('%s %.2f'%(n,v)+('*' if n in d else '') for n,v in zip(names,m)),flush=True)
