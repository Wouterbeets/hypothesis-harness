"""Reflexes for things that move freely: pick, place. Every reflex bets on its own outcome and raises Miss when it loses."""
import time
import numpy as np, mujoco
from arm import Body, Miss, Over, frame, rz, wrap, log, exp

def a_all(V, F): return V[F[:, 0]]
PALM = .030         # from the grip site back to the palm
TIP = .012          # finger tips beyond the grip site

class Hands(Body):
    soft = False        # the second search for a grasp may let the fingers brush what the thing lies on
    # ---- shape of a thing, from its collision geoms
    def cloud(s, body, n=1500, geoms=None):
        s.__dict__.setdefault("_cloud", {}); key = body if geoms is None else (body, tuple(geoms))
        if key in s._cloud: return s._cloud[key]
        m = s.m; P, N, W = [], [], []; HS = []; rng = np.random.default_rng(0)
        kin = mujoco.MjData(m); mujoco.mj_kinematics(m, kin); B, Q = kin.xpos[body], kin.xmat[body].reshape(3, 3)
        for g in (s.geoms(body) if geoms is None else geoms):
            t = m.geom_type[g]; sz = m.geom_size[g]
            if t == mujoco.mjtGeom.mjGEOM_MESH:
                k = m.geom_dataid[g]; V = m.mesh_vert[m.mesh_vertadr[k]:m.mesh_vertadr[k] + m.mesh_vertnum[k]]; F = m.mesh_face[m.mesh_faceadr[k]:m.mesh_faceadr[k] + m.mesh_facenum[k]]
            else:
                import trimesh_lite as tl
                V, F = tl.prim(int(t), sz)
            a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]; cr = np.cross(b - a, c - a); A = np.linalg.norm(cr, axis=1) / 2
            if A.sum() <= 0: continue
            i = rng.choice(len(F), n, p=A / A.sum()); u, v = rng.random((2, n)); f = u + v > 1; u[f], v[f] = 1 - u[f], 1 - v[f]
            p = a[i] + (b[i] - a[i]) * u[:, None] + (c[i] - a[i]) * v[:, None]; nn = cr[i] / (2 * A[i][:, None] + 1e-12)
            R = kin.geom_xmat[g].reshape(3, 3); fn = Q.T @ (R @ (cr / (2 * A[:, None] + 1e-12)).T); fo = (fn * (Q.T @ ((R @ a_all(V, F).T).T + kin.geom_xpos[g] - B).T)).sum(0); HS.append((fn[:, A > 1e-9], fo[A > 1e-9])); P.append(Q.T @ ((R @ p.T).T + kin.geom_xpos[g] - B).T); N.append(Q.T @ (R @ nn.T)); W.append(np.full(n, A.sum()))
        for i in range(len(P)):          # faces between the pieces a thing is made of are not surface
            buried = np.zeros(n, bool)
            for X in (P[i] + N[i] * .0015, P[i] + N[i] * .009):      # nor is a gap no finger fits in
                for j, (fn, fo) in enumerate(HS):
                    if j != i: buried |= ((X.T @ fn) - fo < 0).all(1)
            W[i] = np.where(buried, 0, W[i])
        P, N, W = np.concatenate(P, 1).T, np.concatenate(N, 1).T, np.concatenate(W); k = W > 0; P, N, W = P[k], N[k], W[k]; i = rng.choice(len(P), min(n * 2, len(P)), replace=False, p=W / W.sum())
        s._cloud[key] = (P[i], N[i]); return s._cloud[key]
    def pose(s, body): return s.d.xpos[body].copy(), s.d.xmat[body].reshape(3, 3).copy()
    def points(s, body, geoms=None): P, N = s.cloud(body, geoms=geoms); p, R = s.pose(body); return P @ R.T + p, N @ R.T
    def obj(s, name): return s.env.obj_body_id[name]
    # ---- grasp candidates: opposite surface points, any approach
    def grasps(s, body, k=260, prefer=(0, 0, -1), toward=None, maxw=.074, geoms=None, near=1.0, floor=True):
        P, N = s.points(body, geoms); rng = s.rng; out = []; com = P.mean(0); ext = np.ptp(P, 0).max(); prefer = np.asarray(prefer, float)
        for i in rng.choice(len(P), min(k, len(P)), replace=False):
            y = -N[i]; D = P - P[i]; a = D @ y; perp = np.linalg.norm(D - a[:, None] * y, axis=1)
            j = np.where((perp < .009) & (N @ y > .75) & (a > .002) & (a < maxw))[0]
            if not len(j): continue
            jj = j[np.argmin(a[j])]; w = a[jj]; A = N[np.linalg.norm(D, axis=1) < .011] @ -y; B = N[np.linalg.norm(P - P[jj], axis=1) < .011] @ y; slant = 1 - (np.clip(A, 0, 1).mean() + np.clip(B, 0, 1).mean()) / 2; na, nb = N[np.linalg.norm(D, axis=1) < .011].mean(0), N[np.linalg.norm(P - P[jj], axis=1) < .011].mean(0); wedge = max(np.arccos(np.clip(-na @ y / max(np.linalg.norm(na), 1e-6), -1, 1)), np.arccos(np.clip(nb @ y / max(np.linalg.norm(nb), 1e-6), -1, 1))); c = P[i] + y * w / 2
            y = y + rng.normal(0, .02, 3); y /= np.linalg.norm(y)
            for _ in range(3):
                z = prefer + rng.normal(0, .45, 3); u = rng.random()
                if toward is not None and u < .7: z = np.array([*toward, 0.0]) * (1 if u < .35 else .6) + rng.normal(0, .25, 3) + prefer * (rng.uniform(0, .3) if u < .35 else rng.uniform(.5, 1))
                z = z - y * (z @ y)
                if np.linalg.norm(z) < .3: continue
                z /= np.linalg.norm(z)
                if z[2] > .35: continue
                r = P - c; up = -(r @ z); side = np.abs(r @ np.cross(y, z)) < .02      # what stands between the palm and the grip
                d0 = min(.012, PALM - (up[side].max() if side.any() else 0))
                low = P[:, 2].min() + (.004 if not s.soft else .0005) if floor else -9                                             # tips stay off whatever it lies on
                x_ = np.cross(y, z); al = N @ y; pad = (np.abs(r @ x_) < .009) & (np.abs(r @ z) < .010) & (np.abs(r @ y) < w / 2 + .004); grip = 1.0
                for sd in (1, -1):                       # how much of each finger pad would lie flat on the thing
                    k_ = pad & (al * sd > .9); grip = min(grip, 0 if k_.sum() < 3 else min(np.ptp(r[k_] @ x_), np.ptp(r[k_] @ z)) / .013)
                lat = (r @ x_)[(np.abs(r @ z) < .012) & (np.abs(r @ y) < w / 2 + .006)]; end = 0 if len(lat) and lat.max() > .008 and lat.min() < -.008 else .5
                for deep in (d0, d0 - .010):
                    tip = c + z * (deep + TIP)
                    if tip[2] < low and z[2] < -.3: deep -= (low - tip[2]) / -z[2]
                    if deep < -.007: continue            # the tips must really reach past the contact
                    sc = near * np.linalg.norm(c - com) / max(ext, .05) + .5 * (1 - z @ prefer) + 4 * max(0, w - .06) + (.4 if w < .006 else 0) + end + .8 * (1 - grip) + 2.5 * slant + 1.5 * max(0, wedge - .08) + 6 * max(0, .012 - deep) + 25 * max(0, .002 - deep) + rng.random() * .25
                    out.append((sc, c + z * deep, frame(z, y if rng.random() < .5 else -y), w))
        return s.mixed(out)
    @staticmethod
    def mixed(out):
        """best first, but steep, slanted and level approaches take turns, so one blocked direction cannot hide the others"""
        C = {}
        for x in sorted(out, key=lambda x: x[0]): C.setdefault(0 if x[2][2, 2] < -.85 else 1 if x[2][2, 2] < -.4 else 2, []).append(x)
        return [x for _, _, x in sorted(((i * (1 + .6 * k), k, x) for k, L in C.items() for i, x in enumerate(L)), key=lambda t: t[:2])]
    def hand_free(s, p, R, ignore=None, wide=.08, pen=.003, tag=None):
        """cheap look before the arm is asked: would the hand alone fit at this pose? (the rest of the robot is ignored)"""
        F = s.__dict__.setdefault("_float", {})
        if wide not in F:
            hb = np.array([b for b in range(s.m.nbody) if s.m.body(b).name.startswith("gripper0") or s.m.body(b).name == "robot0_right_hand"]); hg = np.where(np.isin(s.m.geom_bodyid, hb))[0]
            k = mujoco.MjData(s.m2); k.qpos[:] = s.d.qpos; k.qpos[s.fq] = [wide / 2, -wide / 2]; mujoco.mj_kinematics(s.m2, k); mujoco.mj_comPos(s.m2, k)
            c, C = k.site_xpos[s.site], k.site_xmat[s.site].reshape(3, 3); rel = lambda x, X: ((x - c) @ C, np.einsum("ji,njk->nik", C, X.reshape(-1, 3, 3)))
            F[wide] = hb, hg, rel(k.xpos[hb], k.xmat[hb]), rel(k.xipos[hb], k.ximat[hb]), rel(k.geom_xpos[hg], k.geom_xmat[hg])
        hb, hg, X, I, G = F[wide]; d = s.d2; w = lambda r: (r[0] @ R.T + p, np.einsum("ij,njk->nik", R, r[1]).reshape(-1, 9))
        d.xpos[hb], d.xmat[hb] = w(X); d.xipos[hb], d.ximat[hb] = w(I); d.geom_xpos[hg], d.geom_xmat[hg] = w(G)
        pen = max(pen, .0075) if s.soft else pen
        H = s.hits(None, lambda a, b: not s.hand[a] or (ignore is not None and ignore(a, b)), pen)
        if H and tag is not None: k = 'hand|' + s.m.body(s.m.geom_bodyid[H[0][1]]).name; tag[k] = tag.get(k, 0) + 1
        return not H
    def nope(s, tag, H=None):
        """count why poses are turned down, for the notes"""
        no = s.__dict__.setdefault("no", {})
        if H: tag += " " + s.m.body(s.m.geom_bodyid[H[0][0]]).name.split("_", 1)[-1] + "|" + s.m.body(s.m.geom_bodyid[H[0][1]]).name
        no[tag] = no.get(tag, 0) + 1
    def grasp_ok(s, body, p, R, back=.09, deep_ok=.002):
        """in the scratch copy: can the open hand be here, and in front of here?"""
        s.d2.qpos[s.fq] = [.04, -.04]; g0 = s.root[body]; bad = s.nope
        q = s.ik(p, R)
        if q is None: return bad("ik")
        ig = lambda a, b: s.root[s.m.geom_bodyid[b]] == g0 and s.hand[a]
        H = s.hits(q, ig, pen=.003 if not s.soft else .0075)
        if H: return bad("at", H)
        for a, b, x in s.hits(q):
            if ig(a, b) and x < -deep_ok: return bad("hand in thing")
        z = R[:, 2]; qp = s.ik(p - z * back, R, q)
        if qp is None or np.abs(qp - q).max() > 1.2: return bad("before ik")
        H = s.hits(qp, None, pen=.003)
        if H: return bad("before", H)
        qm = s.ik(p - z * back * .5, R, q)
        if qm is None: return bad("mid ik")
        H = s.hits(qm, ig, pen=.003)
        if H: return bad("mid", H)
        for up in (.10, .05, .025):      # and can it be lifted without the arm running into what hangs above?
            qu = s.ik(p + [0, 0, up], R, q)
            if qu is None or not s.hits(qu, ig, pen=.004): s.rise = up; break
        else: return bad("lift", s.hits(qu, ig, pen=.004))
        return q, qp
    # ---- where to stand
    def stands(s, pt, dist=(.55, .62, .68, .74, .8, .92), n=24, yaws=(0, .35, -.35), maxn=14, facing=None, q=None, high=True):
        cur = s.base(); out = []; keep = s.d2.qpos.copy(); s.sync(); h = float(np.clip(pt[2] - 1.12, 0, .33)) if len(pt) > 2 else 0.0; h = h if h > .05 else 0.0
        s.d2.qpos[s.aq] = s.tuck_pose()[2] if q is None else q
        up = pt[2] - s.d.site_xpos[s.org][2] + s.lift_h() - h if len(pt) > 2 else 0.0; full = dist; dist = [r for r in dist if np.hypot(r, up) < .92] if high else dist       # too far for the arm once the height is counted
        for r in dist:
            for a in np.arange(n) * 2 * np.pi / n:
                if facing is not None and abs(wrap(a - facing)) > 1.0: continue
                for dy in yaws:
                    b = np.array([pt[0] - r * np.cos(a), pt[1] - r * np.sin(a), wrap(a + dy)])
                    out.append((np.linalg.norm(b[:2] - cur[:2]) + .35 * abs(wrap(b[2] - cur[2])) + .5 * abs(r - .68) + .3 * abs(dy), b))
        good = []; tight = []
        for c, b in sorted(out, key=lambda x: x[0]):
            if any(np.linalg.norm(b[:2] - x[:2]) < .04 and abs(wrap(b[2] - x[2])) < .1 for x, t in s.__dict__.setdefault('nogo', []) if s.t - t < 400): continue
            if s.nav_free(b, -.015): good.append(np.array([*b, h]))          # the base stops 2 cm off: keep that much room
            elif s.nav_free(b): tight.append(np.array([*b, h]))
            if len(good) >= 4 * maxn: break
        s.d2.qpos[:] = keep; L = good + tight; far = []
        if high and len(L) < 3 and len(dist) < len(full): return L + s.stands(pt, full, n, yaws, maxn, facing, q, False)          # near ones first, but not ten versions of the same place
        for b in L:
            if all(np.linalg.norm(b[:2] - x[:2]) > .13 for x in far): far.append(b)
        ids = {id(x) for x in far}; rest = [b for b in L if id(b) not in ids]; out = []
        while far or rest: out += far[:2] + rest[:1]; far, rest = far[2:], rest[1:]
        return out[:maxn]
    def tuck_pose(s):
        """the carrying pose of the hand (world) and of the arm; something in the hand keeps its tilt, so nothing is spilled"""
        o, O = s.origin(); p, R = o + O @ s.home[0], O @ s.home[1]
        if not s.held or s.held.get("maybe"): return p, R, s.q0.copy()
        if s.__dict__.get("_tuck", (None,))[0] == s.t: k = s._tuck[1]; return o + O @ k[0], O @ k[1], k[2].copy()
        e, E = s.eef(); s.sync(); keep = s.d2.qpos.copy(); best = spare = None
        for dx, dz in ((0, 0), (0, .1), (.08, 0), (.08, .15), (-.05, .05), (.15, .1)):
            for a in (0, .5, -.5, 1, -1, 1.5, -1.5, 2.2, -2.2, 3):
                x = p + O @ [dx, 0, dz]; Q = rz(a) @ E; q = s.ik(x, Q)
                if q is None: continue
                H = s.hits(q, None, pen=.002); mine = lambda g: s.robot[g] or s.root[s.m.geom_bodyid[g]] == s.root[s.held["body"]]
                if not H: best = (O.T @ (x - o), O.T @ Q, q); break
                if spare is None and all(mine(h[0]) != mine(h[1]) for h in H): spare = (O.T @ (x - o), O.T @ Q, q)          # only something of the kitchen is in the way here: elsewhere this pose is fine
            if best: break
        best = best or spare
        s.d2.qpos[:] = keep; mujoco.mj_kinematics(s.m2, s.d2); best = best or (O.T @ (e - o), O.T @ E, s.q()); s._tuck = (s.t, best); return o + O @ best[0], O @ best[1], best[2].copy()
    def tuck(s):
        """hand back to its carrying pose"""
        p, R, q = s.tuck_pose()
        if s.err(p, R)[0] < .03: return
        if s.held and s.squeezed() and s.clear_out(): p, R, q = s.tuck_pose()
        try: s.reach(p, R, q=q, v=.05, budget=2, tol=.03)
        except Miss as err:
            if s.held and str(err) == "lost it on the way": raise
            if s.held and s.clear_out():
                p, R, q = s.tuck_pose()
                try: s.reach(p, R, q=q, v=.04, budget=2, tol=.03); return
                except Miss as e:
                    if str(e) == "lost it on the way": raise
            s.go(s.eef()[0] + [0, 0, .06], v=.04, settle=2, stop=s.slipping); s.go(p, R, v=.04 if not s.held else .02, settle=4, stop=s.slipping)
    def squeezed(s):
        """does the arm or what it holds touch furniture right now?"""
        me = s.root[s.held["body"]]; r = lambda g: s.root[s.m.geom_bodyid[g]]; things = {s.root[b] for b in s.env.obj_body_id.values()}
        return any((r(g) == me or s.robot[g] and not s.basegeom[g]) and r(h) != me and not s.robot[h] and r(h) not in things for a, b in s.d.contact.geom[:s.d.ncon] for g, h in ((a, b), (b, a)))
    def clear_out(s):
        """with something in the hand in a tight place: straight out first (up, back towards the robot, or back along the hand), the first way that stays free; if the arm has none, roll back"""
        e, E = s.eef(); f = np.array([np.cos(s.base()[2]), np.sin(s.base()[2]), 0]); s.sync(); qa = s.q(); now = {(a, b) for a, b, _ in s.hits(qa)}
        for d in (.24, .16, .10):
            for w in (-f, -E[:, 2], -f + [0, 0, .5], np.array([0, 0, 1.]), -f - [0, 0, .25]):
                x = w / np.linalg.norm(w) * d; q = qa; ok = True; s.sync()
                for k in range(1, 9):
                    q = s.ik(e + x * k / 8, E, q, it=12, tol=(.012, .06), pull=.03)
                    H = q is not None and s.hits(q, pen=.004)
                    if q is None or any((a, b) not in now or k > 5 for a, b, _ in H) or not s.level(): ok = False; break
                if ok: s.go(e + x, E, v=.025, settle=4, stop=s.slipping); s.note(clear_out=x.round(2).tolist()); return True
        s.sync(); b = s.base()
        for d in (.35, .25, .15):
            g = np.array([*(b[:2] - f[:2] * d), b[2]])
            if s.nav_free(g, .004) and s.nav_free(np.array([*(b[:2] - f[:2] * d / 2), b[2]]), .004):
                try: s._drive(g, tol=(.03, .1), path=[g]); s.note(clear_out=f"rolled back {d}"); return True
                except Miss: return False
        return False
    def pinch(s, part, n=20):
        """close the fingers by feel: tips that rub on something else cannot close, so give way a little"""
        P, Q = s.target_now(); s.grip = 1.0; back = 0; w0 = s.width()
        for i in range(n):
            c = s.d.contact.geom[:s.d.ncon]; f = [(a, b) if s.hand[a] else (b, a) for a, b in c if s.hand[a] != s.hand[b]]
            if i > 3 and back < .009 and any(b not in part for a, b in f): back += .0015
            s.step((P - Q[:, 2] * back, Q)); w = s.width()
            if i > 10 and abs(w - w0) < .0004 and any(b in part for a, b in f): break
            w0 = w
    def roomy(s, q, pen=-.010):
        """does the arm keep a centimetre from everything here? the base never stops exactly where it was planned"""
        return not s.hits(q, lambda a, b: s.hand[a] or s.basegeom[a], pen)
    # ---- pick
    def pick(s, name, tries=4, prefer=(0, 0, -1), maxw=.074, here=True, lift=.10, filt=None, budget=14, body=None, then=None):
        """then = (spots, options of place): only take it in a way that also lets it be set down there, if such a way is found"""
        body = s.obj(name) if body is None else body; bad = []
        M = s.__dict__.setdefault("_nograsp", {}); key = (body, s.t, then is None, tuple(np.round(prefer, 1)))          # nothing has moved since the last search found nothing: do not search again
        if M.get(key, 0) > 1: raise Miss(f"no grasp of {name} (looked already)")
        for k in range(tries):
            try:
                s._pick(name, body, bad, prefer, maxw, here, lift, filt, budget, then); s.soft = False; return True
            except Miss as e:
                s.soft = False; s.snap("pick_" + str(e)[:10].replace(' ', '_')); s.note(miss=f"pick {name}", why=str(e), k=k); s.detach(); s.grip = -1.0
                if s.eef()[0][2] < s.d.xpos[body][2] + .15:
                    p, R = s.eef(); s.go(p - R[:, 2] * .08, v=.03, settle=2)
                if str(e).startswith("no grasp"): key = (body, s.t, then is None, tuple(np.round(prefer, 1))); M[key] = M.get(key, 0) + 1
                if k == tries - 1 or str(e).startswith("no grasp") and k: raise
                s.soft = str(e).startswith("no grasp")
                if s.soft: then = None

    def _pick(s, name, body, bad, prefer, maxw, here, lift, filt, budget, then=None):
        t0 = time.time(); p0 = s.d.xpos[body].copy(); cur = s.base4(); best = None
        B = s.pose(body)[1]; st = ([cur] if here else []) + s.stands(p0); tested = 0; s.no = {}; mine = lambda a, b: s.root[s.m.geom_bodyid[b]] == s.root[body]; plan_b = there = tight = None; nthen = ntight = 0
        if then: budget *= 2; s._there = [np.asarray(x, float) for x in then[0]]
        for b in st + [np.array([*x[:3], h]) for h in (.18, 0.0, .32) for x in st[:7] if abs(x[3] - h) > .07]:            # if nothing works at the usual height, try from higher up
            f = np.array([np.cos(b[2]), np.sin(b[2])]); n = m = 0
            G = sorted(((sc + sum(2 * (np.linalg.norm(p - (B @ x + p0)) < .02) + (np.linalg.norm(p - (B @ x + p0)) < .045) * (abs(R[:, 0] @ B @ y) > .8) for x, y in bad), p, R, w) for sc, p, R, w in s.grasps(body, prefer=prefer, toward=f, maxw=maxw)), key=lambda x: x[0]); G = s.mixed(G)
            s.sync(); s.put_base(b)
            for sc, p, R, w in G:
                if filt and not filt(p, R): continue
                o = s.d2.site_xpos[s.org]
                if not .2 < np.linalg.norm(p - o) < .86: continue
                m += 1
                if m > (500 if not then else 1500): break
                if not s.hand_free(p, R, mine, tag=s.no) or not s.hand_free(p - R[:, 2] * .09, R, tag=s.no) or not s.hand_free(p - R[:, 2] * .045, R, mine, tag=s.no): continue
                if then and not s.hand_there(body, p, R, **then[1]): s.no['hand would not fit there'] = s.no.get('hand would not fit there', 0) + 1; continue
                n += 1; ok = s.grasp_ok(body, p, R)
                if ok and not s.drivable(b): s.no['no way there'] = s.no.get('no way there', 0) + 1; break
                if ok: s.sync(); s.put_base(b)
                if ok and np.linalg.norm(b[:2] - cur[:2]) > .02 and not s.roomy(ok[0]):
                    tight = tight or (b, p, R, ok, w, sc); ntight += 1
                    if ntight < 25: continue
                if ok:
                    best = (b, p, R, ok, w, sc)
                    if not then: break
                    plan_b = plan_b or best; nthen += 1; s.attach(body, (p, R)); s.held['maybe'] = True; there = there or s.stands(np.mean([x[:3] for x in then[0]], 0), facing=then[1].get("facing"))
                    fit = s._fit(then[0], [b] + there[:6], n=6, budget=3, **then[1]); s.detach(); s.sync(); s.put_base(b)
                    if fit[0]: break
                    best = None
                    if time.time() - t0 > budget: break
                if n > 50: break
            tested += n
            if best or time.time() - t0 > budget: break
        best = best or (None if plan_b else tight)
        if not best and plan_b: best = plan_b; s.note(then=f"none of {nthen} grasps fits the place", why=sorted(fit[1].items(), key=lambda x: -x[1])[:3])
        if not best: raise Miss(f"no grasp of {name} ({tested} tested from {len(st)} places) {sorted(s.no.items(), key=lambda x: -x[1])[:5]}")
        b, p, R, (q, qp), w, sc = best; z = R[:, 2]; s.sync(); s.put_base(b); s.grasp_ok(body, p, R); lift = min(lift, s.rise); s.note(pick=name, w=round(w, 3), down=round(-z[2], 2), move=round(float(np.linalg.norm(b[:2] - cur[:2])), 2), plan_s=round(time.time() - t0, 1))
        if s.goto(b):
            s.sync(); ok = s.grasp_ok(body, p, R)
            for k in range(40):          # the base never stops exactly where planned: look for a grasp close to the planned one
                if ok: break
                D = exp(s.rng.normal(0, .06 + .005 * k, 3)); ok = s.grasp_ok(body, p, D @ R)
                if ok: R = D @ R; z = R[:, 2]
            if ok: q, qp = ok
            else:
                n = 0; f = np.array([np.cos(s.base()[2]), np.sin(s.base()[2])]); s.sync()       # stopped a little off: look again from where it really stands
                for sc, p2, R2, w2 in s.grasps(body, prefer=prefer, toward=f, maxw=maxw):
                    if n > 60: break
                    if filt and not filt(p2, R2) or not s.hand_free(p2, R2, mine) or not s.hand_free(p2 - R2[:, 2] * .09, R2) or then and not s.hand_there(body, p2, R2, **then[1]): continue
                    n += 1; ok = s.grasp_ok(body, p2, R2)
                    if ok: p, R, w, (q, qp) = p2, R2, w2, ok; z = R[:, 2]; s.note(again="from here"); break
        bad.append((B.T @ (p - p0), B.T @ R[:, 0])); s.grip = -1.0       # remembered on the thing itself
        s.reach(p - z * .09, R, q=qp); s.go(p - z * .09, R, tol=.005, settle=12); sh = s.d.xpos[body] - p0
        if .003 < np.linalg.norm(sh) < .05: p = p + sh          # it moved since the plan was made
        a = s.err(p - z * .09, R); s.go(p, R, v=.02, tol=.005, settle=26); s.sync()
        sit = f"(before {a[0]:.3f} {a[1]:.2f}, at {((s.eef()[0] - p) @ R).round(3).tolist()} {s.err(p, R)[1]:.2f}, elbow {np.abs(s.q() - q).max():.2f}, thing moved {np.linalg.norm(s.d.xpos[body] - p0):.3f}, touching {s.touching()})"; s.pinch(set(s.geoms(body)))
        if s.width() < .0015 and w > .006 or not s.touch(body): raise Miss("closed on nothing " + sit)
        s.attach(body); z0 = s.d.xpos[body][2]; e, E = s.eef()
        s.go(e + [0, 0, .02], E, v=.005, settle=0); s.go(e + [0, 0, lift], E, v=.015, tol=.02, settle=6)
        if s.d.xpos[body][2] - z0 < lift * .4 or not s.touch(body): raise Miss(f"slipped while lifting, width {s.width():.3f} " + sit)
        s.held["name"] = name; s.held["R0"] = None; bad.pop(); return True
    def touch(s, body):
        n = s.d.ncon; g = s.d.contact.geom[:n]; r = s.root[s.m.geom_bodyid]; o = r[g] == s.root[body]; h = s.hand[g]
        return bool(((o[:, 0] & h[:, 1]) | (o[:, 1] & h[:, 0])).any())
    # ---- place: spots are (x, y, z of the surface); the thing is set down upright
    def place(s, spots, R0=None, yaws=16, gap=.012, away=.30, tries=3, budget=14, here=True, tilt=False, facing=None, over=.10, ignore=None, drop=False, dist=(.55, .62, .68, .74, .8, .92), let=True):
        s._lost = []
        for k in range(tries):
            try: return s._place(spots, R0, yaws, gap, away, budget, here, facing, over, ignore, drop, dist, let)
            except Miss as e:
                s.note(miss="place", why=str(e), k=k)
                if not s.held or not s.touch(s.held["body"]) or k == tries - 1: raise
                here = 'blocked' in str(e) or 'elbow can' in str(e)
    def _fit(s, spots, st, n=24, budget=14, R0=None, yaws=16, gap=.012, over=.10, ignore=None, drop=False, **_):
        """scratch search: from which place, with which arm pose, can the held thing go to one of the spots? spots may carry a rim height as 4th number"""
        h = s.held; body = h["body"]; P, _ = s.cloud(body); R0 = s.upright(body) if R0 is None else R0; best = tight = None; ntight = 0; ntest = 0; why = {}; t0 = time.time(); cur = s.base4(); Q = s.pose(body)[1]
        for b in st:
            s.sync(); s.put_base(b); o = s.d2.site_xpos[s.org].copy(); C = []
            for sp in spots:
                for a in np.arange(yaws) * 2 * np.pi / yaws:
                    Rt = rz(a) @ R0; low = (P @ Rt.T)[:, 2].min(); mid = (P @ Rt.T); mid = (mid.max(0) + mid.min(0)) / 2; rim = sp[3] - sp[2] if len(sp) > 3 else 0
                    for gp in (gap, .005) if not drop else (rim + .015, rim * .6) if rim > .07 else (gap, .03, .06, .10) if drop is True else (gap, .04, .08, .12, .16):
                        X = np.array([sp[0] - mid[0], sp[1] - mid[1], sp[2] - low + gp]) if drop is not True else np.array([sp[0], sp[1], sp[2] - low + gp])
                        E = Rt @ h["R"].T; e = X - E @ h["p"]; r = np.linalg.norm(e - o)
                        if r < .86: C.append((np.linalg.norm(log(E.T @ (rz(wrap(b[2] - cur[2])) @ Q @ h["R"].T))) * .3 + abs(r - .55) + 6 * gp, e, E))
            k = 0
            for sc, e, E in sorted(C, key=lambda x: x[0])[:n * 25]:
                if k >= n: break
                if not s.hand_free(e, E, ignore, .06, .004, why): continue
                if any(np.linalg.norm(e - x) < .03 and np.trace(E.T @ X) > 2.8 for x, X in s.__dict__.setdefault('_lost', [])): continue
                k += 1; ntest += 1; q = s.ik(e, E)
                if q is None: why["ik"] = why.get("ik", 0) + 1; continue
                H = s.hits(q, ignore, pen=.004)
                if H:
                    w = s.m.body(s.m.geom_bodyid[H[0][0]]).name + "|" + s.m.body(s.m.geom_bodyid[H[0][1]]).name; why[w] = why.get(w, 0) + 1; continue
                up = None
                for dv in ([0, 0, over], [0, 0, over / 2], [-.10 * np.cos(b[2]), -.10 * np.sin(b[2]), .03], [-.13 * np.cos(b[2]), -.13 * np.sin(b[2]), .004]):
                    qu = s.ik(e + dv, E, q)
                    if qu is not None and np.abs(qu - q).max() < 1 and not s.hits(qu, ignore, pen=.004): up = (e + dv, qu); break
                if up is not None and np.linalg.norm(b[:2] - cur[:2]) > .02 and not s.roomy(q) and ntight < 25: ntight += 1; tight = tight or (b, e, E, q, up); continue
                if up is None: why["above"] = why.get("above", 0) + 1; continue
                if not s.drivable(b): why['no way there'] = why.get('no way there', 0) + 1; break
                best = (b, e, E, q, up); break
            if best or time.time() - t0 > budget: break
        return best or tight, why, ntest
    def hand_there(s, body, p, R, R0=None, yaws=16, gap=.012, ignore=None, drop=False, facing=None, tries=30, **_):
        """cheap look ahead: holding it like this, would the hand alone fit at one of the places it should go to?"""
        P, _ = s.cloud(body); R0 = s.upright(body) if R0 is None else R0; X, Q = s.pose(body); hp, hR = R.T @ (X - p), R.T @ Q
        for _ in range(tries):
            sp = s._there[s.rng.integers(len(s._there))]; Rt = rz(s.rng.integers(yaws) * 2 * np.pi / yaws) @ R0; V = P @ Rt.T; mid = (V.max(0) + V.min(0)) / 2; E = Rt @ hR.T
            if facing is not None and E[:, 2] @ [np.cos(facing), np.sin(facing), 0] < -.2: continue
            up = gap if not drop else sp[3] - sp[2] + .015 if len(sp) > 3 and s.rng.random() < .5 else .06
            Y = np.array([sp[0], sp[1], sp[2] - V[:, 2].min() + up]) - (np.array([mid[0], mid[1], 0]) if drop is not True else 0)
            if s.hand_free(Y - E @ hp, E, ignore, .06, .004): return True
        return False
    def _place(s, spots, R0, yaws, gap, away, budget, here, facing, over, ignore, drop, dist, let):
        t0 = time.time(); h = s.held
        if not h: raise Miss("hand is empty")
        body = h["body"]; P, _ = s.cloud(body); R0 = s.upright(body) if R0 is None else R0; cur = s.base4(); spots = [np.asarray(x, float) for x in spots]
        c = np.mean(sorted([x[:3] for x in spots], key=lambda x: np.linalg.norm(x[:2] - cur[:2]))[:4], 0); st = ([cur] if here else []) + s.stands(c, facing=facing, dist=dist)
        p, R = s.eef(); X, Q = s.pose(body); h["p"], h["R"] = R.T @ (X - p), R.T @ Q             # refresh how the thing sits in the hand
        best, why, ntest = s._fit(spots, st, 24 if not drop else 50, budget, R0, yaws, gap, over, ignore, drop)
        if not best: best, why2, n = s._fit(spots, [np.array([*x[:3], h_]) for h_ in (.18, 0.0, .32) for x in st[:7] if abs(x[3] - h_) > .07], 24, budget, R0, yaws, gap, over, ignore, drop); ntest += n; why.update(why2)
        if not best: raise Miss(f"no way to place ({ntest} tested from {len(st)} places) {sorted(why.items(), key=lambda x: -x[1])[:3]}")
        b, e, E, q, (pu, qu) = best; s.note(place=h.get("name"), move=round(float(np.linalg.norm(b[:2] - cur[:2])), 2), plan_s=round(time.time() - t0, 1))
        if s.goto(b):
            if not s.touch(body): s.snap("dropped"); s.detach(); raise Miss("dropped on the way")
            fit = s._fit(spots, [s.base4()], 60, 5, R0, yaws, gap, over, ignore, drop)[0]      # the wheels stop a little off: fit again from where it really stands
            if fit: b, e, E, q, (pu, qu) = fit
        want = e + E @ h["p"]
        s._lost.append((e, E)); s.reach(pu, E, q=qu, ignore=ignore); s.go(e, E, v=.02, tol=.008, settle=12, stop=lambda: s.landed() and s.err(e, E)[0] < .02); a = s.err(e, E)
        if not s.touch(body): s.snap("lost"); s.detach(); raise Miss("lost it before setting it down")
        if a[0] > .03 or a[1] > .2: s.go(pu, E, v=.02, settle=4); raise Miss(f"not where it should be let go (off {a[0]:.2f} {a[1]:.2f})")
        d = want - s.d.xpos[body]; d[2] = 0
        if .012 < np.linalg.norm(d) < .10: s.go(e + d, E, v=.015, tol=.008, settle=10)        # it shifted in the hand: aim the thing, not the hand
        if let: s.release(away); s.note(set_down=(s.d.xpos[body] - want).round(3).tolist(), shifted=round(float(np.linalg.norm(d)), 3))
        return True
    def landed(s):
        """the held thing stands on something"""
        n = s.d.ncon; g = s.d.contact.geom[:n]; r = s.root[s.m.geom_bodyid]; o = r[g] == s.root[s.held["body"]]; w = ~s.robot[g] & ~np.isin(r[g], [s.root[x] for x in s.held["load"]]); return bool(((o[:, 0] & w[:, 1] & ~o[:, 1]) | (o[:, 1] & w[:, 0] & ~o[:, 0])).any())
    def release(s, away=.30):
        body = s.held["body"] if s.held else None; T = s.eef()
        for _ in range(4): s.step(T)             # stop pressing before letting go
        s.gripper(False, 6); s.detach(); p, E = s.eef(); z = E[:, 2]
        d = .10 if body is None else float(np.clip(((p - s.points(body)[0]) @ z).max() + TIP + .025, .06, .28))     # all the way off it, however deep the hand reached around it
        s.go(p - z * d, E, v=.03, settle=3)
        if body is not None and away: s.leave(body, away)
    def leave(s, body, away=.30):
        """get the hand clear of a thing"""
        f = lambda: np.linalg.norm(s.eef()[0] - s.d.xpos[body]) > away
        if f(): return s.wait(2)
        s.tuck()
        for dz in (.1, .1, .1):
            if f(): return
            s.go(s.eef()[0] + [0, 0, dz], v=.04, settle=3)
        b = s.base()
        if not f(): 
            try: s.drive([b[0] - .25 * np.cos(b[2]), b[1] - .25 * np.sin(b[2]), b[2]])
            except Miss: pass
    def upright(s, body):
        """orientation the thing had when the episode began, yaw removed later"""
        return s.start_R[body] if body in getattr(s, "start_R", {}) else s.pose(body)[1]
    def remember(s): s.start_R = {b: s.pose(b)[1] for b in s.env.obj_body_id.values()}
    # ---- surfaces
    def ray_down(s, x, y, z, skip=None):
        """height of what is below (x, y, z)"""
        g = np.zeros(1, np.int32); grp = None; o = np.array([x, y, z], float); dist = 0.0
        for _ in range(20):
            r = mujoco.mj_ray(s.m2, s.d, o, np.array([0, 0, -1.0]), None, 1, -1, g)
            if r < 0: return None, -1
            hit = g[0]
            if s.on[hit] and not s.robot[hit] and (skip is None or not skip(hit)): return o[2] - r, hit
            o = o - [0, 0, r + 1e-4]
        return None, -1
    def inside(s, name, off=((0, 0),)):
        """spots in the middle of a container, at the height of whatever lies there"""
        c = s.obj(name) if isinstance(name, str) else name; p = s.d.xpos[c]; h = s.held and s.root[s.held["body"]]; o = []
        for dx, dy in off:
            for up in (.25, .10, .02):           # under a shelf the look from above has to start lower
                z, _ = s.ray_down(p[0] + dx, p[1] + dy, s.top(c) + up, lambda g: s.root[s.m.geom_bodyid[g]] == h)
                if z is None or z < s.top(c) + .01: break
            if z is not None: o.append((p[0] + dx, p[1] + dy, z, s.top(c)))
        return o
    def top(s, body): return s.points(body)[0][:, 2].max()
