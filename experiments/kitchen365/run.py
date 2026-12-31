#!/usr/bin/env python3
"""Attempts at RoboCasa365 tasks. Every attempt is appended to the ledger, first tries included, and nothing is ever removed.
  run.py --tasks A,B --seeds 0-4 [--split pretrain] [--note why] [--film DIR] [--jobs 3]"""
import argparse, fcntl, glob, hashlib, json, os, subprocess, sys, time, traceback
from pathlib import Path
H = Path(__file__).resolve().parent; LEDGER = Path(os.environ.get("LEDGER", H / "ledger.jsonl"))
def sha(): return hashlib.sha256(b"".join(p.read_bytes() for p in sorted((H / "body").glob("*.py")))).hexdigest()[:10]
def seeds(x):
    o = []
    for p in x.split(","): a, _, b = p.partition("-"); o += range(int(a), int(b or a) + 1)
    return o
def slot():
    """at most SLOTS episodes at once on this machine, whoever starts them (3 to 4 GB each)"""
    d = Path("/tmp/kitchen365"); d.mkdir(exist_ok=True)
    while True:
        for i in range(int(os.environ.get("SLOTS", 4))):
            f = open(d / f"slot{i}", "w")
            try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return f
            except OSError: f.close()
        time.sleep(.5)
def one(a, task, seed):
    keep = slot()
    os.environ.setdefault("MUJOCO_GL", "egl"); sys.path.insert(0, str(H / "body"))
    import yaml; yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
    import numpy as np, contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        import robocasa; from robocasa.utils.env_utils import create_env; from robocasa.utils.dataset_registry_utils import get_task_horizon
    import mind; from arm import Over, Miss
    body_sha = sha(); t0 = time.time()
    env = create_env(task, split=a.split, seed=seed, **({} if a.film else {}))
    env.use_camera_obs = False; env.has_offscreen_renderer = False
    env.reset(); H_ = get_task_horizon(task); film = None; frames = []
    if a.film:
        import mujoco, imageio
        rd = mujoco.Renderer(env.sim.model._model, 360, 640); cam = env.sim.model.camera_name2id("robot0_agentview_center")
        def film(s):
            if s.t % 4 == 0: rd.update_scene(env.sim.data._data, camera=cam); frames.append(rd.render().copy())
    load = time.time() - t0; r = dict(task=task, seed=seed, split=a.split, layout=int(env.layout_id), style=int(env.style_id), lang=env.get_ep_meta().get("lang", ""), horizon=H_, body=body_sha, note=a.note)
    b = mind.make(env, H_, film, seed); t1 = time.time(); end = "done"
    try:
        if env._check_success(): end = "true at start"      # nothing was done: never counted as a win
        else: mind.act(b, task)
    except Over: end = "over"
    except Miss as e: end = f"miss: {e}"
    except Exception as e: end = f"error: {type(e).__name__}: {e}"; r["trace"] = traceback.format_exc()[-900:]
    import resource; r["rss_gb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 1)
    r.update(success=bool(b.success), steps=b.t, end=end, events=b.events[-60:], real_s=round(time.time() - t1, 1), load_s=round(load, 1), at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    if a.film and frames: Path(a.film).mkdir(parents=True, exist_ok=True); imageio.mimsave(f"{a.film}/{task}-{seed}-{'ok' if b.success else 'no'}.mp4", frames, fps=10, macro_block_size=8)
    with open(LEDGER, "a") as f: fcntl.flock(f, 2); f.write(json.dumps(r, default=str) + "\n")
    print(json.dumps({k: r[k] for k in ("task", "seed", "success", "steps", "end", "real_s", "rss_gb")}), flush=True)
    if a.verbose: print(r["lang"]); [print("  ", e) for e in b.events]; print(r.get("trace", ""))
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--tasks", required=True); ap.add_argument("--seeds", default="0"); ap.add_argument("--split", default="pretrain")
    ap.add_argument("--note", default=""); ap.add_argument("--film", default=""); ap.add_argument("--jobs", type=int, default=1); ap.add_argument("--sweep", action="store_true"); ap.add_argument("--limit", type=float, default=1500, help="seconds of computer time per attempt"); ap.add_argument("--one", action="store_true"); ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(); os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
    if a.one: one(a, a.tasks, int(a.seeds)); sys.stdout.flush(); os._exit(0)
    tasks = json.loads((H / "sample30.json").read_text()) if a.tasks == "sample30" else a.tasks.split(",")
    if a.tasks in ("target50", "atomic_seen", "composite_seen", "composite_unseen", "pretrain300"):
        tasks = json.loads(subprocess.run([sys.executable, "-c", f"from robocasa.utils.dataset_registry import TASK_SET_REGISTRY as T; import json; print('@'+json.dumps(T['{a.tasks}']))"], capture_output=True, text=True).stdout.split("@")[1])
    todo = [(t, s) for s in seeds(a.seeds) for t in tasks]; live = []; again = set()
    if a.sweep:                         # every task gets its own kitchens: seed 2000 + 100 * its place in the 50 + k, never used for practice
        order = json.loads((H / "target50.json").read_text()) + [None] * 50 + json.loads((H / "sample30.json").read_text()); todo = [(t, 2000 + 100 * order.index(t) + s) for t, s in todo]
        have = {(r["task"], r["seed"]) for r in map(json.loads, open(LEDGER)) if r["note"] == a.note and not r["end"].startswith("died")}; todo = [x for x in todo if x not in have]
    while todo or live:
        for p in live:
            if p.poll() is None and time.time() - p.t0 > a.limit: p.kill(); p.slow = True; p.wait()
            if p.poll():                # no result was written: say so, and give a crash (not a slow run) one more go
                r = dict(task=p.job[0], seed=p.job[1], split=a.split, body=sha(), note=a.note, success=False, steps=0, end="too slow" if p.slow else f"died ({p.returncode})", events=[], at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
                with open(LEDGER, "a") as f: fcntl.flock(f, 2); f.write(json.dumps(r) + "\n")
                print(json.dumps(r), flush=True)
                if not p.slow and p.job not in again: again.add(p.job); todo.append(p.job)
        live = [p for p in live if p.poll() is None]
        while todo and len(live) < a.jobs:
            t, s = todo.pop(0); live.append(subprocess.Popen([sys.executable, "-W", "ignore", __file__, "--one", "--tasks", t, "--seeds", str(s), "--split", a.split, "--note", a.note, "--film", a.film] + (["-v"] if a.verbose else []), stderr=subprocess.DEVNULL if not a.verbose else None)); live[-1].job = (t, s); live[-1].t0 = time.time(); live[-1].slow = False
        time.sleep(.3)
