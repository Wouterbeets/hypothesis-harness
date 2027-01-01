import torch,sys,numpy as np
# export2.py POLICY.pt K.npy OUT.c [extra lines]
sd=torch.load(sys.argv[1]);K=np.load(sys.argv[2]).astype('d').reshape(24,44,44);out=sys.argv[3];ex=sys.argv[4]+'\n' if len(sys.argv)>4 and sys.argv[4] else ''
ks=[k for k in sd if k.startswith('pi.') and k.endswith('weight')]
if sd['mu'].shape[0]==70:
    sd[ks[0]]=torch.cat([sd[ks[0]],torch.zeros(sd[ks[0]].shape[0],3)],1);sd['mu']=torch.cat([sd['mu'],torch.tensor([0,0,.6])]);sd['sd']=torch.cat([sd['sd'],torch.tensor([.5,.5,.7])])
lay=[sd[ks[0]].shape[1]]+[sd[k].shape[0] for k in ks];q=[];sc=[]
for k in ks:
    w=sd[k].numpy();b=sd[k.replace('weight','bias')].numpy();z=np.concatenate([w.ravel(),b]);s=abs(z).max()/32767;sc.append(s);q+=list(np.round(z/s).astype(int))
head=open('/tmp/w/reflex_head2.c').read().split('\n',1);fl=lambda v:', '.join('%.5g'%x for x in v);H='__attribute__((visibility("hidden"))) '
f=open(out,'w');f.write(head[0]+'\n'+ex+head[1]+'static const int LAY[5] = { %s }; enum { NW = %d };\n'%(', '.join(map(str,lay)),len(q)))
f.write('static const float Ws[4] = { %s };\nstatic const float MU[NO] = { %s };\nstatic const float SD[NO] = { %s };\n'%(', '.join('%.9g'%x for x in sc),fl(sd['mu'].tolist()),fl(sd['sd'].tolist())))
f.write(H+'extern const short Wq[NW]; '+H+'extern const signed char Kq[24 * NR * NR]; '+H+'extern const float Ks[6][NR], Ku[24 * NR];\n')
f.write(open('/tmp/w/reflex_body2.c').read())
f.write('/* the weights, as 16-bit numbers */\n'+H+'const short Wq[NW] = {\n')
for i in range(0,len(q),24): f.write(','.join(map(str,q[i:i+24]))+',\n')
f.write('};\n/* how sensors correct my guess: rows scaled by Ku, columns by Ks */\n')
U=K.reshape(-1,44);col=np.zeros((6,44));sig=np.r_[.01,.01,.01,.02,.02,.02,np.full(15,.01),.05,.05,.05,.1,.1,.1,np.full(15,.3),1,1]
col[:]=1/sig;S=U/np.repeat(col,4*44,0);ru=abs(S).max(1)/127+1e-30;Q=np.round(S/ru[:,None]).astype(int)
print('K error',abs(Q*ru[:,None]*np.repeat(col,4*44,0)-U).max(0).max(),'rel',np.sqrt(((Q*ru[:,None]-S)**2).sum()/(S**2).sum()))
f.write(H+'const float Ks[6][NR] = {'+','.join('{'+fl(c)+'}' for c in col)+'};\n'+H+'const float Ku[24 * NR] = {'+fl(ru)+'};\n'+H+'const signed char Kq[24 * NR * NR] = {\n')
Q=Q.ravel()
for i in range(0,len(Q),44): f.write(','.join(map(str,Q[i:i+44]))+',\n')
f.write('};\n')
