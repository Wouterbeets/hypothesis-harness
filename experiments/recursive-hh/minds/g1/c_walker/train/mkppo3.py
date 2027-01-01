s=open('/tmp/w/ppo2.py').read()
def R(a,b):
    global s
    assert s.count(a)==1,a;s=s.replace(a,b)
R("if kl>.02:","if kl>.01:");R("elif kl<.007:","elif kl<.003:")
R("lr=max(1e-5,lr/1.3)","lr=max(3e-6,lr/1.3)");R("lr=min(2e-3,lr*1.3)","lr=min(a.lr,lr*1.3)")
R("    tot+=N;","    EMA={k:(v.clone() if it==0 else (EMA[k]*.99+.01*v if v.is_floating_point() else v.clone())) for k,v in net.state_dict().items()}\n    tot+=N;")
R("torch.save(net.state_dict(),f'/tmp/w/{a.out}.pt')","torch.save(net.state_dict(),f'/tmp/w/{a.out}.pt');torch.save(EMA,f'/tmp/w/{a.out}_ema.pt')")
open('/tmp/w/ppo3.py','w').write(s)
