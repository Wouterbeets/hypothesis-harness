# gena.py pi.pt out.c : the actor alone
import sys, os; sys.path.insert(0,'/tmp/l1/py'); from chk import *
def arr(n,a): return 'static const float %s[] = { '%n+','.join('%.5g'%v for v in a)+' };\n'
s=torch.load(sys.argv[1],weights_only=False); R=lambda n: open('/tmp/l1/pl/'+n).read(); H=s['a.bias'].shape[0]
rnd='static unsigned long long rs_ = 88172645463325252ull; static float ru(void) { rs_ ^= rs_ << 13; rs_ ^= rs_ >> 7; rs_ ^= rs_ << 17; return (rs_ >> 40) / 16777216.f; }\nstatic float rn(void) { return sqrtf(-2 * logf(1 - ru())) * cosf(6.2831853f * ru()); }\n'
open(sys.argv[2],'w').write('// onto rest\n// learned in my imagination (a model of my body and of kicks), see LOG\n#pragma GCC optimize("O3")\nenum { PH = %d };\n'%H+'#define VXM %sf\n#define VYM %sf\n#define ACCL %sf\n'%tuple('%.2f'%float(os.environ.get(k,d)) for k,d in (('VX',2.7),('VYM',1.7),('ACC',2)))+R('core.h')+arr('W_pi',flat(s))+arr('MU',s['mu'].numpy())+arr('SD',s['sd'].numpy())+rnd+R('pol.h')+R('actor.h'))
