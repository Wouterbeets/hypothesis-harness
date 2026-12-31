"""One RoboCasa kitchen as a world for the C harness (experiments/recursive-hh/src/kitchen.c talks to this over two pipes).
Request: one byte op, then floats. 'R' seed noise -> state; 'S' 10 actions -> state. Reply: NX floats, then dead, solved.
One tick is one official 20 Hz action. The harness is told where the part to move is, like the planned body.
  HH_KITCHEN="Task:seed,Task:seed"  which kitchens (each process takes the next one)   HH_SCORE=file  official results, one line per episode"""
import contextlib, io, json, os, struct, sys, time
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H + "/..", H + "/../body"]
os.environ.setdefault("MUJOCO_GL", "egl"); os.environ["OMP_NUM_THREADS"] = "1"
import yaml; yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
import numpy as np, mujoco
NV, NX = 18, 51                          # channels a goal may mention, all channels (the harness adds 4 more)
class Part:
    """the thing to move: which joint, which way, and where the hand should push or pull"""
    def __init__(s, b, task):
        import mind; e = b.env; s.b = b; s.pull = False; J = lambda fx, k, to: (lambda x: (x[0], x[1 + to]))(b.joints(fx, k)[0])
        s.done = lambda: False; s.button = None
        if task == "CloseFridge": s.n, s.goal = J(e.fxtr, None, 0)
        elif task == "OpenCabinet": s.n, s.goal = J(e.fxtr, None, 1); s.pull = True
        elif task == "CloseToasterOvenDoor": s.n, s.goal = J(e.toaster_oven, None, 0)
        elif task == "OpenDrawer": s.n, s.goal = J(e.drawer, None, 1); s.pull = True
        elif task == "TurnOnSinkFaucet": s.n, s.goal = f"{e.sink.naming_prefix}handle_joint", 1.0
        elif task == "TurnOffStove": s.n = f"{e.stove.naming_prefix}knob_{e.knob}_joint"; v = b.jval(b.jid(s.n)); s.goal = 2 * np.pi * round(v / (2 * np.pi))
        elif task == "TurnOnElectricKettle": k = e.electric_kettle; s.n, s.goal = J(k, [k._joint_names["switch"]], 1)
        elif task == "OpenStandMixerHead": k = e.stand_mixer; s.n, s.goal = J(k, [k._joint_names["head"]], 1)
        elif task == "SlideDishwasherRack":
            d = e.dishwasher; s.n = [x for x in (b.m.joint(i).name for i in range(b.m.njnt)) if x.startswith(d.naming_prefix) and "rack" in x][-1]; lo, hi = b.m.jnt_range[b.jid(s.n)]; s.goal = hi if e.should_pull else lo; s.pull = bool(e.should_pull)
        elif task == "TurnOnMicrowave": s.button = b.m.geom(f"{e.microwave.name}_start_button").id; s.n = None
        else: raise SystemExit(f"{task}: not a one-part task")
        if s.n is None: return
        s.j = b.jid(s.n); lo, hi = b.m.jnt_range[s.j]; s.v0 = b.jval(s.j); s.span = max(abs(s.goal - s.v0), 1e-3)
        g = b.part(s.j); h = [x for x in g if "handle" in (b.m.geom(x).name or "") + b.m.body(b.m.geom_bodyid[x]).name]; P, N = b.points(b.m.jnt_bodyid[s.j], h or g)
        sg = np.sign(s.goal - s.v0) or 1; V = b.arm_of(s.j, P) * sg; r = np.linalg.norm(V, axis=1); U = V / np.maximum(r, 1e-9)[:, None]
        q = r / r.max() + (-.6 if not s.pull else .6) * (N * U).sum(1)     # far from the hinge, on the face one can push
        k = int(q.argmax()); B = b.m.jnt_bodyid[s.j]; R = b.d.xmat[B].reshape(3, 3); s.B = B; s.local = R.T @ (P[k] - b.d.xpos[B]); s.sg = sg
    def see(s):
        """(how much is left 0..1, joint speed, target point, direction it must go)"""
        b = s.b
        if s.button is not None:
            p = b.d.geom_xpos[s.button].copy(); f = b.env.microwave; a = b.facing(f); return float(not f.get_state()["turned_on"]), 0.0, p, np.array([np.cos(a), np.sin(a), 0])
        p = b.d.xpos[s.B] + b.d.xmat[s.B].reshape(3, 3) @ s.local; u = b.arm_of(s.j, p[None])[0] * s.sg; u = u / max(np.linalg.norm(u), 1e-9)
        return abs(s.goal - b.jval(s.j)) / s.span, float(b.d.qvel[b.m.jnt_dofadr[s.j]]) * s.sg / s.span, p, u
class Kitchen:
    def __init__(s, task, seed, split="pretrain"):
        with contextlib.redirect_stdout(io.StringIO()):
            import robocasa; from robocasa.utils.env_utils import create_env; from robocasa.utils.dataset_registry_utils import get_task_horizon; import mind
            s.task, s.seed = task, seed; env = create_env(task, split=split, seed=seed); env.use_camera_obs = False; env.has_offscreen_renderer = False; env.reset()
        s.env = env; s.horizon = get_task_horizon(task); s.b = mind.make(env, 10**9, None, seed); s.last = np.zeros(10); z = np.zeros(12); z[6] = 1; z[11] = 1
        for _ in range(8): env.step(z)
        s.part = Part(s.b, task); s.keep = (env.sim.data.qpos.copy(), env.sim.data.qvel.copy(), env.sim.data.act.copy()); s.t = 0; s.ok = False; s.first = True
    def reset(s, seed, noise):
        e = s.env; r = np.random.default_rng(seed); s.t = 0; s.ok = False; s.last[:] = 0
        if noise > 0 or not s.first:
            q = s.keep[0].copy(); q[s.b.aq] += .08 * noise * r.normal(size=7); q[s.b.bq[:2]] += .03 * noise * r.normal(size=2); q[s.b.bq[2]] += .05 * noise * r.normal()
            if s.part.n and noise > 0 and r.random() < .5: a = s.b.m.jnt_qposadr[s.part.j]; q[a] += (s.part.goal - q[a]) * .8 * r.random()
            e.sim.data.qpos[:] = q; e.sim.data.qvel[:] = 0; e.sim.data.act[:] = s.keep[2]; e.sim.forward(); e.robots[0].composite_controller.update_state(); e.robots[0].composite_controller.reset(); e.timestep = 0; e.done = False
        s.first = False; return s.look()
    def step(s, a):
        a = np.clip(np.nan_to_num(a), -1, 1); x = np.zeros(12); x[:6] = a[:6]; x[6] = 1 if a[9] > 0 else -1; x[7:10] = a[6:9]; x[11] = 1; x[7:10] = np.where(abs(x[7:10]) < .05, 0, x[7:10] + .2 * np.sign(x[7:10]))
        s.env.done = False; s.env.step(x); s.t += 1; s.last = a.copy()
        if s.t <= s.horizon and s.env._check_success(): s.ok = True
        return s.look()
    def look(s):
        b = s.b; d = b.d; o, O = b.origin(); p, R = b.eef(); left, speed, q, u = s.part.see(); D = O.T @ (q - p); U = O.T @ u
        z = R[:, 2]; aim = u if abs(u[2]) < .9 else np.array([0, 0, -1.0]) if u[2] < 0 else np.array([O[0, 0], O[1, 0], 0.0])
        if s.part.pull: aim = -u
        A = O.T @ np.cross(z, aim); side = D - U * (D @ U); near = 1.0 if np.linalg.norm(side) < .035 and -.02 < D @ U < .14 and abs(z @ aim) > .85 and z @ aim > 0 else 0.0
        b_ = b.base(); c0 = s.b.b0
        x = np.concatenate([[left, speed], D / .1, A / .5, [near], (b.q() - b.q0) / .5, [(b.lift_h()) / .1, 0.0],       # 18 a goal may mention; `down` stays 0: nothing breaks here
             U, d.qvel[b.av] / 1.0, O.T @ (d.site_xpos[b.site] - o) / .5, d.qvel[[b.m.jnt_dofadr[b.m.joint(f'mobilebase0_joint_{n}').id] for n in ('mobile_forward', 'mobile_side', 'mobile_yaw')]] / .3, s.last, [b.width() / .08, float(any(True for g, h in d.contact.geom[:d.ncon] if b.hand[g] != b.hand[h] and not (b.robot[g] and b.robot[h]))), float(s.ok), s.t * .05 / 10, s.task.startswith(("Open",)) * 1.0, float(s.part.pull), 0.0]])
        assert len(x) == NX, len(x); return np.clip(x, -10, 10).astype(np.float32)
def main():
    inp, out = os.fdopen(int(sys.argv[1]), "rb", 0), os.fdopen(int(sys.argv[2]), "wb", 0); k = int(sys.argv[3])
    jobs = [j.split(":") for j in os.environ["HH_KITCHEN"].split(",")]; task, seed = jobs[k % len(jobs)]
    import run; keep = run.slot(); w = Kitchen(task, int(seed), os.environ.get("HH_SPLIT", "pretrain")); log = os.environ.get("HH_SCORE"); n = 0
    def told():
        if log and w.t:
            with open(log, "a") as f: f.write(json.dumps(dict(task=task, seed=int(seed), episode=n, success=w.ok, steps=w.t, left=round(w.part.see()[0], 3), layout=int(w.env.layout_id), style=int(w.env.style_id), at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))) + "\n")
    def read(m):
        z = b""
        while len(z) < m:
            c = inp.read(m - len(z))
            if not c: told(); os._exit(0)
            z += c
        return z
    while True:
        op = read(1)
        if op == b"R": told(); n += w.t > 0; s, noise = struct.unpack("=Qf", read(12)); x = w.reset(s, noise)
        else: x = w.step(np.frombuffer(read(40), np.float32))
        out.write(x.tobytes() + struct.pack("=2f", 0.0, float(w.ok)))
if __name__ == "__main__": main()
