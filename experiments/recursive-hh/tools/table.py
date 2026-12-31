import numpy as np
G={'talk 1':'g2talk','talk 2':'g3_talk','silent 1':'g2iso','silent 2':'g4_iso','price 1':'g3_price','price 2':'g4_price','price 1 + my prices':'g3_priced'}
R={}
for k,d in G.items():
    try: R[k]=np.vstack([np.loadtxt(f'/tmp/gv_{d}_{s}/robots.tsv') for s in(900,1700)])
    except Exception as e: print(k,'missing'); continue
    r=R[k]; print('%-20s n %d points %.2f se %.2f holes %.2f falls %.2f empties %d'%(k,len(r),r[:,3].mean(),r[:,3].std(ddof=1)/len(r)**.5,r[:,1].mean(),r[:,2].mean(),r[:,4].sum()))
def d(a,b): x=np.mean([R[k][:,3] for k in a],0)-np.mean([R[k][:,3] for k in b],0); print(a,'-',b,'%+.2f ± %.2f'%(x.mean(),x.std(ddof=1)/len(x)**.5))
for a,b in(('silent','talk'),('price','talk'),('price','silent')): d([a+' 1',a+' 2'],[b+' 1',b+' 2'])
d(['price 1'],['talk 2']); d(['price 2'],['silent 2'])
if 'price 1 + my prices' in R: d(['price 1 + my prices'],['price 1'])
