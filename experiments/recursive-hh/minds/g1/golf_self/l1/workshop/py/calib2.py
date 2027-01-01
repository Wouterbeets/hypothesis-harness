from env import *
A=load_dyn(sys.argv[1])
for p in sys.argv[2:]:
    X,Y,F,_,_=dataset(sorted(glob.glob(p)),False); g=(F%2==0)
    with torch.no_grad(): o=torch.cat([A[0](t) for t in torch.from_numpy(inp(X)).split(8192)]); oy=(o[:,:58]*A[1]).numpy()
    e=oy-Y[:,:58]; R=1-(e[g]**2).mean(0)/Y[g,:58].var(0); print(p.split('/')[-1],'body R2 %.3f pos %.3f yaw %.3f falls/min %.3f believed %.3f'%(R[:51].mean(),R[55:57].mean(),R[57],(F>=10).sum()/15/(len(X)*.08/60),torch.sigmoid(o[:,62]).sum()/15/(len(X)*.08/60)), 'bias vel',e[g][:,5:7].mean(0)*.3)
