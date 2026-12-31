"""ev.py NOTE [TASK] [SEED]: what happened in the attempts of a note, failures only"""
import json, sys, re
from pathlib import Path
for l in open(Path(__file__).resolve().parent / "ledger.jsonl"):
    r = json.loads(l)
    if r["note"] != sys.argv[1] or (r["success"] and len(sys.argv) < 3) or (len(sys.argv) > 2 and r["task"] != sys.argv[2]) or (len(sys.argv) > 3 and str(r["seed"]) != sys.argv[3]): continue
    print("##", r["task"], r["seed"], r["success"], r["steps"], "/", r.get("horizon"), r.get("lang", "")[:160], "|", r["end"][:200])
    for e in r["events"]: print("   ", re.sub(r"np\.(float64|int32|str_)\(([^)]*)\)", r"\2", str({k: v for k, v in e.items() if k not in ("plan_s",)}))[:330])
