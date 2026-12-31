"""The body's skills as words, for a mind that has never seen the task's source: a description of the scene, and one function per word.
Nothing here knows which task is running, and nothing here says whether the task counts as solved."""
import numpy as np
from arm import Miss, Over, wrap, exp
from robocasa.models.fixtures import *
from plans_seen import basin, light, on_part, over, spot, burners, near
from plans_unseen import move, fill, beside, surface, fridge, on, in_, mine, geoms, pour, close as shut
KINDS = (Oven, Stove, Sink, Microwave, Fridge, Toaster, ToasterOven, Dishwasher, CoffeeMachine, StandMixer, Blender, ElectricKettle, Counter, Drawer, Cabinet)
class Scene:
    def __init__(s, b):
        s.b = b; e = b.env; s.names = {}; n = {}
        for k in e.objects:                                    # things are called what they are, not what the task's source calls them
            w = e.get_obj_lang(k).replace(" ", "_"); n[w] = n.get(w, 0) + 1; s.names[f"{w}_{n[w]}"] = k
        s.start = b.base(); s.named = set()          # named: fixtures a step has spoken of
    def o(s, x):
        if x in s.names: return s.names[x]
        raise Miss(f"there is no object called {x}")
    def f(s, x):
        if x in s.b.env.fixtures: return s.b.env.fixtures[x]
        raise Miss(f"there is no fixture called {x}")
    def joints(s, f): return [s.b.m.joint(i).name for i in range(s.b.m.njnt) if f.naming_prefix and s.b.m.joint(i).name.startswith(f.naming_prefix) and s.b.m.joint(i).type != 0]
    def buttons(s, f): return [s.b.m.geom(i).name[len(f.naming_prefix):].lstrip("_") for i in range(s.b.m.ngeom) if "button" in s.b.m.geom(i).name and s.b.m.geom(i).name.startswith(f.naming_prefix)]
    def where(s, k):
        """what an object touches, and which shelf or compartment it is in"""
        b = s.b; me = b.root[b.obj(k)]; inv = {b.root[b.obj(v)]: n for n, v in s.names.items()}; T = set(); p = b.d.xpos[b.obj(k)]
        for g in b.d.contact.geom[:b.d.ncon]:
            for x, y in (g, g[::-1]):
                if b.root[b.m.geom_bodyid[x]] != me or b.root[b.m.geom_bodyid[y]] == me: continue
                r = b.root[b.m.geom_bodyid[y]]; n = b.m.body(b.m.geom_bodyid[y]).name
                T.add(inv[r] if r in inv else "the hand" if b.robot[y] else next((fn for fn, fx in sorted(b.env.fixtures.items(), key=lambda t: -len(t[0])) if fx.naming_prefix and n.startswith(fx.naming_prefix.rstrip("_"))), n))
        for n in list(T):
            fx = b.env.fixtures.get(n)
            for reg, S in (fx.get_int_sites(relative=False).items() if fx and hasattr(fx, "get_int_sites") else ()):
                p0, px, py, pz = map(np.asarray, S); d = p - p0
                if all(-.05 < d @ (v - p0) / max((v - p0) @ (v - p0), 1e-9) < 1.05 for v in (px, py)) and -.02 < d[2] < pz[2] - p0[2] + .02 and not isinstance(fx, Counter): T.discard(n); T.add(f"{n}/{reg}")
        return sorted(T)
    def seen(s, far=1.7):
        """fixtures worth telling about: machines, tables, and the cupboards and drawers that are near or hold something"""
        b = s.b; hold = {w.split("/")[0] for k in s.names.values() for w in s.where(k)}; o = []
        for n, f in b.env.fixtures.items():
            if not isinstance(f, KINDS) or type(f).__name__ in ("PanelCabinet", "HousingCabinet"): continue
            ajar = any(abs(b.jval(b.jid(j))) > .1 * max(abs(np.diff(b.m.jnt_range[b.jid(j)])[0]), .1) for j in s.joints(f))
            if isinstance(f, (Drawer, Cabinet)) and n not in hold and not ajar and n not in s.named and np.linalg.norm(np.asarray(f.pos[:2]) - s.start[:2]) > far: continue
            o.append((np.linalg.norm(np.asarray(f.pos[:2]) - s.start[:2]), n, f))
        return sorted(o, key=lambda t: t[0])
    def tell(s, brief=False):
        b = s.b; L = []; x = b.base(); L.append(f"robot base at ({x[0]:.2f}, {x[1]:.2f}) facing {np.degrees(x[2]):.0f} deg; in the hand: {next((n for n, k in s.names.items() if b.held and b.obj(k) == b.held['body']), 'nothing')}")
        L.append("OBJECTS (name, position, size x y z in m, what it touches)")
        for n, k in s.names.items(): p = b.d.xpos[b.obj(k)]; z = np.ptp(b.points(b.obj(k))[0], 0); L.append(f"  {n} ({p[0]:.2f} {p[1]:.2f} {p[2]:.2f}) {z[0]:.2f}x{z[1]:.2f}x{z[2]:.2f} on/in: {', '.join(s.where(k)) or 'air'}" + (" LIES ON THE FLOOR, out of reach" if p[2] < .25 else ""))
        L.append("FIXTURES" + (" that open or hold something" if brief else " (nearest to where the robot started first; joints as value [range]; cupboards and drawers further away are left out)"))
        stools = [f.pos[:2] for f in b.env.fixtures.values() if type(f).__name__ == "Stool"]
        for d, n, f in s.seen():
            t = type(f).__name__; J = []
            for j in s.joints(f): lo, hi = b.m.jnt_range[b.jid(j)]; k = 2 if abs(hi - lo) > .1 else 4; J.append(f"{j[len(f.naming_prefix):]}={b.jval(b.jid(j)):.{k}f}[{lo:.{k}f},{hi:.{k}f}]")
            if brief and not J: continue
            reg = list(f.get_int_sites(relative=False)) if hasattr(f, "get_int_sites") and not isinstance(f, Counter) else []
            seat = isinstance(f, Counter) and any(np.linalg.norm(np.asarray(q) - f.pos[:2]) < max(f.size[:2]) / 2 + .6 for q in stools)
            extra = ""
            if isinstance(f, Stove): extra = " burners: " + " ".join(k for k, v in f.burner_sites.items() if v is not None)
            if isinstance(f, (Microwave,)): extra = f" running: {f.get_state()['turned_on']}"
            if isinstance(f, Sink): h = f.get_handle_state(b.env); extra = f" water running: {h['water_on']}, spout: {h['spout_ori']}"
            L.append(f"  {n} {t}{' (dining counter, stools here)' if seat else ''} at ({f.pos[0]:.2f} {f.pos[1]:.2f} {f.pos[2]:.2f}), {d:.1f} m" + (f" compartments: {' '.join(reg)}" if reg else "") + (f" joints: {' '.join(J)}" if J else "") + (f" buttons: {' '.join(s.buttons(f))}" if s.buttons(f) else "") + extra)
        return "\n".join(L)
WORDS = """{"do":"open","what":FIXTURE}  or "close": doors and drawers. For a fridge add "part":"fridge" or "freezer". Closing a blender puts its lid on, opening it takes the lid off and lays it on the counter.
{"do":"put","obj":OBJECT,"in":OBJECT}: into or onto a bowl, plate, tray, pan, board, or any other object. Optional "avoid":[OBJECTS already there].
{"do":"put","obj":OBJECT,"in":FIXTURE}: into a cabinet, fridge, microwave, drawer, sink, toaster oven rack, dishwasher rack, coffee machine (under its spout). Optional "part": a compartment name as listed (for a sink "under_water" puts it below the tap).
{"do":"put","obj":OBJECT,"on":COUNTER}: on a counter or table. Optional "near": OBJECT or FIXTURE to stay close to.
{"do":"put","obj":OBJECT,"beside":OBJECT}: next to it, on the same surface. Optional "gap":[min,max] distance between the two middles in m.
{"do":"put","obj":OBJECT,"burner":NAME,"in":STOVE}: a pan or kettle onto a burner.
   every "put" picks the thing up first; whatever lies in a bowl, on a plate or tray comes along. Optional "grasp":"top"|"side"|"any".
{"do":"press","what":FIXTURE,"button":NAME}
{"do":"turn","what":FIXTURE,"joint":NAME,"to":VALUE}: moves any listed joint to a value in its range (knob, lever, tap handle, spout, lid, mixer head, timer, rack). Knobs and handles are gripped and turned, the rest is pushed or pulled.
{"do":"pour","obj":OBJECT,"onto":OBJECT}: tips a pan over a plate.
{"do":"tilt","obj":OBJECT,"deg":N up to 60,"secs":N up to 20}: picks it up if needed, leans it over by that angle, keeps it so, and levels it again; it stays in the hand, so put it back afterwards.
{"do":"go","to":FIXTURE}: drive to stand in front of it.   {"do":"back_up"}: roll 25 cm back.   {"do":"wait","secs":N up to 20}   {"do":"let_go"}: put down whatever is held."""
MANUAL = """Notes on the machines: a stove knob is off at 0; |value| from 0.35 to 1.39 is low, above 1.4 high. The tap runs when handle_joint is between 0.4 and 3.1 (0.8 is good). The spout points right (as seen facing the sink) above 0.55, left below -0.55. A toaster lever goes down to the end of its range furthest from where it is. A drawer, oven rack or dishwasher rack is out at the end of its range away from 0. A microwave runs only with its door closed, after its start button is pressed. A toaster oven or timer knob runs when its time joint is well above 0. The coffee machine starts with one of its start buttons. Nothing may still be in the hand when the job is finished, and the hand should be clear of the things it placed."""
def tilt(b, w, secs):
    """lean what is held over by an angle, keep it so, and level it again; the hand stays where it is"""
    p, R = b.eef(); c = b.d.xpos[b.held["body"]].copy(); best = None
    for up in (.06, .12, .02):
        for a in np.arange(8) * np.pi / 4:
            ax = np.array([np.cos(a), np.sin(a), 0]); b.sync(); q = b.q(); ok = True
            for k in range(1, 7):
                Q = exp(ax * w * k / 6); q = b.ik(c + [0, 0, up] + Q @ (p - c), Q @ R, q)
                if q is None or b.hits(q, pen=.004): ok = False; break
            if ok: best = up, ax; break
        if best: break
    if not best: raise Miss("no room to tilt it here")
    up, ax = best; f = lambda k: (c + [0, 0, up] + exp(ax * w * k) @ (p - c), exp(ax * w * k) @ R); b.go(*f(0), v=.02, settle=4); n = max(12, int(w / .02))
    for k in range(1, n + 1): b.step(f(k / n))
    for _ in range(int(20 * secs) + 6): b.step(f(1))
    for k in range(1, n + 1): b.step(f(1 - k / n))
    b.go(*f(0), v=.02, settle=4)
    if not b.touch(b.held["body"]): b.detach(); raise Miss("lost it while tilting")
def do(b, S, s):
    """carry out one step, or raise Miss with the reason"""
    S.named |= {v for v in s.values() if isinstance(v, str) and v in b.env.fixtures}; e = b.env; w = s.get("do"); b.round = 0; b.skip = None
    if w in ("open", "close"):
        f = S.f(s["what"]); to = 1.0 if w == "open" else 0.0
        if isinstance(f, Fridge): return fridge(b, to, s.get("part", "fridge"), f)
        if isinstance(f, Blender) and w == "close":
            if f.blender_lid is None: raise Miss("this blender has no lid")
            lid = b.m.body(f"{f.blender_lid.name}_main").id; b.start_R[lid] = b.start_R.get(lid, b.pose(lid)[1]); g = np.asarray(f.get_lid_closed_pos(e)); low = b.points(lid)[0][:, 2].min() - b.d.xpos[lid][2]; b.pick("blender lid", body=lid); return b.place([(g[0], g[1], g[2] + low)], drop=True, away=.2)
        if isinstance(f, Blender) and w == "open":
            if f.blender_lid is None: raise Miss("this blender has no lid")
            lid = b.m.body(f"{f.blender_lid.name}_main").id; b.start_R[lid] = b.start_R.get(lid, b.pose(lid)[1])
            if not (b.held and b.held["body"] == lid): b.pick("blender lid", body=lid, lift=.14)
            x = np.asarray(f.pos); C = sorted([c for c in e.fixtures.values() if isinstance(c, Counter)], key=lambda c: np.linalg.norm(np.asarray(c.pos[:2]) - x[:2]))
            T = [z for c in C[:3] for z in surface(b, c, x, reach=.6, margin=.08, most=12)]
            if not T: raise Miss("no free counter near the blender")
            return b.place(T, away=.25)
        L = b.joints(f); D = lambda: [(b.jval(b.jid(n)) - c) / (o - c) for n, c, o in L]
        if w == "close" and hasattr(f, "is_closed") and not isinstance(f, Drawer): shut(b, f)
        else: b.door(f, to)
        b.wait(2); bad = [(n[len(f.naming_prefix):], round(v, 2)) for (n, _, _), v in zip(L, D()) if abs(v - to) > (.12 if to else .03)]
        if bad: raise Miss(f"not {w} yet, share open: {bad}")
        return
    if w == "press":
        f = S.f(s["what"]); g = [i for i in range(b.m.ngeom) if b.m.geom(i).name.startswith(f.naming_prefix) and b.m.geom(i).name[len(f.naming_prefix):].lstrip("_") == s["button"]]
        if not g: raise Miss(f"no button {s['button']} on {s['what']}")
        felt = [False]; T = set(g); v = b.via
        def hit(): felt[0] = felt[0] or any(x in T and b.hand[y] or y in T and b.hand[x] for x, y in b.d.contact.geom[:b.d.ncon]); return felt[0]
        if isinstance(f, Microwave): b.press(g, lambda: f.get_state()["turned_on"] == ("start" in s["button"]))
        else: b.press(g, hit)
        return b.tuck()
    if w == "turn":
        f = S.f(s["what"]); n = f.naming_prefix + s["joint"]; j = b.jid(n); lo, hi = b.m.jnt_range[j]; to = float(np.clip(s["to"], lo, hi)) if hi > lo else float(s["to"]); q = s["joint"]
        if any(k in q for k in ("knob", "time", "temp")): b.work(n, to, tol=.12, turn=True, kinds=("hold",))
        elif "lever" in q: b.work(n, to, kinds=("push",), tol=.1 * abs(hi - lo))
        elif "handle" in q or "spout" in q: b.work(n, to, tol=.25)
        else: b.work(n, to, tol=.03 * max(abs(hi - lo), .1))
        b.wait(3); v = b.jval(j)
        if abs(v - to) > max(.25 * abs(hi - lo) if "lever" in q else .12 * max(abs(hi - lo), .1), .3 if "knob" in q or "time" in q or "handle" in q else 0): raise Miss(f"{q} ended at {v:.2f}, asked for {to:.2f}")
        return
    if w == "go":
        f = S.f(s["to"]); b.tuck()
        a = b.facing(f); u = np.array([np.cos(a), np.sin(a)])
        for x in [np.array([*(np.asarray(f.pos[:2]) - u * r), a, b.lift_h()]) for r in (.75, .8, .85, .9, 1.0, 1.1)] + b.stands(np.asarray(f.pos[:2]), dist=(.7, .8, .9, 1.0, 1.2), facing=a):
            if not b.nav_free(x): continue
            if b.drivable(x): return b.goto(x)
        raise Miss("no free place in front of it")
    if w == "back_up": x = b.base(); return b.drive([x[0] - .25 * np.cos(x[2]), x[1] - .25 * np.sin(x[2]), x[2]], tol=(.05, .1))
    if w == "wait": return b.wait(int(20 * min(float(s.get("secs", 1)), 20)))
    if w == "let_go": return b.release(.15) if b.held else None
    if w == "pour": b.held and b.obj(S.o(s["obj"])) == b.held["body"] or b.pick(S.o(s["obj"])); return pour(b, S.o(s["obj"]), None, S.o(s["onto"]))
    if w == "tilt":
        x = S.o(s["obj"]); b.held and b.obj(x) == b.held["body"] or b.pick(x)
        return tilt(b, float(np.radians(np.clip(s.get("deg", 20), 0, 60))), float(np.clip(s.get("secs", 1), 0, 20)))
    if w != "put": raise Miss(f"unknown word {w}")
    x = S.o(s["obj"]); k = {}; g = s.get("grasp", "any"); part = s.get("part")
    if b.held and b.held["body"] != b.obj(x): b.release(.15)
    if g == "side": f_ = b.base()[2]; k["pick"] = dict(prefer=(np.cos(f_), np.sin(f_), -.25))
    elif g == "top": k["pick"] = dict(prefer=(0, 0, -1))
    if "beside" in s:
        y = S.o(s["beside"]); r = (e.objects[x].horizontal_radius + e.objects[y].horizontal_radius); lo, hi = s.get("gap") or (r + .01, r + .10); return move(b, x, lambda: beside(b, y, None, lo, hi) or beside(b, y, None, lo, hi + .08), **k)
    t = s.get("in") or s.get("on")
    if t in S.names: y = S.names[t]; return fill(b, x, y, [S.o(a) for a in s.get("avoid", []) if S.o(a) != x], n=2, **k)
    f = S.f(t); k["facing"] = b.facing(f)
    if isinstance(f, Counter):
        c = s.get("near"); k.pop("facing"); p = b.d.xpos[b.obj(S.names[c])] if c in S.names else np.asarray(S.f(c).pos) if c else None
        def spots():
            if p is not None: return surface(b, f, p, reach=.35, margin=.08) or surface(b, f, p, reach=.8, margin=.08)
            p0, px, py, _ = map(np.asarray, f.get_ext_sites(relative=False)); me = b.base()[:2]; T = sorted([p0 + (px - p0) * u + (py - p0) * v for u in (.15, .4, .6, .85) for v in (.25, .75)], key=lambda q: np.linalg.norm(q[:2] - me)); return [z for q in T[:4] for z in surface(b, f, q, reach=.21, margin=.09, most=6)]
        return move(b, x, spots, **k)
    if isinstance(f, Sink):
        if part == "under_water":
            q = b.d.site(f.water_site.get("name")).xpos.copy(); rim = basin(b, f)[0][3]; return move(b, x, lambda: [(q[0] + i, q[1] + j, z, rim) for i, j in ((0, 0), (.03, 0), (-.03, 0), (0, .03), (0, -.03)) for z in [b.ray_down(q[0] + i, q[1] + j, q[2] - .02, mine(b))[0]] if z is not None], drop=True, **k)
        k.pop("facing")
        def spots():
            B = basin(b, f)
            if part:
                p0, px, py, _ = map(np.asarray, f.get_int_sites(relative=False)[part]); c = (px + py)[:2] / 2; B = sorted([(*z[:3], B[0][3]) for z in b.room(f, margin=.10, level=.08, region=part)] or B, key=lambda z: np.linalg.norm(np.asarray(z[:2]) - c))
            return B
        return move(b, x, spots, drop="middle", **k)
    if isinstance(f, Stove):
        l = s.get("burner") or burners(b, f)[0][0]
        if l not in dict(burners(b, f)): raise Miss(f"no usable burner {l}; there are {list(dict(burners(b, f)))}")
        k.pop("facing"); return move(b, x, lambda: over(b, f, l), drop=True, **k)
    if isinstance(f, CoffeeMachine): return move(b, x, lambda: [spot(b, f.naming_prefix + "receptacle_place_site")], drop=True, **{"pick": dict(prefer=(np.cos(k["facing"]), np.sin(k["facing"]), -.25)), **k})
    if isinstance(f, (ToasterOven, Dishwasher)):
        R = [j for j in S.joints(f) if ("rack" in j or "tray" in j) and (not part or part in j)] or [j for j in S.joints(f) if "rack" in j or "tray" in j]; R = max(R, key=lambda j: abs(b.jval(b.jid(j)))); ok = lambda: on_part(b, R)[:12]
        return move(b, x, lambda: ok() or b.room(f, margin=.05, n=(9, 4), level=.06)[:24], drop="middle" if isinstance(f, Dishwasher) else True, **k)
    if isinstance(f, (StandMixer, Blender)) and hasattr(f, "get_int_sites"):
        rim = max(float(v[3][2]) for v in f.get_int_sites(relative=False).values()); return move(b, x, lambda: [(*z[:3], max(rim, z[2] + .08)) for z in b.room(f, margin=.04, level=.12)[:16]], drop="middle", **k)          # over the rim of a deep bowl: let go above it
    if isinstance(f, Drawer) and b.jval(b.jid(S.joints(f)[0])) == 0: raise Miss("the drawer is closed")
    return move(b, x, lambda: b.room(f, margin=.08, region=part)[:16] or b.room(f, margin=.05, region=part)[:16], **k)
