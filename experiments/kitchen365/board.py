import json,sys,collections
R=[json.loads(l) for l in open(__file__.rsplit("/",1)[0]+"/ledger.jsonl" if "/" in __file__ else "ledger.jsonl")]
D=collections.OrderedDict()
for r in R: D.setdefault(r["task"],[]).append(r)
print(len(R),"attempts",sum(r["success"] for r in R),"wins",len(D),"tasks",sum(any(x["success"] for x in v) for v in D.values()),"tasks with a win; first tries won",sum(v[0]["success"] for v in D.values()))
for t,v in D.items(): print(f"{t:28s} first {'ok' if v[0]['success'] else '--'}  {sum(x['success'] for x in v)}/{len(v)}  last8 {''.join('X' if x['success'] else '.' for x in v[-8:])} {v[-1]['at'][11:16]} {'' if v[-1]['success'] else v[-1]['end'][:90]}")
