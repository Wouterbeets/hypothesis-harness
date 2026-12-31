"""PandaOmron body for RoboCasa365: planning in a scratch copy of the CURRENT state (kinematics and contacts only, no
physics rehearsal), acting only through the benchmark's own 12-number action at 20 Hz.
Told the positions: object and fixture poses are read from the simulator, not from cameras."""
import heapq, time
import numpy as np, mujoco
from scipy.spatial.transform import Rotation as Rot

class Over(Exception): pass          # the episode ended (success or horizon)
class Miss(Exception): pass          # a reflex lost its bet

def exp(w): return Rot.from_rotvec(w).as_matrix()
def log(R): return Rot.from_matrix(R).as_rotvec()
def rz(a): c, s = np.cos(a), np.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
def wrap(a): return (a + np.pi) % (2 * np.pi) - np.pi
def frame(z, y):                      # gripper axes: z out of the hand, y the closing direction (the fingers slide along the x axis of the grip site)
    z = z / np.linalg.norm(z); y = y - z * (y @ z); y /= np.linalg.norm(y); return np.stack([y, np.cross(z, y), z], 1)

class Body:
    def __init__(s, env, horizon, on_step=None, seed=0):
        s.env, s.horizon, s.t, s.success, s.on_step = env, horizon, 0, False, on_step
        s.rng = np.random.default_rng(seed); s.events = []
        s.m, s.d = env.sim.model._model, env.sim.data._data
        m = s.m
        s.site = m.site("gripper0_right_grip_site").id; s.org = m.site("robot0_right_center").id
        s.bb = m.body("mobilebase0_base").id
        J = lambda n: m.joint(n)
        s.aq = np.array([J(f"robot0_joint{i}").qposadr[0] for i in range(1, 8)]); s.av = np.array([J(f"robot0_joint{i}").dofadr[0] for i in range(1, 8)])
        s.bq = np.array([J(f"mobilebase0_joint_{n}").qposadr[0] for n in ("mobile_forward", "mobile_side", "mobile_yaw", "torso_height")])
        s.fq = np.array([J(f"gripper0_right_finger_joint{i}").qposadr[0] for i in (1, 2)])
        s.lo, s.hi = m.jnt_range[[J(f"robot0_joint{i}").id for i in range(1, 8)]].T; s.lo = s.lo + .05; s.hi = s.hi - .05
        s.q0 = np.array(env.robots[0].init_qpos)
        s.ctl = env.robots[0].composite_controller.part_controllers["right"]
        s.via = None; s.grip = -1.0; s.held = None; s.tip = .35; s.tight = None; s.look = None
        # scratch model: only robot-vs-world contacts, with a margin
        import copy
        s.m2 = m2 = copy.copy(m); s.d2 = mujoco.MjData(m2)
        name = lambda b: m.body(b).name
        rb = np.array([name(b).startswith(("robot0", "gripper0", "mobilebase0")) for b in range(m.nbody)])
        s.robot = rb[m.geom_bodyid]; on = (m.geom_contype != 0) | (m.geom_conaffinity != 0); s.on = on
        s.hand = np.array([name(b).startswith("gripper0") or name(b) == "robot0_right_hand" for b in m.geom_bodyid])
        s.basegeom = np.array([name(b).startswith("mobilebase0") for b in m.geom_bodyid])
        m2.geom_contype[:] = np.where(on, np.where(s.robot, 1, 2), 0); m2.geom_conaffinity[:] = np.where(on & s.robot, 2, 0)
        m2.geom_margin[:] = 0; m2.geom_gap[:] = 0; m2.geom_margin[on & s.robot] = .035
        m2.geom_matid[:] = -1; m2.geom_rgba[:, 3] = on      # rays see what can be touched
        s.floor = np.array(["floor" in (m.geom(g).name or "") for g in range(m.ngeom)]); m2.geom_contype[s.floor] = 0
        s.root = np.array([m.body_rootid[b] for b in range(m.nbody)])
        s.sync(); s.p0, s.y0 = s.base()[:2], s.base()[2]
        s.b0 = s.d.qpos[s.bq[:3]].copy(); s.home = s.eef_local()
    # ---- reading the body
    def base(s): R = s.d.xmat[s.bb].reshape(3, 3); return np.array([*s.d.xpos[s.bb][:2], np.arctan2(R[1, 0], R[0, 0])])
    def lift_h(s): return float(s.d.qpos[s.bq[3]])
    def base4(s): return np.array([*s.base(), s.lift_h()])
    def eef(s): return s.d.site_xpos[s.site].copy(), s.d.site_xmat[s.site].reshape(3, 3).copy()
    def origin(s): return s.d.site_xpos[s.org].copy(), s.d.site_xmat[s.org].reshape(3, 3).copy()
    def eef_local(s): p, R = s.eef(); o, O = s.origin(); return O.T @ (p - o), O.T @ R
    def width(s): return float(abs(s.d.qpos[s.fq]).sum())
    def q(s): return s.d.qpos[s.aq].copy()
    def bodypos(s, n): return s.d.body(n).xpos.copy()
    def snap(s, tag):
        """debug picture of the hand from two sides (only when SNAP names a folder)"""
        import os
        if not os.environ.get("SNAP"): return
        import imageio
        r = mujoco.Renderer(s.m, 380, 500); o = []
        for az in (50, -50):
            c = mujoco.MjvCamera(); c.lookat[:] = s.eef()[0]; c.distance = .55; c.elevation = -20; c.azimuth = np.degrees(s.base()[2]) + az
            opt = mujoco.MjvOption(); opt.geomgroup[0] = 0; r.update_scene(s.d, camera=c, scene_option=opt); o.append(r.render().copy())
        r.close(); imageio.imwrite(f"{os.environ['SNAP']}/{type(s.env).__name__}-{s.t}-{tag}.png", np.concatenate(o, 1))
    def note(s, **k): s.events.append(dict(t=s.t, **k))
    def touching(s):
        """what the real robot, or the thing in its hand, is touching now: base and held thing first"""
        n = s.d.ncon; o = set(); h = s.root[s.held["body"]] if s.held else -1; r = s.root[s.m.geom_bodyid]; nm = lambda g: s.m.body(s.m.geom_bodyid[g]).name
        for a, b in s.d.contact.geom[:n]:
            for a, b in ((a, b), (b, a)):
                if s.robot[a] and not s.robot[b] or r[a] == h and r[b] != h and not s.robot[b]: o.add((0 if r[a] == h else 1 if s.basegeom[a] else 2 if not s.hand[a] else 3, nm(a), s.m.geom(b).name or nm(b)))
        return [x[1:] for x in sorted(o)][:4]
    # ---- acting
    def step(s, target=None, base=(0, 0, 0), torso=0.0, vmax=.05, wmax=.5):
        if s.t >= s.horizon: raise Over()
        a = np.zeros(12); a[6] = s.grip; a[7:10] = np.clip(base, -1, 1); a[10] = torso; a[11] = 1
        if target is not None:
            p, R = target; o, O = s.origin()
            if s.ctl.goal_pos is None: gp, gR = s.eef_local()
            else: gp, gR = np.array(s.ctl.goal_pos), np.array(s.ctl.goal_ori)
            dp = O.T @ (p - o) - gp; dR = log(O.T @ R @ gR.T)
            n = np.linalg.norm(dp); dp = dp * min(1, vmax / max(n, 1e-9)); w = np.linalg.norm(dR); dR = dR * min(1, wmax / max(w, 1e-9))
            a[:3], a[3:6] = np.clip(dp / .05, -1, 1), np.clip(dR / .5, -1, 1)
        s.env.step(s.via(a) if s.via else a); s.t += 1
        if s.on_step: s.on_step(s)
        if s.env._check_success(): s.success = True; raise Over()
    def wait(s, n):
        T = s.target_now()
        for _ in range(n): s.step(T)
    def target_now(s):                   # where the arm is told to be (falls back to where it is)
        if s.ctl.goal_pos is None: return s.eef()
        o, O = s.origin(); return o + O @ np.array(s.ctl.goal_pos), O @ np.array(s.ctl.goal_ori)
    def gripper(s, close, n=8):
        """close (or open) until the fingers stand still, at least n steps unless they stop sooner"""
        T = s.target_now(); s.grip = 1.0 if close else -1.0; still = 0
        for i in range(n if n < 5 else 16):
            w = s.width(); s.step(T); still = still + 1 if abs(s.width() - w) < .0008 else 0
            if i > (3 if close else 7) and still > 2: break
    def go(s, p, R=None, v=.04, tol=.01, rtol=.08, settle=12, base=None, stop=None):
        """straight line of the hand; returns the remaining distance"""
        p0, R0 = s.target_now(); R = R0 if R is None else R; w = log(R @ R0.T); L = np.linalg.norm(p - p0); A = np.linalg.norm(w); calm = 0 if not s.held else 2 if s.held["load"] else 1; v = min(v, (9, .025, .012)[calm])      # calm hands when carrying, calmer still when something lies in it
        n = max(1, int(np.ceil(max(L / v, A / (.15, .07, .04)[calm]))))
        for i in range(1, n + 1):
            f = i / n; f = f * f * (3 - 2 * f) if calm and n > 6 else f; s.step((p0 + (p - p0) * f, exp(w * f) @ R0))
            if stop and stop(): return s.err(p, R)[0]
        I = np.zeros(3); x = s.eef()[0]; still = False
        for _ in range(settle):
            e = s.err(p, R)
            if e[0] < tol and e[1] < rtol and (still or tol > .012): break
            y = s.eef()[0]; m = np.linalg.norm(y - x); x = y; still = m < .0025       # correct only the error that stays, not the lag of a moving arm
            if m < .005: I = np.clip(I + .25 * (p - y), -.025, .025)
            s.step((p + I, R))
            if stop and stop(): break
        return s.err(p, R)[0]
    def err(s, p, R): e, E = s.eef(); return np.linalg.norm(e - p), np.linalg.norm(log(R @ E.T))
    # ---- scratch kinematics
    def sync(s):
        s.d2.qpos[:] = s.d.qpos; mujoco.mj_kinematics(s.m2, s.d2); mujoco.mj_comPos(s.m2, s.d2)
    def put_base(s, b, torso=None):      # b = world (x, y, yaw)
        c0 = s.d.qpos[s.bq[:3]]; cur = s.base()
        # the base slides along axes fixed at its spawn pose; read them from the model
        if not hasattr(s, "ax"):
            ax = []
            for k in range(2):
                q = s.d2.qpos.copy(); s.d2.qpos[:] = s.d.qpos; s.d2.qpos[s.bq[k]] += 1.0; mujoco.mj_kinematics(s.m2, s.d2)
                ax.append(s.d2.xpos[s.bb][:2] - s.d.xpos[s.bb][:2]); s.d2.qpos[:] = q
            s.ax = np.linalg.inv(np.stack(ax, 1))
        s.d2.qpos[s.bq[2]] = c0[2] + wrap(b[2] - cur[2])
        s.d2.qpos[s.bq[:2]] = c0[:2]; mujoco.mj_kinematics(s.m2, s.d2)
        s.d2.qpos[s.bq[:2]] = c0[:2] + s.ax @ (np.asarray(b[:2]) - s.d2.xpos[s.bb][:2])
        if torso is None and len(b) > 3: torso = b[3]
        if torso is not None: s.d2.qpos[s.bq[3]] = torso
        mujoco.mj_kinematics(s.m2, s.d2)
    def set_q(s, q):
        s.d2.qpos[s.aq] = q; mujoco.mj_kinematics(s.m2, s.d2)
        if s.held: s._carry()
    def fk(s): return s.d2.site_xpos[s.site].copy(), s.d2.site_xmat[s.site].reshape(3, 3).copy()
    def ik(s, p, R, q=None, it=70, tol=(.004, .03), pull=.3):
        """arm IK at the scratch base pose; the elbow settles where the real controller's nullspace pull settles it"""
        q = (s.q0 if q is None else q).copy(); Jp = np.zeros((3, s.m2.nv)); Jr = np.zeros((3, s.m2.nv)); ok = False
        for k in range(it):
            s.d2.qpos[s.aq] = q; mujoco.mj_kinematics(s.m2, s.d2); mujoco.mj_comPos(s.m2, s.d2)
            if k == 0 or k == 12:
                if not hasattr(s, "_M"): s._M = np.zeros((s.m2.nv, s.m2.nv))
                mujoco.mj_crb(s.m2, s.d2); mujoco.mj_fullM(s.m2, s._M, s.d2.qM); Mi = np.linalg.inv(s._M[np.ix_(s.av, s.av)])
            c, C = s.fk(); e = np.concatenate([p - c, log(R @ C.T)]); ok = np.linalg.norm(e[:3]) < tol[0] and np.linalg.norm(e[3:]) < tol[1]
            mujoco.mj_jacSite(s.m2, s.d2, Jp, Jr, s.site); J = np.vstack([Jp[:, s.av], Jr[:, s.av]])
            JM = Mi @ J.T; P = JM @ np.linalg.inv(J @ JM + 1e-4 * np.eye(6)); nul = (s.q0 - q) - P @ (J @ (s.q0 - q))
            if ok and (pull < .1 or np.abs(nul).max() < .06): break
            e[:3] *= min(1, .15 / max(np.linalg.norm(e[:3]), 1e-9)); e[3:] *= min(1, .5 / max(np.linalg.norm(e[3:]), 1e-9))
            if k > 25 and not ok and k % 10 == 0 and np.linalg.norm(e[:3]) > .1: return None
            q = np.clip(q + np.clip(P @ e + nul * pull, -.4, .4), s.lo, s.hi)
        return (q if ok else None)
    def hits(s, q=None, ignore=None, pen=0.0):
        """robot (and carried thing) contacts in the scratch copy: list of (geom_robot, geom_world, dist)"""
        if q is not None: s.set_q(q)
        mujoco.mj_collision(s.m2, s.d2); n = s.d2.ncon
        if not n: return []
        g = s.d2.contact.geom[:n]; dist = s.d2.contact.dist[:n]; out = []
        for (a, b), x in zip(g, dist):
            if s.m2.geom_contype[a] != 1: a, b = b, a
            if x < .006 - pen and not (ignore is not None and ignore(a, b)): out.append((a, b, x))
        return out
    def free(s, q=None, ignore=None, pen=0.0): return not s.hits(q, ignore, pen)
    def why(s, q=None, ignore=None):
        return sorted({(s.m.body(s.m.geom_bodyid[a]).name, s.m.geom(b).name or s.m.body(s.m.geom_bodyid[b]).name) for a, b, _ in s.hits(q, ignore)})
    # ---- carrying
    def attach(s, body, grasp=None):
        """from now on the scratch copy moves this body with the hand; what lies in or on it comes along. grasp: pretend it is held in this pose of the hand"""
        j = s.m.body_jntadr[body]; p, R = grasp or s.eef(); P, Q = s.d.xpos[body], s.d.xmat[body].reshape(3, 3)
        s.held = dict(body=body, adr=s.m.jnt_qposadr[j], p=R.T @ (P - p), R=R.T @ Q, load=s.load(body))
        g = s.geoms(body); s.m2.geom_contype[g] = 1; s.m2.geom_conaffinity[g] = 2; s.m2.geom_margin[g] = .035
        for x in s.held["load"]: g = s.geoms(x); s.m2.geom_contype[g] = s.m2.geom_conaffinity[g] = 0
        # hand against its own load would always touch: both are "robot" now, so they never collide
    def load(s, body):
        """bodies lying in or on a thing"""
        c = s.d.contact.geom[:s.d.ncon]; r = s.root[s.m.geom_bodyid]; o = []; x0 = s.d.xpos[body]; rad = max(s.m.geom_rbound[g] + np.linalg.norm(s.d.geom_xpos[g][:2] - x0[:2]) for g in s.geoms(body))
        for b in s.env.obj_body_id.values():
            if b != body and any({r[i], r[k]} == {s.root[b], s.root[body]} for i, k in c) and np.linalg.norm(s.d.xpos[b][:2] - x0[:2]) < rad and s.d.xpos[b][2] > min(s.d.geom_xpos[g][2] for g in s.geoms(body)) - .01: o.append(b)
        return o
    def detach(s):
        if s.held:
            for x in [s.held["body"], *s.held["load"]]: g = s.geoms(x); s.m2.geom_contype[g] = 2; s.m2.geom_conaffinity[g] = 0; s.m2.geom_margin[g] = 0
            s.held = None
    def geoms(s, body): return np.where((s.root[s.m.geom_bodyid] == s.root[body]) & s.on)[0]
    def _carry(s):
        p, R = s.fk(); h = s.held; a = h["adr"]; s.d2.qpos[a:a + 3] = p + R @ h["p"]
        x = Rot.from_matrix(R @ h["R"]).as_quat(); s.d2.qpos[a + 3:a + 7] = x[[3, 0, 1, 2]]; mujoco.mj_kinematics(s.m2, s.d2)
    # ---- planning
    def rrt(s, qa, qb, ignore=None, budget=3.0, step=.12):
        t0 = time.time(); chk = lambda q: s.free(q, ignore, pen=.004) and s.level()
        def line(a, b):
            n = int(np.ceil(np.abs(b - a).max() / step)); last = a
            for i in range(1, n + 1):
                c = a + (b - a) * i / n
                if not chk(c): return last, False
                last = c
            return b, True
        if line(qa, qb)[1]: return [qa, qb]
        T = [[(qa, -1)], [(qb, -1)]]; k = 0
        while time.time() - t0 < budget:
            A, B = T[k], T[1 - k]
            r = s.rng.uniform(np.maximum(s.lo, s.q0 - 1.8), np.minimum(s.hi, s.q0 + 1.8)) if s.rng.random() > .15 else B[0][0]
            Q = np.array([x[0] for x in A]); i = int(np.argmin(((Q - r) ** 2).sum(1))); n = Q[i] + (r - Q[i]) * min(1, .6 / np.linalg.norm(r - Q[i]))
            e, _ = line(Q[i], n)
            if np.linalg.norm(e - Q[i]) > .05:
                A.append((e, i)); Q2 = np.array([x[0] for x in B]); j = int(np.argmin(((Q2 - e) ** 2).sum(1))); f, ok = line(Q2[j], e)
                if ok:
                    def back(tr, i):
                        o = []
                        while i >= 0: o.append(tr[i][0]); i = tr[i][1]
                        return o
                    pa, pb = back(A, len(A) - 1)[::-1], back(B, j); path = pa + pb
                    if k == 1: path = path[::-1]
                    for _ in range(60):          # shortcut
                        if len(path) < 3: break
                        a, b = sorted(s.rng.choice(len(path), 2, replace=False))
                        if b - a > 1 and line(path[a], path[b])[1]: path = path[:a + 1] + path[b:]
                    return path
                if np.linalg.norm(f - Q2[j]) > .05: B.append((f, j))
            k = 1 - k
        return None
    def shadow(s, path, ig):
        """where the joints would really go if only the hand is led along this path: (elbow error at the end, poses in contact)"""
        s.sync(); pts = []; n = 0; q = path[0]
        for a, b in zip(path[:-1], path[1:]):
            k = max(1, int(np.ceil(np.abs(b - a).max() / .15)))
            for i in range(1, k + 1): s.set_q(a + (b - a) * i / k); pts.append(s.fk())
        for P, Q in pts:
            x = s.ik(P, Q, q, it=12, tol=(.01, .06), pull=.03)         # the elbow follows only softly
            if x is None: n += 1; continue
            q = x; n += bool(s.hits(q, ig, pen=.006)) or not s.level(.75)
        x = s.ik(*pts[-1], q); q = q if x is None else x; return float(np.abs(q - path[-1]).max()), n
    def follow(s, path, v=.045, tol=.015, settle=15):
        """drive the hand along the planned joint path"""
        pts = []
        s.sync()
        for a, b in zip(path[:-1], path[1:]):
            n = max(1, int(np.ceil(np.abs(b - a).max() / .1)))
            for i in range(1, n + 1): s.set_q(a + (b - a) * i / n); pts.append(s.fk())
        for P, R in pts[:-1]:
            s.go(P, R, v=v, settle=0, stop=s.slipping)
            if s.slipping(): return 9
        e = s.go(*pts[-1], v=v, tol=tol, settle=settle, stop=s.slipping)
        was = 9
        for k in range(48):              # let the elbow arrive too: it is pulled softly, a second or two
            x = np.abs(s.q() - path[-1]).max()
            if s.slipping() or x < .15 or k > 12 and k % 6 == 0 and x > was - .03: break
            if k % 6 == 0: was = x
            s.step(pts[-1])
        return s.err(*pts[-1])[0]
    def level(s, cos=None):
        """in the scratch copy: something with a load must stay about level"""
        if not s.held or not s.held.get("load"): return True
        b = s.held["body"]; return float(s.d2.xmat[b].reshape(3, 3)[:, 2] @ s.d.xmat[b].reshape(3, 3)[:, 2]) > (np.cos(s.tip) if cos is None else cos)
    def brush(s, q, ig):
        """does this pose come too close to something? the pairs in s.tight (close already at one end of the way) may stay close"""
        return any(x < .002 or s.tight is not None and (a, b) not in s.tight for a, b, x in s.hits(q, ig, pen=.004 if s.tight is None else -.010))
    def walk(s, q, pts, ig):
        """would the real arm, whose elbow goes where the controller lets it, follow these hand poses freely? returns the last arm pose or None"""
        p, R = pts[0]
        for P, Q in pts[1:]:
            w = log(Q @ R.T); n = max(1, int(np.ceil(max(np.linalg.norm(P - p) / .05, np.linalg.norm(w) / .25))))
            for i in range(1, n + 1):
                k = s.ik(p + (P - p) * i / n, exp(w * i / n) @ R, q, it=12, tol=(.012, .06), pull=.03)
                if k is None or np.abs(k - q).max() > .9 or s.brush(k, ig) or not s.level(): return None
                q = k
            p, R = P, Q
        return q
    def ways(s, qa, p, R, ig, budget, qb):
        """hand poses that lead from here to there: straight, over the top, by the carrying pose, or found by growing trees; each is first walked in the scratch copy"""
        s.set_q(qa); a = s.fk(); o, O = s.d2.site_xpos[s.org].copy(), s.d2.site_xmat[s.org].reshape(3, 3).copy(); h = (o + O @ s.home[0], O @ s.home[1] if not s.held else a[1]); up = lambda x, z: np.array([x[0], x[1], max(x[2], z)])
        g = (np.asarray(p, float), R); T = [[a, g]]; zt = max(a[0][2], g[0][2])
        for d in (.08, .2): T.append([a, (up(a[0], zt + d), a[1]), (up(g[0], zt + d), R), g])
        for w in (.3, .7) if s.held else (): m = a[0] + (g[0] - a[0]) * w; T.append([a, (up(a[0], zt + .06), a[1]), (up(o + (m - o) * [.75, .75, 1], zt + .12), exp(log(R @ a[1].T) * w) @ a[1]), (up(g[0], zt + .06), R), g])
        T += [[a, (h[0], a[1]), h, g], [a, h, (up(g[0], h[0][2]), R), g]]
        for t in T:
            q = s.walk(qa, t, ig)
            if q is not None and np.abs(q - qb).max() < .5: return t[1:]
        for _ in range(3 if s.held and s.held["load"] else 0):
            path = s.rrt(qa, qb, ig, budget)
            if path is None: break
            t = []
            for x, y in zip(path[:-1], path[1:]):
                n = max(1, int(np.ceil(np.abs(y - x).max() / .15)))
                for i in range(1, n + 1): s.set_q(x + (y - x) * i / n); t.append(s.fk())
            if s.walk(qa, [a] + t, ig) is not None: return t
    def reach(s, p, R, ignore=None, v=.045, budget=3.0, q=None, tol=.015, again=True):
        """collision-free move of the hand to a pose, base still"""
        s.sync(); qa = s.q(); qb = s.ik(p, R) if q is None else q
        if qb is None: raise Miss("no arm pose")
        s.sync()
        if not s.free(qb, ignore, pen=.004): raise Miss(f"goal blocked {s.why(qb, ignore)[:3]}")
        start = {(a, b) for a, b, _ in s.hits(qa)}; x0 = s.eef()[0]
        ig = lambda a, b: (a, b) in start and (s.tight is None or np.linalg.norm(s.d2.site_xpos[s.site] - x0) < .10) or (ignore is not None and ignore(a, b))          # what it touches now it may touch on the first 10 cm only
        ends = {(a, b) for x in (qa, qb) for a, b, _ in s.hits(x, pen=-.014)}
        for s.tip, s.tight in ((.35, ends), (.35, None), (.65, None)):         # hand-made ways first, those that keep a good centimetre from everything before the others
            pts = s.ways(qa, p, R, ig, budget, qb)
            if pts or s.tight is None and not (s.held and s.held["load"]): break
        if pts:
            for P, Q in pts[:-1]:
                s.go(P, Q, v=v, settle=0, stop=s.slipping)
                if s.slipping(): break
            else: e = s.go(*pts[-1], v=v, tol=tol, settle=15, stop=s.slipping)
            for _ in range(14):              # let the elbow arrive too
                if np.abs(s.q() - qb).max() < .15 or s.slipping(): break
                s.step(pts[-1])
            e = s.err(p, R)[0]
        elif s.held and s.held["load"]: raise Miss("no level path")
        else:
            path = best = None
            # the controller follows the hand, not the joints: take a way whose shadow stays free and ends with this elbow, by the carrying pose if need be
            for via in (None, s.q0, *[s.q0 + s.rng.normal(0, .35, 7) for _ in range(6)]):
                if via is None: path = s.rrt(qa, qb, ig, budget)
                else:
                    via = np.clip(via, s.lo, s.hi); s.sync()
                    if not s.free(via, ig, pen=.004): continue
                    u = s.rrt(qa, via, ig, budget); w = u and s.rrt(via, qb, ig, budget); path = w and u + w[1:]
                if path is None: continue
                off, n = s.shadow(path, ig); c = n + 3 * (off > .5)
                if best is None or c < best[0] - (via is not None): best = (c, path, off, n)
                if best[0] == 0: break
            if best is None: raise Miss("no path")
            path = best[1]
            if best[0]: s.note(shadow=best[3], elbow=round(best[2], 2))
            if best[3] > 5 and best[2] > 1 and again: raise Miss("no path the elbow can follow")
            e = s.follow(path, v=v if not best[0] else .022, tol=tol)          # near a pose the elbow dislikes, go slowly
        if s.held and not s.touch(s.held["body"]): raise Miss("lost it on the way")
        if s.slipping():                 # something pushes on what is in the hand: stop, move off it, take the new hold as it is, plan again
            if not again: raise Miss("something pushes it out of the hand")
            s.ease_off(); return s.reach(p, R, ignore, v, budget, None, tol, again=False)
        if e > .05 and again:            # the elbow went another way than planned: plan again from here
            p0, R0 = s.eef(); s.go(p0 - R0[:, 2] * .05 + [0, 0, .03], v=.03, settle=3); return s.reach(p, R, ignore, v, budget, qb, tol, again=False)
        if e > .05: raise Miss(f"arm stopped {e:.2f} m short, touching {s.touching()}, elbow off {np.abs(s.q() - qb).max():.2f}")
        return e
    def slipping(s):
        """has the thing shifted in the hand since it was gripped? then something is pushing on it"""
        if not s.held or s.held.get("maybe"): return False
        e, E = s.eef(); return np.linalg.norm(E.T @ (s.d.xpos[s.held["body"]] - e) - s.held["p"]) > .012
    def ease_off(s):
        me = s.root[s.held["body"]]; n = np.zeros(3); r = lambda g: s.root[s.m.geom_bodyid[g]]; load = {s.root[x] for x in s.held["load"]}
        for c in s.d.contact[:s.d.ncon]:
            a, b = c.geom
            for g, h, k in ((a, b, -1), (b, a, 1)):
                if (r(g) == me or s.robot[g]) and r(h) != me and r(h) not in load and not s.robot[h]: n += k * np.asarray(c.frame[:3])          # the frame points from the first geom to the second
        e, E = s.eef(); n = n / np.linalg.norm(n) if np.linalg.norm(n) > .1 else np.array([0, 0, 1.]); s.note(ease_off=n.round(1).tolist(), touch=s.touching()[:3])
        s.go(e + n * .04, E, v=.015, settle=4); b, l = s.held["body"], s.held; p, R = s.eef(); P, Q = s.d.xpos[b], s.d.xmat[b].reshape(3, 3); l["p"], l["R"] = R.T @ (P - p), R.T @ Q
    # ---- driving
    def nav_free(s, b, pen=.003, ignore=None):
        s.put_base(b)
        if s.held: s._carry()
        return s.free(None, ignore, pen)
    def drive_path(s, goal, budget=6.0, q=None):
        """keep 3 cm from everything if possible, squeeze through only if there is no other way"""
        return s._drive_path(goal, budget=budget / 2, q=q, clear=-.024) or s._drive_path(goal, budget=budget, q=q)
    def _drive_path(s, goal, res=.08, nyaw=16, budget=6.0, q=None, clear=.004):
        cur = s.base(); t0 = time.time(); s.sync(); s.d2.qpos[s.aq] = s.q() if q is None else q; Y = 2 * np.pi / nyaw
        if not s.nav_free(goal, clear): return None
        s.put_base(cur); s._carry() if s.held else None; touch = {(a, b) for a, b, _ in s.hits(pen=clear)}; near = lambda b: (lambda a, g: (a, g) in touch) if touch and np.linalg.norm(b[:2] - cur[:2]) < .25 else None   # what it already touches must not stop it from leaving
        def straight(a, b):
            n = int(np.ceil(max(np.linalg.norm(b[:2] - a[:2]) / .04, abs(wrap(b[2] - a[2])) / .08, 1)))
            P = [np.array([*(a[:2] + (b[:2] - a[:2]) * i / n), a[2] + wrap(b[2] - a[2]) * i / n]) for i in range(1, n + 1)]; return all(s.nav_free(x, clear, near(x)) for x in P)
        if straight(cur, goal): return [goal]
        pose = lambda k: np.array([goal[0] + k[0] * res, goal[1] + k[1] * res, goal[2] + k[2] * Y])
        first = (*np.round((cur[:2] - goal[:2]) / res).astype(int), int(round(wrap(cur[2] - goal[2]) / Y)) % nyaw)
        H = lambda k: np.hypot(k[0], k[1]) * res * 2 + min(k[2], nyaw - k[2]) * Y
        seen = {first: 0.0}; par = {first: None}; Q = [(H(first), first)]; ok = {first: True}
        mv = [(i, j, 0) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j] + [(0, 0, 1), (0, 0, -1)]
        while Q and time.time() - t0 < budget:
            _, k = heapq.heappop(Q)
            if k[:2] == (0, 0) and k[2] == 0:
                P = []
                while k is not None: P.append(pose(k)); k = par[k]
                P = P[::-1]; out = []; i = 0; pts = [cur] + P
                while i < len(pts) - 1:
                    j = len(pts) - 1
                    while j > i + 1 and not straight(pts[i], pts[j]): j = i + max(1, (j - i) // 2) if j - i > 2 else i + 1
                    out.append(pts[j]); i = j
                return out
            for dx, dy, dk in mv:
                n = (k[0] + dx, k[1] + dy, (k[2] + dk) % nyaw); c = seen[k] + np.hypot(dx, dy) * res * 2 + abs(dk) * Y
                if c < seen.get(n, 1e9) - 1e-9:
                    if n not in ok: ok[n] = s.nav_free(pose(n), clear, near(pose(n)))
                    if ok[n]: seen[n] = c; par[n] = k; heapq.heappush(Q, (c + 1.3 * H(n), n))
        return None
    def drivable(s, b, budget=2.5):
        """can the base get there with the hand in its carrying pose? remembers the answer while the body stands still"""
        c = s.base(); k = (s.t, *np.round(b[:3], 2), s.held is None); M = s.__dict__.setdefault("_way", {})
        if np.linalg.norm(b[:2] - c[:2]) < .02 and abs(wrap(b[2] - c[2])) < .03: return True
        if k not in M:
            keep = s.d2.qpos.copy(); M[k] = s.drive_path(np.asarray(b[:3], float), budget=budget, q=s.tuck_pose()[2]) is not None; s.d2.qpos[:] = keep; mujoco.mj_kinematics(s.m2, s.d2)
            if not M[k]: s.__dict__.setdefault("nogo", []).append((np.asarray(b[:3], float), s.t))
        return M[k]
    def goto(s, b):
        """carry pose, drive, lift; nothing to do if already there"""
        c = s.base4()
        if np.linalg.norm(b[:2] - c[:2]) < .02 and abs(wrap(b[2] - c[2])) < .03 and (len(b) < 4 or abs(b[3] - c[3]) < .015): return False
        s.tuck()
        if np.linalg.norm(b[:2] - c[:2]) > .02 or abs(wrap(b[2] - c[2])) > .03:
            try: s.drive(b[:3], lift=b[3] if len(b) > 3 else None)
            except Miss as e:                    # boxed in, say between an open door and the arm inside: roll a little straight back, fold the arm, look again
                x = s.base(); g = np.array([*(x[:2] - .2 * np.array([np.cos(x[2]), np.sin(x[2])])), x[2]]); s.sync()
                if str(e) != "no way to drive there" or not s.nav_free(g, .004): raise
                s._drive(g, tol=(.03, .1), path=[g]); s.note(backed_out=1); s.nogo = []; s.tuck(); s.drive(b[:3], lift=b[3] if len(b) > 3 else None)
        if len(b) > 3: s.torso(b[3])
        return True
    def drive(s, goal, tol=(.012, .02), path=None, lift=None):
        """base to world (x, y, yaw); when it runs into something it backs away from it and looks for another way"""
        for k in range(3):
            try: return s._drive(goal, tol, path, lift)
            except Miss as e:
                if str(e) != "base stuck" or k == 2: raise
                b = s.base(); s.sync(); s.hits(); c = [x.pos[:2].copy() for x in s.d2.contact[:s.d2.ncon] if s.basegeom[x.geom].any()]
                a = b[:2] - np.mean(c, 0) if c else b[:2] - np.asarray(goal)[:2]; a = a / max(np.linalg.norm(a), 1e-6)
                try: s._drive([*(b[:2] + a * (.06 + .05 * k)), b[2]], tol=(.03, .1), path=[np.array([*(b[:2] + a * (.06 + .05 * k)), b[2]])])
                except Miss: pass
                s.nogo = [x for x in s.__dict__.get("nogo", []) if x[1] != s.t]; path = None
    def _drive(s, goal, tol=(.012, .02), path=None, lift=None):
        """base to world (x, y, yaw), hand kept still relative to the base"""
        goal = np.asarray(goal, float); path = path or s.drive_path(goal)
        if path is None: s.__dict__.setdefault("nogo", []).append((goal, s.t)); raise Miss("no way to drive there")
        L = s.eef_local() if s.ctl.goal_pos is None else (np.array(s.ctl.goal_pos), np.array(s.ctl.goal_ori)); v_ = np.zeros(2); w_ = 0.0; still = 0
        for i, g in enumerate(path):
            last = i == len(path) - 1
            for _ in range(400):
                b = s.base(); e = g[:2] - b[:2]; ey = wrap(g[2] - b[2]); n = np.linalg.norm(e)
                if n < (tol[0] if last else .05) and abs(ey) < (tol[1] if last else .1): break
                # the wheels stick along two axes fixed where the robot was put, whatever way it faces now: push past that on each axis by itself
                yj = b[2] - s.d.qpos[s.bq[2]]; cj, kj = np.cos(yj), np.sin(yj); v = np.array([cj * e[0] + kj * e[1], -kj * e[0] + cj * e[1]]) * 4; cap = .75 if not s.held else .14 if s.held["load"] else .35; v = v * min(1, cap / max(np.linalg.norm(v), 1e-9))
                v_ = v = v_ + np.clip(v - v_, -.10, .10) if s.held else v          # no jerks with a load
                v = v + .25 * np.sign(v) * (np.abs(v) > .02); f = b[2] - yj; c, k = np.cos(f), np.sin(f); v = np.array([c * v[0] + k * v[1], -k * v[0] + c * v[1]]); v = v / max(1, np.abs(v).max())
                w = np.clip(ey * 4 + .06 * np.sign(ey), -1, 1)
                if s.held: w = w_ = w_ + np.clip(np.clip(w, *((-.5, .5) if not s.held['load'] else (-.3, .3))) - w_, -.06, .06)      # a load swings out at arm's length: turn gently too
                s.step(None, (*v, w), torso=0 if lift is None else np.clip((lift - s.lift_h()) * 20, -1, 1))
                nb = s.base(); still = still + 1 if np.linalg.norm(nb[:2] - b[:2]) < .002 and abs(wrap(nb[2] - b[2])) < .003 else 0
                if still > 12 and last and n < .10 and abs(ey) < .15: s.note(near_enough=round(float(n), 3), touch=s.touching()); break      # who asked looks again from here
                if still > 12: s.__dict__.setdefault("nogo", []).append((goal, s.t)); s.note(stuck="base", at=nb.round(3).tolist(), goal=g.round(3).tolist(), touch=s.touching()); raise Miss("base stuck")
        for _ in range(2): s.step(None)
    def torso(s, h):
        for _ in range(140):
            e = h - s.d.qpos[s.bq[3]]
            if abs(e) < .01: break
            s.step(None, torso=np.clip(e * 20, -1, 1))
