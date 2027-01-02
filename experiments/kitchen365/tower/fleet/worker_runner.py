#!/usr/bin/env python3
import argparse, json, os, shutil, signal, subprocess, sys, time
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", required=True)
    ap.add_argument("--jobs", type=int, default=16)
    ap.add_argument("--tasks-file", required=True)
    ap.add_argument("--home", default="/tmp/tower/fleet")
    ap.add_argument("--ledger", default="/tmp/tower/fleet_ledger.jsonl")
    ap.add_argument("--py", default=os.path.expanduser("~/robocasa365/venv/bin/python"))
    ap.add_argument("--tower-dir", default=os.path.expanduser("~/hh-science/experiments/kitchen365/tower"))
    ap.add_argument("--split", default="pretrain")
    ap.add_argument("--limit", type=int, default=2400)
    ap.add_argument("--seed-base", type=int, default=100)
    ap.add_argument("--gen", default="0")
    ap.add_argument("--isolated", action="store_true")
    args = ap.parse_args()

    tower_dir = Path(args.tower_dir)
    home = Path(args.home)
    out_dir = home / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks = json.loads(Path(args.tasks_file).read_text())
    todo = []
    for item in tasks:
        if isinstance(item, str):
            todo.append((item, args.seed_base))
        else:
            todo.append((item["task"], int(item["seed"])))

    env_base = {
        **os.environ,
        "HH_WORKER": args.worker,
        "HH_NOTE": f"fleet-g{args.gen}-{args.worker}",
        "HH_LEVELS": "4",
        "HH_HOME": str(home),
        "HH_LEDGER": args.ledger,
        "HH_SPLIT": args.split,
        "HH_MIND": f"python3 {tower_dir}/fleet/remote_mind.py",
        "SLOTS": str(max(args.jobs + 4, 32)),
        "PYTHONHASHSEED": "0",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MUJOCO_GL": "egl",
    }

    live = []
    stop = [False]
    def on_sig(s, f):
        stop[0] = True
    signal.signal(signal.SIGTERM, on_sig)
    signal.signal(signal.SIGINT, on_sig)

    done = 0
    total = len(todo)
    print(f"[{args.worker}] gen={args.gen} starting {total} kitchens with jobs={args.jobs}", flush=True)

    while (todo and not stop[0]) or live:
        still = []
        for p, task, seed, t0, logf in live:
            rc = p.poll()
            if rc is None:
                if time.time() - t0 > args.limit:
                    p.kill()
                    p.wait()
                    logf.close()
                    done += 1
                    print(f"[{args.worker}] TIMEOUT {task}:{seed} ({done}/{total})", flush=True)
                else:
                    still.append((p, task, seed, t0, logf))
            else:
                logf.close()
                done += 1
                print(f"[{args.worker}] DONE {task}:{seed} rc={rc} in {time.time()-t0:.0f}s ({done}/{total})", flush=True)
        live = still

        while todo and not stop[0] and len(live) < args.jobs:
            task, seed = todo.pop(0)
            active_gen = args.gen
            ag_file = Path("/tmp/tower/active_gen.txt")
            if ag_file.exists():
                try:
                    active_gen = ag_file.read_text().strip() or args.gen
                except Exception:
                    pass
            gen_home = Path(f"/tmp/tower/fleet_g{active_gen}")
            if not (gen_home / "L1" / "events.jsonl").exists():
                gen_home = home
            if args.isolated:
                iso_home = Path(f"/tmp/tower/iso_{task}_{seed}")
                if iso_home.exists():
                    shutil.rmtree(iso_home, ignore_errors=True)
                shutil.copytree(home, iso_home)
                gen_home = iso_home
            env = {**env_base, "HH_KITCHEN": f"{task}:{seed}", "HH_HOME": str(gen_home), "HH_NOTE": f"fleet-g{active_gen}-{args.worker}"}
            logf = open(out_dir / f"g{active_gen}-{task}-{seed}.txt", "w")
            p = subprocess.Popen(
                [args.py, "-W", "ignore", str(tower_dir / "tower.py")],
                cwd=tower_dir,
                env=env,
                stdout=logf,
                stderr=subprocess.STDOUT,
            )
            live.append((p, task, seed, time.time(), logf))
            print(f"[{args.worker}] LAUNCH g{active_gen} {task}:{seed} (active={len(live)}, rem={len(todo)})", flush=True)
            time.sleep(1.5)
        time.sleep(1.0)

    print(f"[{args.worker}] batch finished: {done}/{total}", flush=True)

if __name__ == "__main__":
    main()
