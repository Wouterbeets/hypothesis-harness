"""Reflexes for things on joints and buttons: doors, drawers, racks, knobs, levers, lids. One rule for all of them:
hold or push the moving part so that the joint goes the wanted way, follow its arc, and look at the joint to see if the bet held."""
import time
import numpy as np, mujoco
from arm import Miss, Over, frame, wrap, log, exp
from hands import Hands, TIP
from scipy.spatial.transform import Rotation as Rot

class Works(Hands):
    def jid(s, name):
        r = [j for j in range(s.m.njnt) if s.m.joint(j).name == name] or [j for j in range(s.m.njnt) if name in s.m.joint(j).name]
        if not r: raise Miss(f"no joint {name}")
        return r[0]
    def jval(s, j): return float(s.d.qpos[s.m.jnt_qposadr[j]])
    def part(s, j):
        """geoms that move with this joint and with no other joint in between"""
        top = s.m.jnt_bodyid[j]; o = []
        for g in np.where(s.on)[0]:
            b = s.m.geom_bodyid[g]
            while b > 0 and b != top: b = s.m.body_parentid[b]
            if b == top: o.append(g)
        return o
    def moved(s, j, dv, p, R):
        """a pose fixed to the part, after the joint moved by dv"""
        ax, an = s.d.xaxis[j].copy(), s.d.xanchor[j].copy()
        if s.m.jnt_type[j] == 2: return p + ax * dv, R
        Q = exp(ax * dv); return an + Q @ (p - an), Q @ R
    def arm_of(s, j, p):
        """how the point moves per unit of joint"""
        ax, an = s.d.xaxis[j], s.d.xanchor[j]
        return np.tile(ax, (len(p), 1)) if s.m.jnt_type[j] == 2 else np.cross(ax, p - an)
    # ---- candidates: (score, p, R, closed?, kind)
    def handles(s, j, sg, geoms, f, kinds, turn, k=500, dir_ok=None):
        body = s.m.jnt_bodyid[j]; P, N = s.points(body, geoms); V = s.arm_of(j, P) * sg; r = np.linalg.norm(V, axis=1); U = V / np.maximum(r, 1e-6)[:, None]; out = []; rm = r.max()
        if "push" in kinds:
            al = -(N * U).sum(1); I = np.where((al > .6) & (r > .35 * rm))[0]
            for i in s.rng.choice(I, min(len(I), k // 3), replace=False) if len(I) else []:
                for _ in range(2):
                    z = U[i] + s.rng.normal(0, .5, 3) + (.3 * np.array([*f, 0]) if s.rng.random() < .5 else 0); z /= np.linalg.norm(z)
                    if z @ U[i] < .5 or z[2] > .5: continue
                    y = np.cross(z, s.rng.normal(0, 1, 3)); out.append((.6 * (1 - r[i] / rm) + .5 * (1 - z @ U[i]) + s.rng.random() * .4, P[i] - z * (TIP - .002), frame(z, y), True, "push"))
        if "hook" in kinds:              # a finger behind the part, pulling it along
            al = -(N * U).sum(1); I = np.where((al > .6) & (r > .35 * rm))[0]
            for i in s.rng.choice(I, min(len(I), k // 3), replace=False) if len(I) else []:
                for _ in range(2):
                    z = np.array([*f, 0]) + np.array([0, 0, -1]) * s.rng.uniform(-.3, 2.5) + s.rng.normal(0, .3, 3); z -= U[i] * (z @ U[i]) * s.rng.uniform(.6, 1); n = np.linalg.norm(z)
                    if n < .2: continue
                    z /= n; y = U[i] if s.rng.random() < .5 else np.cross(z, U[i]); out.append((.5 + .6 * (1 - r[i] / rm) + s.rng.random() * .4, P[i] - U[i] * .013 + z * s.rng.uniform(-.004, .012), frame(z, y), True, "hook"))
        if "hold" in kinds:
            lv = 0
            hg = [g for g in geoms if "handle" in s.m.geom(g).name or "handle" in s.m.body(s.m.geom_bodyid[g]).name] or geoms       # the handle, or failing that any edge that can be pinched
            for x0, gs in [(0, hg)] + ([(.5, geoms)] if len(hg) < len(geoms) and not turn else []):
              for sc, p, R, w in s.grasps(body, k=k, prefer=(*(f * .9), -.25), maxw=.072, geoms=gs, near=0.0, floor=False):
                sc += x0
                if not turn and w < .04 and (lv := lv + 1 if lv else 1) < 90:       # and straight at it, along the way the part moves: thin handles and low drawers leave no other
                    u = s.arm_of(j, p[None])[0] * sg; u = u / max(np.linalg.norm(u), 1e-9); u = -u if u[:2] @ f < 0 else u; y = R[:, 0] - u * (R[:, 0] @ u)
                    if np.linalg.norm(y) > .6: q = frame(u, y); out.append((sc * .5 - .15 + s.rng.random() * .4, p + (R[:, 2] - u) * .004 - u * .006, q, False, "hold"))
                a = np.linalg.norm(s.arm_of(j, p[None])[0]) if s.m.jnt_type[j] != 2 else rm
                if turn and s.m.jnt_type[j] != 2:       # a knob: turn it about its own axis
                    ax = s.d.xaxis[j]; off = np.linalg.norm(np.cross(ax, p - s.d.xanchor[j])); out.append((sc + 20 * off + 1.5 * (1 - abs(R[:, 2] @ ax)), p, R, False, "hold"))
                else: out.append((sc * .5 + .8 * (1 - a / rm) + (0 if w < .04 else .3) + s.rng.random() * .3, p, R, False, "hold"))
        return sorted(out, key=lambda x: x[0])
    def _pre(s, j, p, R, closed, part, back):
        q = s.ik(p, R)
        if q is None: return s.nope("ik")
        s.d2.qpos[s.fq] = [0, 0] if closed else [.04, -.04]
        ig = lambda a, b: b in part and s.hand[a]
        H = s.hits(q, ig, pen=.003 if not s.gentle else -.001)
        if H: return s.nope("at", H)
        if any(x < -(.004 if closed else .002) for a, b, x in s.hits(q) if ig(a, b)): return s.nope("hand in part")
        qp = s.ik(p - R[:, 2] * back, R, q)
        if qp is None or np.abs(qp - q).max() > 1.3: return s.nope("before ik")
        H = s.hits(qp, None, pen=.003)
        if H: return s.nope("before", H)
        return q, qp
    def _reachable(s, j, v0, v1, p, R, q, part, n=5):
        adr = s.m.jnt_qposadr[j]; ok = 0; ig = lambda a, b: b in part and s.hand[a]
        for i in range(1, n + 1):
            v = (v1 - v0) * i / n; P, Q = s.moved(j, v, p, R); s.d2.qpos[adr] = v0 + v
            q = s.ik(P, Q, q, it=40)
            if q is None or s.hits(q, ig, pen=.010): break
            ok = i
        s.d2.qpos[adr] = v0; return ok / n
    def work(s, joint, goal, tol=.03, kinds=("push", "hold", "hook"), turn=False, rounds=5, geoms=None, filt=None, budget=12, done=None, dist=(.5, .58, .66, .75, .9), away=True, lead=.16, need=.99):
        """bring a joint to a value. done() can say earlier that it is enough"""
        j = s.jid(joint) if isinstance(joint, str) else joint
        if s.m.jnt_limited[j]: lo, hi = s.m.jnt_range[j]; g = float(np.clip(goal, lo, hi)); tol = max(tol - abs(goal - g), .03 * (hi - lo)) if g != goal else tol; goal = g
        G = s.part(j) if geoms is None else list(geoms); bad = []
        if not G: raise Miss(f"nothing to hold on joint {s.m.joint(j).name}")
        fin = lambda: (done() if done else abs(s.jval(j) - goal) < tol)
        for k in range(rounds):
            if fin(): return True
            M = s.__dict__.setdefault("_noway", {}); key = (j, round(s.jval(j), 2), *s.base().round(1))
            if M.get(key, 0) > 1: raise Miss(f"no way to work {s.m.joint(j).name} from here (looked already)")
            try: s._work(j, goal, tol, kinds, turn, G, filt, budget, fin, bad, dist, lead, need)
            except Miss as e:
                if str(e).startswith("no way to work"): M[key] = M.get(key, 0) + 1
                s.snap(str(e)[:16].replace(' ', '_')); s.note(miss=f"work {s.m.joint(j).name}", why=str(e), k=k, at=round(s.jval(j), 3), goal=round(goal, 3)); s.back_off()
            if fin(): s.back_off() if away else None; return True
        raise Miss(f"{s.m.joint(j).name} at {s.jval(j):.2f}, wanted {goal:.2f}")
    def back_off(s, d=.08):
        if s.held: return
        if s.grip > 0 and s.width() > .004: s.gripper(False, 5)
        p, R = s.eef(); s.go(p - R[:, 2] * d, R, v=.03, settle=3); s.grip = -1.0
    def _work(s, j, goal, tol, kinds, turn, G, filt, budget, fin, bad, dist, lead, need):
        s.gentle = turn; s.no = {}; mine = lambda a, b: b in part; t0 = time.time(); v0 = s.jval(j); sg = np.sign(goal - v0); part = set(G); cur = s.base4(); best = None; body = s.m.jnt_bodyid[j]; n = 0
        c = s.points(body, G)[0].mean(0); mid = s.moved(j, (goal - v0) / 2, c, np.eye(3))[0]
        for b in [cur] + s.stands((c + mid) / 2, dist=dist, maxn=12):
            f = np.array([np.cos(b[2]), np.sin(b[2])]); C = sorted(((sc + 1.0 * sum(np.linalg.norm(p - x) < .03 and R[:, 2] @ z > .8 and kd == kind for x, z, kd in bad), p, R, cl, kind) for sc, p, R, cl, kind in s.handles(j, sg, G, f, kinds, turn)), key=lambda x: x[0]); s.sync(); s.put_base(b); m = 0; quota = {x: n_ * (2 if len(kinds) == 1 else 1) for x, n_ in dict(push=30, hold=110, hook=30).items()}
            for sc, p, R, closed, kind in C:
                if filt and not filt(p, R): continue
                if not .2 < np.linalg.norm(p - s.d2.site_xpos[s.org]) < .86: continue
                if quota[kind] <= 0 or m > 700 or time.time() - t0 > 1.5 * budget: continue
                m += 1; wd = 0 if closed else .08
                if not s.hand_free(p, R, mine, wd, .003 if not s.gentle else -.001, s.no) or not s.hand_free(p - R[:, 2] * .07, R, None, wd, tag=s.no): continue
                quota[kind] -= 1
                ok = s._pre(j, p, R, closed, part, .07)
                if not ok: continue
                fr = s._reachable(j, v0, goal, p, R, ok[0], part); val = fr - .12 * sc - .08 * np.linalg.norm(b[:2] - cur[:2])
                if fr > 0 and (best is None or val > best[0]): best = (val, b, p, R, closed, kind, ok, fr)
                if fr >= need: break
            n += m
            if best and best[7] >= need or time.time() - t0 > budget: break
        if not best: raise Miss(f"no way to work it ({n} tested) {sorted(s.no.items(), key=lambda x: -x[1])[:5]}")
        _, b, p, R, closed, kind, (q, qp), fr = best; z = R[:, 2]; s.note(work=s.m.joint(j).name, kind=kind, frm=round(v0, 3), to=round(goal, 3), reach=fr, move=round(float(np.linalg.norm(b[:2] - cur[:2])), 2), plan_s=round(time.time() - t0, 1))
        if s.goto(b):
            s.sync(); ok = s._pre(j, p, R, closed, part, .07)
            if ok: q, qp = ok
        bad.append((p, z, kind)); s.gripper(closed, 2 if closed else 1); s.reach(p - z * .07, R, q=qp)
        s.go(p, R, v=.02, tol=.006, settle=8, stop=(lambda: s.hand_on(part)) if closed else None)
        if fin(): return
        if not closed:
            e = s.err(p, R)
            if e[0] > .008 or e[1] > .1: s.note(off=[round(float(x), 3) for x in e], touch=s.touching(), elbow=round(float(np.abs(s.q() - q).max()), 2))
            s.pinch(part, 14)
            if not s.hand_on(part): raise Miss("closed on nothing")
        s.ride(j, goal, tol, fin, part, lead, kind)
        if not fin() and abs(s.jval(j) - v0) < .02 * max(1, abs(goal - v0)): raise Miss(f"{kind}: did not move")
    def hand_on(s, part):
        n = s.d.ncon
        for a, b in s.d.contact.geom[:n]:
            if (s.hand[a] and b in part) or (s.hand[b] and a in part): return True
        return False
    def ride(s, j, goal, tol, fin, part, lead, kind, maxn=260):
        """move the hand along the arc of the part, a little ahead of where the part is; push harder when it stalls"""
        v = s.jval(j); p, R = s.eef(); r = max(np.linalg.norm(s.arm_of(j, p[None])[0]), .02) if s.m.jnt_type[j] != 2 else 1.0
        sg = np.sign(goal - v); ahead = .03; still = off = 0; v0 = v; P0, R0 = s.target_now(); a0, x0 = s.d.xanchor[j].copy(), s.d.xaxis[j].copy()
        for i in range(maxn):
            v = s.jval(j)
            if fin(): return
            over = .02 if kind != "hold" else .01
            d = v - v0 + sg * min(ahead / r, abs(goal - v) + over / r)
            P, Q = (P0 + x0 * d, R0) if s.m.jnt_type[j] == 2 else (a0 + exp(x0 * d) @ (P0 - a0), exp(x0 * d) @ R0)
            s.step((P, Q)); nv = s.jval(j)
            if (nv - v) * sg * r < .0015: still += 1; ahead = min(lead, ahead + .006)
            else: still = max(0, still - 1); ahead = max(.03, ahead - .002)
            off = 0 if s.hand_on(part) else off + 1
            if off > 10: raise Miss(f"{kind}: slipped off at {nv:.2f}")
            if still > 34: raise Miss(f"{kind}: stalled at {nv:.2f}, touching {s.touching()}")
    def press(s, geom, done, tries=4, depth=.02, prefer=None, away=True):
        """poke a button with the closed fingers"""
        g = [s.m.geom(geom).id] if isinstance(geom, str) else [geom] if np.isscalar(geom) else list(geom); body = s.m.geom_bodyid[g[0]]; bad = []
        for k in range(tries):
            if done(): return True
            try:
                P, N = s.points(body, g); cur = s.base4(); best = None; c = P.mean(0)
                for b in [cur] + s.stands(c, dist=(.5, .62, .75, .85), maxn=10):
                    f = np.array([np.cos(b[2]), np.sin(b[2]), 0]); s.sync(); s.put_base(b); s.d2.qpos[s.fq] = [0, 0]
                    Z = [(i, -N[i] + s.rng.normal(0, .25, 3)) for i in s.rng.choice(len(P), 150)]
                    for i, z in sorted(Z, key=lambda x: np.linalg.norm(P[x[0]] - c) / .01 - 2 * (x[1] @ -N[x[0]]) / np.linalg.norm(x[1])):          # the middle of the button, straight on, before its edges
                        z = z / np.linalg.norm(z)
                        if prefer is not None and z @ prefer < .5 or z[2] > .4 or any(np.linalg.norm(P[i] - x) < .004 for x in bad) or f @ z < -.3: continue
                        R = frame(z, np.cross(z, [0, 0, 1.0]) + s.rng.normal(0, .3, 3)); p = P[i] - z * (TIP + .012)
                        if not s.hand_free(p, R, None, 0, .004) or not s.hand_free(p - z * .06, R, None, 0): continue
                        q = s.ik(p, R)
                        if q is None or s.hits(q, None, pen=.004): continue
                        qp = s.ik(p - z * .06, R, q)
                        if qp is None or s.hits(qp, None, pen=.003): continue
                        best = (b, p, R, qp, P[i]); break
                    if best: break
                if not best: raise Miss("no way to the button")
                b, p, R, qp, x = best; bad.append(x); s.note(press=str(geom), move=round(float(np.linalg.norm(b[:2] - cur[:2])), 2))
                s.goto(b)
                s.gripper(True, 2); s.reach(p - R[:, 2] * .06, R, q=qp); s.go(p, R, v=.03, tol=.004, settle=26); off = s.target_now()[0] - p; off -= R[:, 2] * (off @ R[:, 2]); s.go(p + off + R[:, 2] * (.012 + depth), R, v=.008, settle=8, stop=done)          # keep the correction that brought the finger in front of the button
                hit = done(); s.back_off()
                if hit or done(): return True
                raise Miss(f"pressed, nothing happened")
            except Miss as e: s.snap("press"); s.note(miss="press", why=str(e), k=k)
        raise Miss(f"button {geom} not pressed")
