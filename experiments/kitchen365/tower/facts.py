"""What a level can measure in the kitchen, and fitness functions over it. A fitness function is a dict {expression: price}; an expression
is made of the facts below, 0 to 1 (clipped), such as "inside(cup_1, bowl_1)" or "1 - open(fridge_1, freezer)". Names need no quotes."""
import re
import numpy as np
from arm import Miss
from robocasa.models.fixtures import *
from plans_unseen import in_
from plans_seen import burners
canon = lambda fn, a: f"{fn}({','.join(str(x) for x in a)})"
class Names(dict):
    def __missing__(s, k): return k                       # a bare word stands for itself
class Facts:
    FN = "inside on held open joint dist beside running water under_water on_burner floor clear hand_empty near upright pressed tilted soaked secs_running lid pos_x pos_y pos_z elapsed at_aim".split()
    def __init__(s, b, S): s.b, s.S, s.ev, s.t, s.c = b, S, {}, -1, {}; s.own, s.mem = {}, {}; s.start = {k: b.pose(b.obj(k))[1].copy() for k in b.env.obj_body_id}
    def track(s):
        """things that only show over time; called ten times a second"""
        b = s.b; dt = .1
        if b.held:
            k = next((n for n, o in s.S.names.items() if b.obj(o) == b.held["body"]), None)
            if k: a = np.degrees(np.arccos(np.clip(s.start[s.S.names[k]][:, 2] @ b.pose(b.held["body"])[1][:, 2], -1, 1))); s.ev[f"tilted({k})"] = max(a, s.ev.get(f"tilted({k})", 0))
        for n, f in b.env.fixtures.items():
            if isinstance(f, Sink) and f.get_handle_state(b.env)["water_on"]:
                for k in s.S.names:
                    if s.under_water(k): s.ev[f"soaked({k})"] = s.ev.get(f"soaked({k})", 0) + dt
            if isinstance(f, Microwave) and f.get_state()["turned_on"]: s.ev[f"secs_running({n})"] = s.ev.get(f"secs_running({n})", 0) + dt
    def get(s, fn, a):
        if fn == "at_aim": return float(s.at_aim())          # the aim can change within one tick
        if s.b.t != s.t: s.t, s.c = s.b.t, {}
        if fn in s.own: return Want(s, {canon(fn, a): 1}).raw(fn, a)
        k = canon(fn, a)
        if k not in s.c: s.c[k] = float(getattr(s, fn)(*a))
        return s.c[k]
    def see(s, x):
        """all there is to know about a thing by its name, for facts a mind makes itself"""
        b = s.b
        if x == "base": c = b.base(); return dict(pos=np.array([c[0], c[1], 0.]), heading=float(c[2]))
        if x == "hand": p, R = b.eef(); return dict(pos=np.array(p), turned=np.array(R), touching=[str(n) for n in b.touching()])
        if x in s.S.names: k = s.S.names[x]; i = b.obj(k); return dict(pos=b.d.xpos[i].copy(), turned=b.pose(i)[1].copy(), points=b.points(i)[0].copy(), in_or_on=list(s.S.where(k)))
        f = s.S.f(x); return dict(pos=np.array(f.pos, float), size=np.array(f.size, float), joints={j[len(f.naming_prefix):]: b.jval(b.jid(j)) for j in s.S.joints(f)})
    # ---- the facts
    def lies(s, x, seen=()):
        """everything x is in or on, through other things: the cup in the bowl on the shelf is on the shelf"""
        W = set()
        for w in s.S.where(s.S.o(x)):
            if w == "the hand" or w == x or w in seen: continue
            if w in s.S.names:
                if s.b.d.xpos[s.b.obj(s.S.names[w])][2] > s.b.d.xpos[s.b.obj(s.S.o(x))][2] + .03 or not in_(s.b, s.S.o(x), s.S.names[w]): continue
                W |= {w} | s.lies(w, (*seen, x))
            else: W.add(w)
        return W
    def inside(s, x, y, part=None):
        if y not in s.S.names: s.S.f(y)
        return any(w == y and part is None or w.startswith(f"{y}/") and (part is None or str(part) in w[len(y) + 1:]) for w in s.lies(x))
    on = inside
    def held(s, x): b = s.b; return bool(b.held and b.held["body"] == b.obj(s.S.o(x)) and b.touch(b.held["body"]))
    def hand_empty(s): return not s.b.held
    def open(s, f, part=None):
        b = s.b; f = s.S.f(f)
        if isinstance(f, Fridge): N = f._freezer_door_joint_names if part == "freezer" else f._fridge_door_joint_names; return np.mean(list(f.get_joint_state(b.env, list(N)).values()))
        if isinstance(f, Blender): return 1 - s.lid(next(n for n, x in b.env.fixtures.items() if x is f))
        L = b.joints(f); return np.mean([(b.jval(b.jid(n)) - c) / (o - c) for n, c, o in L]) if L else 1.0
    def joint(s, f, j): return s.b.jval(s.b.jid(s.S.f(f).naming_prefix + j))
    def P(s, x): return s.b.d.xpos[s.b.obj(s.S.names[x])] if x in s.S.names else np.asarray(s.S.f(x).pos)
    def pos_x(s, x): return s.P(x)[0]
    def pos_y(s, x): return s.P(x)[1]
    def pos_z(s, x): return s.P(x)[2]
    def dist(s, x, y): return np.linalg.norm(s.P(x)[:2] - s.P(y)[:2])
    def beside(s, x, y): e = s.b.env.objects; return s.dist(x, y) < e[s.S.o(x)].horizontal_radius + e[s.S.o(y)].horizontal_radius + .12 and abs(s.pos_z(x) - s.pos_z(y)) < .15
    def running(s, f):
        f = s.S.f(f); v = getattr(f, "_turned_on", None); v = f.get_state().get("turned_on", 0) if v is None and isinstance(f, (Microwave, CoffeeMachine)) else v; return any(v.values()) if isinstance(v, dict) else bool(v)
    def water(s, f): return bool(s.S.f(f).get_handle_state(s.b.env)["water_on"])
    def under_water(s, x):
        for f in s.b.env.fixtures.values():
            if isinstance(f, Sink):
                q = s.b.d.site(f.water_site.get("name")).xpos; p = s.P(x)
                if np.linalg.norm(p[:2] - q[:2]) < .10 and p[2] < q[2] + .02: return 1
        return 0
    def on_burner(s, x, f, n): f = s.S.f(f); return dict(burners(s.b, f)).get(n) is not None and f.check_obj_location_on_stove(env=s.b.env, obj_name=s.S.o(x), threshold=.15) == n
    def floor(s, x): return s.P(x)[2] < .25
    def clear(s, x): return np.linalg.norm(s.b.eef()[0] - s.P(x)) > .25
    def near(s, f): f = s.S.f(f); x = s.b.base(); a = s.b.facing(f); return np.linalg.norm(x[:2] - np.asarray(f.pos[:2])) < max(1.1, max(f.size[:2]) / 2 + .7) and np.cos(x[2] - a) > .8
    def upright(s, x): k = s.S.o(x); return s.start[k][:, 2] @ s.b.pose(s.b.obj(k))[1][:, 2] > .95
    def lid(s, f): f = s.S.f(f); return bool(np.linalg.norm(s.b.d.body(f"{f.blender_lid.name}_main").xpos - np.asarray(f.get_lid_closed_pos(s.b.env))) < .03) if getattr(f, "blender_lid", None) is not None else 0
    def pressed(s, f, n): return s.ev.get(canon("pressed", (f, n)), 0)
    def tilted(s, x): return s.ev.get(f"tilted({x})", 0)
    def soaked(s, x): return s.ev.get(f"soaked({x})", 0)
    def secs_running(s, f): return s.ev.get(f"secs_running({f})", 0)
    aim = None
    def at_aim(s):
        """level 1 only: is the hand (or the base) where the level above wants it?"""
        a = s.aim; b = s.b
        if not a: return 0
        if a["kind"] == "reach": e = b.err(a["p"], a["R"]); return e[0] < .05 and e[1] < .35
        c = b.base4(); g = a["goal"]; return np.linalg.norm(c[:2] - g[:2]) < .10 and abs(np.arctan2(np.sin(c[2] - g[2]), np.cos(c[2] - g[2]))) < .15
class Want:
    """a fitness function: what is worth how much"""
    def __init__(s, facts, terms, t0=0):
        s.f, s.t0 = facts, t0; s.terms = {str(k): float(v) for k, v in terms.items()}
        if not s.terms: raise Miss("an empty fitness function")
        s.calls = [(m[1], tuple(a.strip().strip("'\"") for a in m[2].split(",") if a.strip())) for k in s.terms for m in re.finditer(r"(\w+)\(([^()]*)\)", k) if m[1] in Facts.FN or m[1] in facts.own]
        s.code = {k: compile(k, k, "eval") for k in s.terms}; s.values()
    def raw(s, fn, a): return float(s.names()[fn](*a))
    def names(s, over=None):
        """the words of an expression: the facts below, and the facts the levels made themselves, which are built from them"""
        over = over or {}; moved = over.get("@moved", ()); N = Names(min=min, max=max, abs=abs, clip=lambda x, a=0, b=1: min(max(x, a), b))
        def fact(fn):
            def g(*a):
                k = canon(fn, a)
                if k in over: return over[k]
                if fn == "elapsed": return (s.f.b.t - s.t0) / 20
                return 0.0 if fn in ("inside", "on") and a and a[0] in moved else s.f.get(fn, a)
            return g
        for fn in Facts.FN: N[fn] = fact(fn)
        def made(fn, src):
            def g(*a):
                k = canon(fn, a)
                if k in over: return over[k]
                E = dict({f: N[f] for f in Facts.FN}, **{f: N[f] for f in s.f.own if f != fn and f in N}, see=s.f.see, mem=s.f.mem.setdefault(k, {}), secs=s.f.b.t / 20, np=np, Miss=Miss); exec(compile(src, f"<fact {fn}>", "exec"), E); return float(E["value"](*a))
            return g
        for fn, src in s.f.own.items(): N[fn] = made(fn, src)
        return N
    def values(s, over=None):
        """each term now, or as a skill forecasts it: over = {fact: value}, moved = things that leave where they are"""
        N = s.names(over)
        o = {}
        for k, c in s.code.items():
            try: o[k] = float(np.clip(float(eval(c, {"__builtins__": {}}, N)), 0, 1))
            except (TypeError, NameError, ValueError, KeyError, IndexError, StopIteration, AttributeError, ZeroDivisionError) as e: raise Miss(f"cannot measure {k}: {type(e).__name__} {e}")
        return o
    def gain(s, now, then): return sum(p * (then[k] - now[k]) for k, p in s.terms.items()) / max(sum(abs(p) for p in s.terms.values()), 1e-9)
    def done(s, v=None): v = v or s.values(); return all(v[k] > .97 if p > 0 else v[k] < .03 for k, p in s.terms.items())
    def __str__(s): return "{" + ", ".join(f'"{k}": {p:g}' for k, p in s.terms.items()) + "}"
