#!/usr/bin/env python3
import json, os, subprocess, sys
from pathlib import Path

FLEET = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/kitchen_fleet")
ENV_CFG = json.loads((FLEET / "fleet_env.json").read_text()) if (FLEET / "fleet_env.json").exists() else {}
SSH_KEY = ENV_CFG.get("ssh_key", str(Path.home() / ".ssh/google_compute_engine"))
SSH_USER = ENV_CFG.get("ssh_user", os.environ.get("USER", "user"))
W1_IP = ENV_CFG.get("workers", {}).get("w1", {}).get("ip", os.environ.get("W1_IP", ""))

def fetch_all_tasks():
    code = (
        "import json, robocasa; "
        "from robocasa.utils.dataset_registry import TASK_SET_REGISTRY as T; "
        "from robocasa.utils.dataset_registry_utils import get_task_horizon; "
        "from robosuite.environments.base import REGISTERED_ENVS; "
        "from robocasa.environments.kitchen.kitchen import Kitchen; "
        "sets = {k: list(v) for k, v in T.items() if isinstance(v, (list, tuple, set))}; "
        "ok = lambda k: (get_task_horizon(k) or True) if True else False; "
        "sets['all_valid_kitchens'] = [k for k, v in sorted(REGISTERED_ENVS.items()) if isinstance(v, type) and issubclass(v, Kitchen) and v is not Kitchen and not k.startswith('Kitchen')]; "
        "print('@@' + json.dumps(sets))"
    )
    p = subprocess.run(
        [
            "ssh", "-i", SSH_KEY, "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
            f"{SSH_USER}@{W1_IP}",
            f"cd /tmp && ~/robocasa365/venv/bin/python -c {json.dumps(code)}",
        ],
        capture_output=True, text=True, check=True, timeout=60,
    )
    sets = json.loads(p.stdout.split("@@", 1)[1])
    return sets

def main():
    sets = fetch_all_tasks()
    t50 = sets.get("target50", [])
    pretrain300 = sets.get("pretrain300", [])
    all_set = []
    seen = set()
    for group in (t50, pretrain300, *[v for k, v in sorted(sets.items()) if k not in ("target50", "pretrain300")]):
        for t in group:
            if isinstance(t, str) and t not in seen:
                seen.add(t)
                all_set.append(t)

    meta = json.loads((FLEET / "master" / "gen0_meta.json").read_text())
    gen0_won = set(meta["gen0_won"])
    tier1 = [t for t in t50 if t not in gen0_won]
    tier2 = [t for t in meta["tier2_failed_other"] if t in seen]
    tier3 = [t for t in meta["tier3_late"] if t in seen and t not in tier1 and t not in tier2]
    tier4 = [t for t in all_set if t not in gen0_won and t not in tier1 and t not in tier2 and t not in tier3]
    tier5 = [t for t in t50 if t in gen0_won]
    tier6 = [t for t in all_set if t in gen0_won and t not in t50]

    ordered = []
    for t in tier1:
        ordered.append({"task": t, "seed": 210, "tier": "t1_failed_t50"})
    for t in tier2:
        ordered.append({"task": t, "seed": 211, "tier": "t2_failed_other"})
    for t in tier3:
        ordered.append({"task": t, "seed": 212, "tier": "t3_late"})
    for t in tier4:
        ordered.append({"task": t, "seed": 213, "tier": "t4_unseen365"})
    for t in tier1:
        ordered.append({"task": t, "seed": 220, "tier": "t5_retry_t50"})
    for t in tier5:
        ordered.append({"task": t, "seed": 221, "tier": "t5_verify_t50"})
    for t in tier6:
        ordered.append({"task": t, "seed": 222, "tier": "t6_generalize"})

    shards = {"w1": [], "w2": [], "w3": []}
    weights = ["w1", "w1", "w1", "w1", "w2", "w2", "w3"]
    for idx, item in enumerate(ordered):
        shards[weights[idx % len(weights)]].append(item)

    sdir = FLEET / "shards"
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / "registry.json").write_text(json.dumps({"counts": {k: len(v) for k, v in sets.items()}, "total_unique": len(all_set)}, indent=2))
    for wid, items in shards.items():
        (sdir / f"{wid}.json").write_text(json.dumps(items, indent=2))
    print(f"Total unique tasks in RoboCasa365: {len(all_set)} (target50={len(t50)}, pretrain300={len(pretrain300)})")
    print(f"Curriculum: T1(failed_t50)={len(tier1)}, T2(failed_other)={len(tier2)}, T3(late)={len(tier3)}, T4(unseen365)={len(tier4)}, total_queue={len(ordered)}")
    print(f"Shards: w1={len(shards['w1'])}, w2={len(shards['w2'])}, w3={len(shards['w3'])}")

if __name__ == "__main__":
    main()
