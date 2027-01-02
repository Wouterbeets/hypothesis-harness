# random 2-level factors: gen.py N SEED "name:keys;..." 
import sys,random
n=int(sys.argv[1]); r=random.Random(int(sys.argv[2])); F=[l.strip().split(None,1) for l in open(sys.argv[3]) if l.strip()]
base=sys.argv[4] if len(sys.argv)>4 else ''
half=[]
for i in range(n):
    if i%2==0: z=[r.random()<.5 for _ in F]
    else: z=[not v for v in z]      # fold over: main effects are balanced
    print(''.join('01'[v] for v in z),base,' '.join(f[1] for f,v in zip(F,z) if v))
