"""The whole stack in one kitchen, for the C harness (body `stack` in recursive-hh/src/kitchen.c, same two pipes as server.py):
  task level    a live LLM reads the instruction and the scene (never the task's source, never the success check) and writes the steps, and is asked again when they are done or stuck
  skill level   a live LLM gets every skill that failed, with what the body felt, and answers with something else to try
  bottom level  the C harness, 20 times a second: the skill proposes an action (w.*), the harness's reflexes decide what is sent
  HH_KITCHEN="Task:seed,..."  HH_NOTE=label  HH_MAIL=folder of letters (mail.py)  HH_STACK=ledger file"""
import contextlib, io, json, os, struct, sys, time
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, H + "/..", H + "/../body"]; os.environ.setdefault("MUJOCO_GL", "egl"); os.environ["OMP_NUM_THREADS"] = "1"
import yaml; yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
import numpy as np, mail
if os.environ.get("HH_NOMIND"): import nomind; mail.ask = nomind.ask          # LLMs off: the same letters, answered by word matching
NX = 51; ORD = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
class Pipe:
    """the C harness in the loop: every action the body wants goes up as channels, what comes down is what is done"""
    def __init__(s, i, o): s.i, s.o = os.fdopen(i, "rb", 0), os.fdopen(o, "wb", 0); s.last = np.zeros(11); s.left = 1.0; s.fails = 0; s.n = 0; s.diff = 0.0; s.b = None; s.waiting = False
    def read(s, m):
        z = b""
        while len(z) < m:
            c = s.i.read(m - len(z))
            if not c: raise EOFError
            z += c
        return z
    def look(s, w):
        from arm import log
        b = s.b; o, O = b.origin(); p, R = b.eef(); P, Q = b.target_now(); d = b.d; e = O.T @ (P - p) / .1; r = O.T @ log(Q @ R.T) / .5; h = b.held is not None; v = d.qvel[[b.m.jnt_dofadr[b.m.joint(f"mobilebase0_joint_{n}").id] for n in ("mobile_forward", "mobile_side", "mobile_yaw")]]
        slip = float(h and not b.touch(b.held["body"])); stuck = float(np.abs(s.last[7:10]).max() > .2 and np.abs(v).max() < .01)
        x = np.concatenate([e, r, [slip, stuck, s.left, s.fails / 5, float(h), b.lift_h() / .1, 0.0], w, s.last, [b.width() / .08, b.t / max(b.horizon, 1)], d.qvel[b.av], b.q() / 2.0]); assert len(x) == NX, len(x)
        return np.clip(np.nan_to_num(x), -10, 10).astype(np.float32)
    def tell(s, w, over=0.0): s.o.write(s.look(w).tobytes() + struct.pack("=2f", over, float(s.b.success)))
    def act(s, a):
        """a: the official 12 numbers the skill wants; returns the 12 numbers the harness sends"""
        w = np.asarray(a, float)[ORD]; s.tell(w)
        while True:
            op = s.read(1)
            if op == b"S": break
            s.read(12); s.tell(w)
        u = np.clip(np.frombuffer(s.read(44), np.float32).astype(float), -1, 1); s.n += 1; s.diff += float(np.abs(u - w).max() > .02); s.last = u; y = np.zeros(12); y[:11] = u; y[11] = 1; return y
def short(b, t0, n=14):
    E = [e for e in b.events if e["t"] >= t0]; return "\n".join("  " + json.dumps({k: v for k, v in e.items() if k not in ("plan_s", "k", "shadow", "elbow")}, default=lambda o: np.round(o, 2).tolist() if hasattr(o, "tolist") else str(o))[:330] for e in E[-n:])
def live(b, pipe, task_id, say):
    """plan, act, repair, look again, until the time is up"""
    from words import Scene, WORDS, MANUAL, do; from arm import Miss, Over
    S = Scene(b); lang = b.env.get_ep_meta().get("lang", ""); log = []; ask = 0; nl = [0]
    def letter(level, text):
        nl[0] += 1; b.sync(); t = time.time(); a = mail.ask(level, f"{task_id}-{nl[0]:02d}", text); say(level=level, letter=text, answer=a, waited=round(time.time() - t, 1), t=b.t); return a or {}
    def attempt(s):
        t0 = b.t; k = len(b.events)
        try: do(b, S, s); return None, ""
        except Miss as x: why = str(x)
        except (KeyError, IndexError, ValueError, StopIteration, TypeError, AttributeError) as x: why = f"{type(x).__name__}: {x}"
        ev = short(b, t0) if len(b.events) > k else ""
        try: b.recover(0)
        except Miss as x: b.note(miss="recover", why=str(x)[:100])
        pipe.fails += 1; return why[:300], ev
    while ask < 7 and b.t < .93 * b.horizon:
        ask += 1; now = f"time used {b.t} of {b.horizon} ticks (20 per second)"
        a = letter("task", f"INSTRUCTION: {lang}\n{now}\n\n{S.tell()}\n\n" + ("SO FAR:\n" + "\n".join(log[-14:]) + "\nThe job is not finished yet, or you would not get this letter. Look at the scene as it is now, think about what the instruction really asks (every part of it, the exact places, hands clear, doors), and give the steps that are still missing.\n" if log else ""))
        steps = a.get("steps") or []
        if a.get("give_up"): return log
        if not steps: b.wait(20)
        todo = list(steps); n0 = max(len(todo), 1)
        while todo:
            s = todo.pop(0); pipe.left = len(todo) / n0; why, ev = attempt(s)
            if why is None: log.append(f"done: {json.dumps(s)}"); continue
            log.append(f"FAILED: {json.dumps(s)} because {why[:160]}"); fixed = False
            for k in range(2):
                r = letter("skill", f"INSTRUCTION of the whole job: {lang}\ntime used {b.t} of {b.horizon} ticks\nFAILED STEP: {json.dumps(s)}\nREASON: {why}\nWHAT HAPPENED:\n{ev}\nSTEPS STILL TO COME: {json.dumps(todo)}\n\n{S.tell()}\n")
                alt = r.get("steps") or []
                if not alt: break
                for x in alt:
                    why, ev = attempt(x); log.append((f"repair done: {json.dumps(x)}" if why is None else f"repair FAILED: {json.dumps(x)} because {why[:160]}"))
                    if why is not None: s = x; break
                if why is None: fixed = True; break
            if not fixed: break                         # over to the task level, with the scene as it is now
        b.settle()
    return log
def main():
    pipe = Pipe(int(sys.argv[1]), int(sys.argv[2])); jobs = [j.split(":") for j in os.environ["HH_KITCHEN"].split(",")]; task, seed = jobs[int(sys.argv[3]) % len(jobs)]; seed = int(seed)
    import run; keep = run.slot(); t0 = time.time()
    with contextlib.redirect_stdout(io.StringIO()): import robocasa; from robocasa.utils.env_utils import create_env; from robocasa.utils.dataset_registry_utils import get_task_horizon; import mind; from arm import Over, Miss
    env = create_env(task, split="pretrain", seed=seed); env.use_camera_obs = False; env.has_offscreen_renderer = False; env.reset(); b = mind.make(env, get_task_horizon(task), None, seed); pipe.b = b; note = os.environ.get("HH_NOTE", "try"); talk = []; end = "done"; log = []
    if pipe.read(1) != b"R": raise SystemExit("the harness should start with a reset")
    pipe.read(12); b.via = pipe.act; start = bool(env._check_success())
    try: b.wait(8); log = live(b, pipe, f"{note}-{task}-{seed}", lambda **k: talk.append(k)); end = "out of ideas"
    except Over: end = "over"
    except Miss as x: end = f"miss: {x}"
    except EOFError: end = "the harness hung up"
    except Exception as x: import traceback; end = f"error: {type(x).__name__}: {x} " + traceback.format_exc()[-500:]
    r = dict(task=task, seed=seed, note=note, success=bool(b.success) and not start, true_at_start=start, steps=b.t, horizon=b.horizon, letters=len(talk), task_letters=sum(x["level"] == "task" for x in talk), skill_letters=sum(x["level"] == "skill" for x in talk), first_plan=bool(b.success) and len(talk) == 1, ticks_through_harness=pipe.n, ticks_changed_by_harness=pipe.diff, end=end, lang=env.get_ep_meta().get("lang", ""), layout=int(env.layout_id), style=int(env.style_id), real_s=round(time.time() - t0), at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    import fcntl; f = open(os.environ.get("HH_STACK", H + "/stack-ledger.jsonl"), "a"); fcntl.flock(f, 2); f.write(json.dumps(r) + "\n"); f.close()
    d = os.environ.get("HH_TALK", "/tmp/hhtalk"); os.makedirs(d, exist_ok=True); json.dump(dict(r, talk=talk, log=log, events=b.events[-200:]), open(f"{d}/{note}-{task}-{seed}.json", "w"), default=str, indent=1)
    b.via = None
    try:
        pipe.tell(np.zeros(11), 1.0)
        while True:
            op = pipe.read(1); pipe.read(12 if op == b"R" else 44); pipe.tell(np.zeros(11), 1.0)
    except (EOFError, BrokenPipeError): os._exit(0)
if __name__ == "__main__": main()
