"""tally.py NOTE...: score of the sweeps with these notes, by group (official success check; runs that were already solved at the start are left out)"""
import json, sys, collections
from pathlib import Path
H = Path(__file__).resolve().parent; T = json.loads((H / "target50.json").read_text()); G = {t: "atomic_seen" if i < 18 else "composite_seen" if i < 34 else "composite_unseen" for i, t in enumerate(T)}
for n in sys.argv[1:]:
    D = {}
    for r in map(json.loads, open(H / "ledger.jsonl")):
        if r["note"] == n and r["end"] != "true at start": D[r["task"], r["seed"]] = r
    print(n, "body", {r['body'] for r in D.values()}, "attempts", len(D), "won", sum(r["success"] for r in D.values()), "tasks", len({k[0] for k in D}))
    for g in ("atomic_seen", "composite_seen", "composite_unseen"): x = [r["success"] for k, r in D.items() if G.get(k[0]) == g]; print("  ", g, sum(x), "/", len(x))
    print("   kitchens", len({(r.get("layout"), r.get("style")) for r in D.values()}), "failed:", " ".join(sorted(f"{k[0]}" for k, r in D.items() if not r["success"])))
