#!/usr/bin/env python3
"""run.py NAME SNAP CFG SEED [-min M] [-strip l3,l4] [-l5 file.c|file.mind|none] [-root "ch g w;..."]
One run on a fresh copy of SNAP. Appends a line to /tmp/l5/res.tsv, full output in /tmp/l5/out/."""
import sys,os,subprocess,shutil,re,argparse
p=argparse.ArgumentParser();p.add_argument('name');p.add_argument('snap');p.add_argument('cfg');p.add_argument('seeds');p.add_argument('-min',type=float,default=10);p.add_argument('-robots',type=int,default=4);p.add_argument('-strip',default='');p.add_argument('-l5',default='none');p.add_argument('-root',default='');p.add_argument('-env',default='');p.add_argument('-home',default='')
p.add_argument('-V',default='')
a=p.parse_args();W='/tmp/l5';R=W+'/rig'
if a.V: a.l5=W+'/forced.c';a.env=(a.env+' L5_V='+a.V).strip()
import fcntl;LK=open(W+'/lock','w');fcntl.flock(LK,fcntl.LOCK_EX)
for seed in a.seeds.split(','):
    h=W+'/h';shutil.rmtree(h,ignore_errors=True);subprocess.run(['cp','-a',a.snap,h]);shutil.rmtree(W+'/box',ignore_errors=True)
    for l in a.strip.split(','):
        if l:
            for f in os.listdir(f'{h}/{l}'):
                if f.endswith(('.c','.mind')) or f in('RETIRE','live.bin'): os.remove(f'{h}/{l}/{f}')
    if a.l5!='keep':
        for f in os.listdir(h+'/l5'):
            if f.endswith(('.c','.mind')) or f in('RETIRE','live.bin'): os.remove(f'{h}/l5/{f}')
        if a.l5!='none':
            shutil.copy(a.l5,h+'/l5/');open(h+'/l5/RETIRE','w').write('rest\n')
    cfg=a.cfg if '/' in a.cfg else (R+'/ladders/golf_self.cfg' if a.cfg=='golf' or a.root else f'{R}/ladders/golf_wishes/{a.cfg}.cfg')
    if a.root:
        s=[x for x in open(cfg).read().split('\n') if not x.startswith('root')]+['root '+x.strip() for x in a.root.split(';')]
        cfg=W+'/root.cfg';open(cfg,'w').write('\n'.join(s)+'\n')
    e=dict(os.environ,OMP_NUM_THREADS='1');e.update(x.split('=',1) for x in a.env.split() )
    o=subprocess.run(['nice','./hh',cfg,'tour','-robots',str(a.robots),'-minutes',str(a.min),'-speed','0','-push','0','-seed',seed,'-box',W+'/box','-home',h],cwd=R,env=e,capture_output=True,text=True)
    t=o.stdout;os.makedirs(W+'/out',exist_ok=True);open(f'{W}/out/{a.name}_{a.cfg.split("/")[-1]}_{seed}.txt','w').write(t+o.stderr)
    m=re.search(r'none: ([\d.-]+) holes and ([\d.]+) falls a minute, over (\d+) robot minutes, points ([\d.-]+) a minute, (\d+) empty',t);v=re.search(r'ROOTV alive (\S+) all (\S+)',t)
    g=re.search(r'what it got:(.*)',t).group(1);g=' '.join(f'{c}:{q}' for c,_,_,q in re.findall(r'(\S+) (\S+) \(weight (\S+)\) got ([^,]+),',g) if c!='down')
    drv=' '.join(re.findall(r'^(\S+) drove (\d+)',t,re.M) and [f'{n}={p}' for n,p in re.findall(r'^(\S+) drove ([\d.]+)%',t,re.M) if 0<float(p)<99.9])
    line='\t'.join([a.name+':'+a.snap,a.cfg.split('/')[-1],seed,m[4],m[1],m[2],m[5],v[1],v[2],g,drv]);open(W+'/res.tsv','a').write(line+'\n');print(line,flush=True)
