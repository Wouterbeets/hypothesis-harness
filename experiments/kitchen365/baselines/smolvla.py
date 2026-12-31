#!/usr/bin/env python3
"""Baselines on RoboCasa365 atomic_seen: a published policy (lerobot/smolvla_robocasa), and two trivial ones, "still" and "random".
  /home/user/vla/venv/bin/python smolvla.py --contestant smolvla|still|random [--seeds 0,1,2] [--tasks A,B] [--split pretrain] [--film DIR]
One process per episode, one at a time. Every finished episode is one line in results.jsonl; episodes already there are skipped.
Mapping follows LeRobot v0.6.1 envs/robocasa.py and robocasa wrappers/gym_wrapper.py (PandaOmronKeyConverter):
  state 16 = base pos 3, base quat 4, base->hand pos 3, base->hand quat 4, fingers 2
  action 12 = base motion 4 (x, y, yaw, lift), base mode 1, hand pos 3, hand rot 3, gripper 1; mode and gripper become +-1 at threshold 0.5"""
import argparse, fcntl, json, os, subprocess, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; OUT = Path(os.environ.get("RESULTS", H / "results.jsonl"))
MODEL = Path(os.environ.get("SMOLVLA", "/home/user/vla/model")); DEV = os.environ.get("DEVICE", "cpu"); REVISION = "f7af588d11e30b0069f200792fb285904b74c80b"
NEED = ("model.safetensors", "policy_preprocessor_step_5_normalizer_processor.safetensors", "policy_postprocessor_step_0_unnormalizer_processor.safetensors")
CAMS = ("robot0_agentview_left", "robot0_agentview_right", "robot0_eye_in_hand")   # the checkpoint's own preprocessor renames them camera1, 2, 3

def slot():
    """the machine-wide limit of run.py: same files, same lock"""
    d = Path("/tmp/kitchen365"); d.mkdir(exist_ok=True)
    while True:
        for i in range(int(os.environ.get("SLOTS", 4))):
            f = open(d / f"slot{i}", "w")
            try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return f
            except OSError: f.close()
        time.sleep(.5)

def room(gb):
    """four workers share 15 GB: wait until there is space, so that nobody's run gets killed"""
    while int(next(l for l in open("/proc/meminfo") if l.startswith("MemAvailable")).split()[1]) < gb * 2**20: time.sleep(2)

def cameras(env, on):
    clock = env._observables["robot0_base_pos"]
    for o in env._observables.values():
        if o.name.endswith(("_image", "_depth")) and o.is_enabled() != on:
            o.set_enabled(on); o.set_active(on)
            # set_enabled restarts the sensor's clock, which would give pictures 48 ms old (or black): take the clock of a sensor that never stopped
            o._sampled, o._time_since_last_sample = clock._sampled, clock._time_since_last_sample

def to_env(env, flat):
    """LeRobot's flat 12 numbers -> the env's own order, exactly as RoboCasaGymEnv.step does it"""
    import numpy as np
    from robocasa.wrappers.gym_wrapper import PandaOmronKeyConverter as K
    parts = K.unmap_action({"action.base_motion": flat[0:4], "action.control_mode": flat[4:5], "action.end_effector_position": flat[5:8],
                            "action.end_effector_rotation": flat[8:11], "action.gripper_close": flat[11:12]})
    cc = env.robots[0].composite_controller; a = np.zeros(env.action_dim)
    for name in cc.part_controllers: i, j = cc._action_split_indexes[name]; a[i:j] = parts.pop(f"robot0_{name}")
    a[-1] = parts.pop("robot0_base_mode"); assert not parts, parts
    return a

class Still:
    every = 0
    def act(self, env, obs): import numpy as np; return np.zeros(env.action_dim)
class Random:
    """robocasa's run_random_rollouts: everything uniform in -1..1, base motion zero"""
    every = 0
    def __init__(self, seed): import numpy as np; self.rng = np.random.default_rng(seed)
    def act(self, env, obs): a = self.rng.uniform(-1, 1, 12); a[0:4] = 0; return to_env(env, a)
class SmolVLA:
    def __init__(self, seed):
        import torch; torch.set_num_threads(int(os.environ.get("THREADS", 2))); torch.manual_seed(seed)
        from lerobot.configs.policies import PreTrainedConfig
        from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
        from lerobot.policies.factory import make_pre_post_processors
        c = PreTrainedConfig.from_pretrained(MODEL); c.device = DEV
        c.load_vlm_weights = False   # the checkpoint holds the whole network; strict=True below proves nothing is missing
        self.p = SmolVLAPolicy.from_pretrained(MODEL, config=c, strict=True).eval()
        self.pre, self.post = make_pre_post_processors(c, pretrained_path=str(MODEL), preprocessor_overrides={"device_processor": {"device": DEV}})
        self.lang = None; self.every = c.n_action_steps; self.torch = torch; self.think = 0.0; self.p.reset()
    def act(self, env, obs):
        import numpy as np
        from lerobot.envs.utils import preprocess_observation
        if not self.p._queues["action"]:   # new chunk: the only moment pictures are looked at
            t = time.time()
            state = np.concatenate([obs[k] for k in ("robot0_base_pos", "robot0_base_quat", "robot0_base_to_eef_pos", "robot0_base_to_eef_quat", "robot0_gripper_qpos")]).astype(np.float32)
            b = preprocess_observation({"pixels": {k: obs[k + "_image"][::-1].copy() for k in CAMS}, "agent_pos": state}); b["task"] = [self.lang]
            with self.torch.inference_mode(): x = self.p.select_action(self.pre(b))
            self.think += time.time() - t
        else: x = self.p._queues["action"].popleft()   # what select_action does between chunks, without needing pictures
        return to_env(env, self.post(x)[0].float().cpu().numpy().astype(np.float64))

def make(task, seed, split):
    os.environ.setdefault("MUJOCO_GL", "egl")
    import yaml; yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        import robocasa; from robocasa.utils.env_utils import create_env; from robocasa.utils.dataset_registry_utils import get_task_horizon
    env = create_env(task, split=split, seed=seed, camera_widths=256, camera_heights=256)
    return env, env.reset(), get_task_horizon(task)

def one(a, task, seed):
    open("/proc/self/oom_score_adj", "w").write("1000")   # if memory runs out, this run dies first, not a neighbour's
    keep = [slot()] + ([slot()] if a.contestant == "smolvla" else [])   # policy + kitchen weigh as much as two kitchens
    room(7 if a.contestant == "smolvla" else 4.5); t0 = time.time()
    p = Still() if a.contestant == "still" else Random(seed) if a.contestant == "random" else SmolVLA(seed)   # before the kitchen: loading needs memory twice
    env, obs, H_ = make(task, seed, a.split); lang = p.lang = env.get_ep_meta().get("lang", "")
    load = time.time() - t0; t1 = time.time(); film = []; n = 0; ok = bool(env._check_success()); at_start = ok
    if not p.every: cameras(env, False)
    while not ok and n < H_:
        x = p.act(env, obs)
        if p.every: cameras(env, (n + 1) % p.every == 0)   # pictures are taken during the step before they are needed, as in the always-on env
        obs, *_ = env.step(x); n += 1; ok = bool(env._check_success())
        if a.film and n % 10 == 0: film.append(env.sim.render(camera_name="robot0_agentview_center", width=480, height=320)[::-1].copy())
    dt = time.time() - t1
    r = dict(contestant=a.contestant, task=task, seed=seed, split=a.split, success=ok, steps=n, horizon=H_, layout=int(env.layout_id), style=int(env.style_id), seconds=round(dt, 1), at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), load_s=round(load, 1), lang=lang)
    import resource; r["rss_gb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 1)
    if at_start: r["true_at_start"] = True
    if p.every: r.update(model="lerobot/smolvla_robocasa@" + REVISION[:12], chunk=p.every, think_s=round(p.think, 1))
    if film: import imageio; Path(a.film).mkdir(parents=True, exist_ok=True); imageio.mimsave(f"{a.film}/{a.contestant}-{task}-{seed}.gif", film, duration=150)
    with open(OUT, "a") as f: fcntl.flock(f, 2); f.write(json.dumps(r) + "\n")
    print(json.dumps(r), flush=True)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--contestant", required=True, choices=("smolvla", "still", "random")); ap.add_argument("--seeds", default="0,1,2"); ap.add_argument("--tasks", default="atomic_seen")
    ap.add_argument("--split", default="pretrain"); ap.add_argument("--film", default=""); ap.add_argument("--one", action="store_true")
    a = ap.parse_args(); os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
    if a.contestant == "smolvla" and (gone := [f for f in NEED if not (MODEL / f).exists()]):
        sys.exit(f"no scores without the real weights. Missing in {MODEL}: {gone}\nhf download lerobot/smolvla_robocasa --revision {REVISION} --local-dir {MODEL}")
    if a.one: one(a, a.tasks, int(a.seeds)); sys.stdout.flush(); os._exit(0)
    tasks = a.tasks.split(",")
    if a.tasks == "atomic_seen":
        tasks = json.loads(subprocess.run([sys.executable, "-W", "ignore", "-c", "from robocasa.utils.dataset_registry import TASK_SET_REGISTRY as T; import json; print('@' + json.dumps(list(T['atomic_seen'])))"], capture_output=True, text=True).stdout.split("@")[1])
    for s in a.seeds.split(","):
        for t in tasks:
            done = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
            if any((d["contestant"], d["task"], d["seed"], d["split"]) == (a.contestant, t, int(s), a.split) for d in done): continue
            q = subprocess.run([sys.executable, "-W", "ignore", __file__, "--one", "--contestant", a.contestant, "--tasks", t, "--seeds", s, "--split", a.split, "--film", a.film], stderr=subprocess.PIPE, text=True)
            if q.returncode: print("CRASH", t, s, q.returncode, q.stderr[-1500:], flush=True)
