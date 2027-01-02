#!/usr/bin/env python3
import argparse, gzip, json, os, shutil, subprocess, sys, time
from pathlib import Path

FLEET = Path(os.environ.get("FLEET_DIR", "/tmp/kitchen_fleet"))
ENV_CFG = json.loads((FLEET / "fleet_env.json").read_text())
SSH_KEY = ENV_CFG["ssh_key"]
SSH_USER = ENV_CFG["ssh_user"]
WORKERS = ENV_CFG["workers"]
K365 = Path(__file__).resolve().parents[2]
TOWER = K365 / "tower"

def ssh(ip, cmd, timeout=60):
    return subprocess.run(
        [
            "ssh", "-i", SSH_KEY,
            "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null",
            "-o", "ConnectTimeout=10",
            f"{SSH_USER}@{ip}", cmd,
        ],
        capture_output=True, text=True, timeout=timeout,
    )

def scp(src, ip, dst, timeout=60):
    return subprocess.run(
        [
            "scp", "-i", SSH_KEY,
            "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null",
            "-q", str(src), f"{SSH_USER}@{ip}:{dst}",
        ],
        capture_output=True, text=True, timeout=timeout,
    )

def stop_all_workers():
    for wid, w in WORKERS.items():
        ssh(w["ip"], f"if [ -f /tmp/worker_{wid}.pid ]; then kill $(cat /tmp/worker_{wid}.pid) 2>/dev/null || true; rm -f /tmp/worker_{wid}.pid; fi; pkill -f '[t]ower.py' 2>/dev/null || true; pkill -f '[w]orker_runner.py' 2>/dev/null || true")

def prune_champion(src_dir, dst_dir):
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    scratch_prefixes = ("_", "zz_", "tmp_", "temp_", "probe_", "debug_", "dbg_", "test_", "inspect_", "check_")
    stats = {}
    for k in range(1, 5):
        lvl = f"L{k}"
        evs = [json.loads(l) for l in (src_dir / lvl / "events.jsonl").open() if l.strip()]
        kept_counts = {}
        for e in evs:
            if e.get("name") in ("embody.step", "embody.wake"):
                r = e.get("payload", {}).get("result") or {}
                if r.get("id") and r.get("kept"):
                    kept_counts[r["id"]] = kept_counts.get(r["id"], 0) + 1
        pruned = 0
        out = []
        active_cmds = set()
        active_facts = set()
        active_views = set()
        for e in evs:
            nm = e.get("name")
            pl = e.get("payload", {})
            if nm == "command.made":
                cn = pl["name"]
                if (cn.startswith(scratch_prefixes) or "_dbg" in cn or "_probe" in cn) and kept_counts.get(cn, 0) == 0:
                    pruned += 1
                    continue
                active_cmds.add(cn)
            elif nm == "command.retired":
                active_cmds.discard(pl.get("name"))
            elif nm == "fact.made":
                fn = pl["name"]
                if fn.startswith(scratch_prefixes) or "_dbg" in fn or "_probe" in fn:
                    pruned += 1
                    continue
                active_facts.add(fn)
            elif nm == "view.made":
                active_views.add(pl["name"])
            out.append(e)
        p = dst_dir / lvl / "events.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w") as f:
            for e in out:
                f.write(json.dumps(e, default=str) + "\n")
        stats[lvl] = {"events": len(out), "commands": len(active_cmds), "facts": len(active_facts), "views": len(active_views), "pruned": pruned}
    return stats

def archive_champion(champ_dir):
    arch = TOWER / "lives" / "champion"
    arch.mkdir(parents=True, exist_ok=True)
    for k in range(1, 5):
        src = champ_dir / f"L{k}" / "events.jsonl"
        dst = arch / f"L{k}.jsonl.gz"
        with src.open("rb") as fin, gzip.open(dst, "wb") as fout:
            shutil.copyfileobj(fin, fout)
    return arch

def launch_exam(champ_dir, split="target", seed_offset=7):
    tar_p = FLEET / "master" / "champion.tar.gz"
    subprocess.run(["tar", "-czf", str(tar_p), "-C", str(champ_dir), "L1", "L2", "L3", "L4"], check=True)
    t50 = json.loads((K365 / "target50.json").read_text())
    items = [{"task": t, "seed": 2000 + 100 * i + seed_offset, "tier": f"exam_{split}"} for i, t in enumerate(t50)]
    shards = {"w1": [], "w2": [], "w3": []}
    weights = ["w1", "w1", "w1", "w1", "w2", "w2", "w3"]
    for idx, item in enumerate(items):
        shards[weights[idx % len(weights)]].append(item)

    exam_dir = FLEET / "exam"
    exam_dir.mkdir(parents=True, exist_ok=True)
    for wid, w in WORKERS.items():
        sfile = exam_dir / f"exam_{wid}.json"
        sfile.write_text(json.dumps(shards[wid], indent=2))
        scp(tar_p, w["ip"], "/tmp/champion.tar.gz")
        scp(sfile, w["ip"], f"/tmp/exam_{wid}.json")
        jobs = min(int(w["jobs"]), max(1, len(shards[wid])))
        cmd = (
            f"rm -rf /tmp/tower/active_gen.txt /tmp/tower/champion_exam /tmp/tower/champion_exam_ledger.jsonl /tmp/tower/iso_* /tmp/exam_{wid}.log; "
            f"mkdir -p /tmp/tower/champion_exam && tar -xzf /tmp/champion.tar.gz -C /tmp/tower/champion_exam && "
            f"nohup python3 ~/hh-science/experiments/kitchen365/tower/fleet/worker_runner.py "
            f"--worker {wid} --jobs {jobs} --tasks-file /tmp/exam_{wid}.json "
            f"--home /tmp/tower/champion_exam --ledger /tmp/tower/champion_exam_ledger.jsonl "
            f"--split {split} --gen champion --isolated --limit 1500 </dev/null >/tmp/exam_{wid}.log 2>&1 & "
            f"echo $! > /tmp/exam_{wid}.pid; sleep 1; echo EXAM_LAUNCHED_{wid}_TASKS_{len(shards[wid])}_JOBS_{jobs}"
        )
        p = ssh(w["ip"], cmd)
        print(p.stdout.strip(), flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="target")
    ap.add_argument("--seed-offset", type=int, default=7)
    ap.add_argument("--skip-merge", action="store_true")
    args = ap.parse_args()

    print("=== 1. STOPPING TRAINING RUNNERS CLEANLY ===", flush=True)
    stop_all_workers()
    time.sleep(2)

    if not args.skip_merge:
        print("=== 2. FINAL MERGE INTO MASTER ===", flush=True)
        subprocess.run([sys.executable, str(TOWER / "fleet" / "merge_gen.py"), "--no-push"], check=True)

    cur_gen = int((FLEET / "master" / "current_gen.txt").read_text().strip())
    src_dir = FLEET / "master" / f"gen{cur_gen}"
    champ_dir = FLEET / "master" / "champion"
    print(f"=== 3. PRUNING & BUILDING ONE CHAMPION FROM GEN {cur_gen} ===", flush=True)
    stats = prune_champion(src_dir, champ_dir)
    arch = archive_champion(champ_dir)
    print("CHAMPION STATS:", json.dumps(stats, indent=2), flush=True)
    print(f"ARCHIVED TO: {arch}", flush=True)

    print(f"=== 4. LAUNCHING HONEST HELD-OUT TARGET50 EXAM (split={args.split}, seed=2000+100*i+{args.seed_offset}) ===", flush=True)
    launch_exam(champ_dir, split=args.split, seed_offset=args.seed_offset)

if __name__ == "__main__":
    main()
