#!/usr/bin/env python3
import gzip, json, shutil, sys
from pathlib import Path

TOWER = Path(__file__).resolve().parents[1]
K365 = TOWER.parent
FLEET = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/kitchen_fleet")

def main():
    gen0 = FLEET / "master" / "gen0"
    if gen0.exists():
        shutil.rmtree(gen0)
    for k in range(1, 5):
        src = TOWER / "lives" / "four" / f"L{k}.jsonl.gz"
        dst = gen0 / f"L{k}" / "events.jsonl"
        dst.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(src, "rb") as fin, dst.open("wb") as fout:
            shutil.copyfileobj(fin, fout)
        lines = sum(1 for _ in dst.open())
        print(f"Unpacked {src.name} -> {dst} ({lines} events)")
    (FLEET / "master" / "current_gen.txt").write_text("0\n")
    t50 = json.loads((K365 / "target50.json").read_text())
    rows = [json.loads(l) for l in (TOWER / "ledger.jsonl").open() if l.strip() and json.loads(l).get("note") == "four"]
    won = {r["task"] for r in rows if r.get("success")}
    late = {r["task"] for r in rows if r.get("solved_late")}
    seen = {r["task"] for r in rows}
    meta = {
        "target50": t50,
        "gen0_won": sorted(won),
        "gen0_late": sorted(late),
        "gen0_seen": sorted(seen),
        "tier1_failed_t50": [t for t in t50 if t not in won],
        "tier2_failed_other": sorted((seen - set(t50)) - won),
        "tier3_late": sorted(late - won),
    }
    (FLEET / "master" / "gen0_meta.json").write_text(json.dumps(meta, indent=2))
    print(f"Gen 0 baseline (lives/four): won={len(won)}/{len(seen)}, target50={len(set(t50)&won)}/50, tier1_failed_t50={len(meta['tier1_failed_t50'])}")

if __name__ == "__main__":
    main()
