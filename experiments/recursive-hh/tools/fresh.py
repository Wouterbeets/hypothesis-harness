# fresh.py NAME price|plain : make /tmp/v_NAME from /tmp/NAME/final.txt
import sys,os,shutil,subprocess,glob
n,kind=sys.argv[1:]; R='/home/user/hypothesis-harness/experiments/recursive-hh/'; src='golf_prices' if kind=='price' else 'g1_stack2'; cfg='golf_prices' if kind=='price' else 'golf'
v='/tmp/v_'+n; shutil.rmtree(v,ignore_errors=True); shutil.copytree(R+'models/'+src,v)
for line in open(f'/tmp/{n}/final.txt'):
    w=line.split()
    if w[0]=='skill': shutil.copy(R+w[2] if w[2][0]!='/' else w[2], f'{v}/l1/sk_{w[1]}.mind.tmp'); os.replace(f'{v}/l1/sk_{w[1]}.mind.tmp',f'{v}/l1/sk_{w[1]}.mind')
    elif w[1]!='-' and not w[2].startswith('models/'):
        nm='w_'+w[1][:-5]; shutil.copy(w[2],f'{v}/{w[0]}/{nm}.mind'); open(f'{v}/{w[0]}/first.txt','w').write(nm+' 1e+09 -1\n')
if kind=='price': subprocess.run([sys.executable,'-I',R+'tools/skills_merge.py',v+'/l1/skills.bin','0.1',f'/tmp/{n}/skills.bin'],check=True,stdout=open(v+'.merge','w'))
t=open(R+f'ladders/{cfg}.cfg').read(); assert 'models/'+src+'/' in t; open(v+'.cfg','w').write(t.replace('models/'+src+'/',v+'/'))
