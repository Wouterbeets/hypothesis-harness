import torch,sys,time,os
from gd import *
torch.set_num_threads(1)
names=sys.argv[1].split(',');secs=float(sys.argv[2]);H=int(os.environ.get('H','64'));BIG=float(os.environ.get('BIG','.06'));SM=float(os.environ.get('SM','.05'))
A=load(names);X,Y=pairs(A);n=len(X);ph=(np.arctan2(X[:,24],X[:,25])/(2*np.pi))%1;k=np.round(ph*40).astype(int)%40
Z=np.c_[np.ones(n),X[:,:24]];B=np.zeros((40,25,15));va=(np.arange(n)//3000)%8==0;Lp=np.zeros_like(Y)
for q in range(40):
    m=(k==q);A_=Z[m];lam=2e-3*len(A_)*np.diag(np.r_[0,np.ones(24)]);B[q]=np.linalg.solve(A_.T@A_+lam,A_.T@Y[m]);Lp[m]=Z[m]@B[q]
rsd=(Y-Lp).std(0);T=lambda a:torch.tensor(a,dtype=torch.float32)
Xt,Yt,Bt,kt,rs,sdx,SCt=T(X),T(Y),T(B),torch.tensor(k),T(rsd),T(X[:,:18].std(0)),T(SC);tr=torch.tensor(np.where(~va)[0]);vi=torch.tensor(np.where(va)[0]);no=15
net=torch.nn.Sequential(torch.nn.Linear(28,H),torch.nn.Tanh(),torch.nn.Linear(H,H),torch.nn.Tanh(),torch.nn.Linear(H,2*no));ck='/tmp/l2/%s.pt'%os.environ.get('CK','hybp')
if os.path.exists(ck): net.load_state_dict(torch.load(ck,weights_only=False)['net'])
opt=torch.optim.Adam(net.parameters(),lr=2e-3)
lin=lambda x,kk:torch.einsum('ni,nio->no',torch.cat([torch.ones(len(x),1),x[:,:24]],1),Bt[kk])
def head(x): o=net(x);return 3*torch.tanh(o[:,:no]/3),3*torch.tanh(o[:,no:]/3-.3)
def nll(x,y): mu,ls=head(x);return ls+.5*((y-mu)/ls.exp())**2
t0=time.time();e=0
while time.time()-t0<secs:
    fr=(time.time()-t0)/secs
    for g in opt.param_groups: g['lr']=3e-3*(1-fr)+1e-5
    for b in tr[torch.randperm(len(tr))].split(1024):
        x=Xt[b].clone();m=len(b);big=(torch.rand(m,1)<BIG).float();e_=torch.randn(m,18)*sdx*(SM*(1-big)+big*(.3+1.5*torch.rand(m,1)));x[:,:18]+=e_
        y=(Yt[b]-torch.cat([(e_/SCt)[:,OUT],torch.zeros(m,1)],1)-lin(x,kt[b]))/rs; y=torch.where(big>0,torch.randn_like(y)*1.,y)
        l=nll(x,y).mean();opt.zero_grad();l.backward();opt.step()
    e+=1
R=[];
with torch.no_grad():
    mu,ls=head(Xt);r=(Yt-Lp_ if 0 else (Yt-lin(Xt,kt))/rs-mu);z=(r/ls.exp()).numpy();print('ep',e,'nll val',nll(Xt[vi],((Yt-lin(Xt,kt))/rs)[vi]).mean().item(),'resid val',(r[vi].std(0)*rs).numpy().round(4),'lin',rsd.round(4),'med sd',ls.exp().median(0).values.numpy().round(2))
print('kurt',(z**4).mean(0).round(1),'sd z',z.std(0).round(2));z=np.clip(z,-5,5);sz=z.std(0);z/=sz;C=np.linalg.cholesky(np.cov(z.T)+1e-6*np.eye(15));rho=(z[2:]*z[:-2]).mean(0).clip(0,.8);print('rho',rho.round(2))
torch.save(dict(net=net.state_dict()),ck)
f=lambda a:','.join('%.5g'%v for v in np.asarray(a).ravel());lh=np.percentile(X[:,:18]/SC,[.02,99.98],axis=0);p=net.state_dict()
with open('/tmp/l2/ghyb.h','w') as g:
    g.write('#define GH %d\nstatic const float GLO[18]={%s},GHI[18]={%s};\n'%(H,f(lh[0]*1.1),f(lh[1]*1.1)))
    BB=np.zeros((40,25,16));BB[:,:,:15]=B;g.write('static const float LB[40][25][16] __attribute__((aligned(64)))={%s};\n'%f(BB))
    g.write('static const float RSD[15]={%s};\nstatic const float GRHO[15]={%s};\nstatic const float GCH[15][15]={%s};\n'%(f(rsd),f(rho),f(C*sz[:,None])))
    for i,kk in enumerate((0,2,4)):
        W=p['%d.weight'%kk].numpy();b=p['%d.bias'%kk].numpy();o=W.shape[0];po=(o+15)//16*16;Zz=np.zeros((W.shape[1],po));Zz[:,:o]=W.T;bb=np.zeros(po);bb[:o]=b
        g.write('static const float GW%d[%d][%d] __attribute__((aligned(64)))={%s};\nstatic const float Gb%d[%d] __attribute__((aligned(64)))={%s};\n'%(i,W.shape[1],po,f(Zz),i,po,f(bb)))
