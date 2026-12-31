"""stack_tally.py NOTE [FILE]: score of the whole stack, by set. The note's kitchens: 10 one-part tasks at k = 90, 30 random training tasks at k = 1, target 50 at k = 60"""
import json, sys, os
H = os.path.dirname(os.path.abspath(__file__)); T = json.load(open(H + "/target50.json")); D = {}
for r in map(json.loads, open(sys.argv[2] if len(sys.argv) > 2 else H + "/harness/stack-ledger.jsonl")):
    if r["note"] == sys.argv[1]: D[r["task"], r["seed"]] = r
S = {}
for (t, k), r in D.items(): S.setdefault("one part, k=90" if k % 100 == 90 else "30 random" if t not in T else "target50 single-step" if T.index(t) < 18 else "target50 multi-step seen" if T.index(t) < 34 else "target50 multi-step unseen", []).append(r)
for s, L in S.items(): L2 = [r for r in L if not r["true_at_start"]]; print(f"{s}: {sum(r['success'] for r in L2)} of {len(L2)}, on the first plan without repair {sum(r['first_plan'] for r in L2)}, letters {sum(r['letters'] for r in L2)}; failed:", " ".join(r["task"] for r in L2 if not r["success"]))
