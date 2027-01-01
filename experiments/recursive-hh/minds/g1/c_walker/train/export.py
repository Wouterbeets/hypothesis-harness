import torch,sys,numpy as np
sd=torch.load(sys.argv[1]);out=sys.argv[2];ex=sys.argv[3] if len(sys.argv)>3 else ''
ks=[k for k in sd if k.startswith('pi.') and k.endswith('weight')];lay=[sd[ks[0]].shape[1]]+[sd[k].shape[0] for k in ks];q=[];sc=[]
for k in ks:
    w=torch.cat([sd[k],],1).numpy();b=sd[k.replace('weight','bias')].numpy();z=np.concatenate([w.ravel(),b]);s=abs(z).max()/32767;sc.append(s);q+=list(np.round(z/s).astype(int))
f=open(out,'w');head=open('/tmp/w/reflex_head.c').read().split('\n',1);f.write(head[0]+'\n'+ex+head[1])
f.write('static const int LAY[5] = { %s }; enum { NW = %d };\n'%(', '.join(map(str,lay)),len(q)));fl=lambda v:', '.join('%.7g'%x for x in v)
f.write('static const float Ws[4] = { %s };\nstatic const float MU[NO] = { %s };\nstatic const float SD[NO] = { %s };\n'%(fl(sc),fl(sd['mu'].tolist()),fl(sd['sd'].tolist())))
f.write(open('/tmp/w/reflex_body.c').read().replace('static double q0[64], qp','__attribute__((visibility("hidden"))) extern const short Wq[NW];\nstatic double q0[64], qp',1))
f.write('/* the weights, as 16-bit numbers */\n__attribute__((visibility("hidden"))) const short Wq[NW] = {\n');
for i in range(0,len(q),24): f.write(','.join(map(str,q[i:i+24]))+',\n')
f.write('};\n')
