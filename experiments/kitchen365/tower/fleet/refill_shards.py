#!/usr/bin/env python3
import json, sys, time
from pathlib import Path

FLEET = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/kitchen_fleet")
K365 = Path(__file__).resolve().parents[2]

def main():
    gen = int((FLEET / "master" / "current_gen.txt").read_text().strip())
    seed_base = 300 + gen * 20
    t50 = json.loads((K365 / "target50.json").read_text())
    t50_set = set(t50)
    g0_meta = json.loads((FLEET / "master" / "gen0_meta.json").read_text())
    g0_won = set(g0_meta["gen0_won"])

    reg = json.loads((FLEET / "shards" / "registry.json").read_text()) if (FLEET / "shards" / "registry.json").exists() else {}
    all_tasks = []
    seen_all = set()
    for fname in ("w1.json", "w2.json", "w3.json"):
        p = FLEET / "shards" / fname
        if p.exists():
            for item in json.loads(p.read_text()):
                t = item["task"] if isinstance(item, dict) else item
                if t not in seen_all:
                    seen_all.add(t)
                    all_tasks.append(t)
    for t in t50:
        if t not in seen_all:
            seen_all.add(t)
            all_tasks.append(t)

    rows = []
    agg = FLEET / "master" / "all_ledger.jsonl"
    if agg.exists():
        for line in agg.open():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass

    fleet_won = {r["task"] for r in rows if r.get("success")}
    fleet_late = {r["task"] for r in rows if r.get("solved_late")}
    comb_won = g0_won | fleet_won

    unsolved_t50 = [t for t in t50 if t not in comb_won]
    late_t50 = [t for t in t50 if t in fleet_late and t not in comb_won]
    unsolved_other = [t for t in all_tasks if t not in comb_won and t not in t50_set]
    late_other = [t for t in all_tasks if t in fleet_late and t not in comb_won and t not in t50_set]
    solved_t50 = [t for t in t50 if t in comb_won]
    solved_other = [t for t in all_tasks if t in comb_won and t not in t50_set]

    ordered = []
    for s_off in (0, 1):
        for t in unsolved_t50:
            ordered.append({"task": t, "seed": seed_base + s_off, "tier": f"g{gen}_unsolved_t50"})
    for t in late_other:
        ordered.append({"task": t, "seed": seed_base + 2, "tier": f"g{gen}_late_other"})
    for t in unsolved_other:
        ordered.append({"task": t, "seed": seed_base + 3, "tier": f"g{gen}_unsolved_377"})
    for t in solved_t50:
        ordered.append({"task": t, "seed": seed_base + 4, "tier": f"g{gen}_reverify_t50"})
    for t in solved_other[:120]:
        ordered.append({"task": t, "seed": seed_base + 5, "tier": f"g{gen}_generalize"})

    shards = {"w1": [], "w2": [], "w3": []}
    weights = ["w1", "w1", "w1", "w1", "w2", "w2", "w3"]
    for idx, item in enumerate(ordered):
        shards[weights[idx % len(weights)]].append(item)

    sdir = FLEET / "shards"
    sdir.mkdir(parents=True, exist_ok=True)
    for wid, items in shards.items():
        (sdir / f"{wid}.json").write_text(json.dumps(items, indent=2))

    print(
        f"Refilled Gen {gen} shards: unsolved_t50={len(unsolved_t50)} (x2), unsolved_other={len(unsolved_other)}, "
        f"total_queue={len(ordered)} -> w1={len(shards['w1'])}, w2={len(shards['w2'])}, w3={len(shards['w3'])}"
    )

if __name__ == "__main__":
    main()
