"""Plans for the composite_unseen tasks. Each was first written from the task's source and tried once before any repair (note "first" in the ledger)."""
import numpy as np
from arm import Miss, Over, wrap, exp, log, rz
from mind import task
from robocasa.models.fixtures import *
# ---- small helpers, in the plans' own words
def dist(b, x, y): return float(np.linalg.norm(b.bodypos(b.obj(x))[:2] - b.bodypos(b.obj(y))[:2]))
def geoms(b, fx): n = set(fx.contact_geoms) if fx else set(); return {g for g in range(b.m.ngeom) if b.m.geom(g).name in n or b.m.geom(g).name.startswith(fx.naming_prefix)}
def mine(b):
    """what to look through: the thing in the hand (or about to be) and what lies in it"""
    x = b.held["body"] if b.held else getattr(b, "skip", None); h = set() if x is None else {b.root[y] for y in [x, *(b.held["load"] if b.held else b.load(x))]}
    return lambda g: b.root[b.m.geom_bodyid[g]] in h
def on(b, name, avoid=(), frac=.5, most=10):
    """spots on a plate, tray or board, away from what lies on it already"""
    c = b.obj(name); p = b.d.xpos[c]; r = b.env.objects[name].horizontal_radius * frac; A = [b.d.xpos[b.obj(a)][:2] for a in avoid]; o = []
    for x in np.linspace(-r, r, 7):
        for y in np.linspace(-r, r, 7):
            if np.hypot(x, y) > r: continue
            for up in (.25, .10, .02):           # under a shelf the look from above has to start lower
                z, g = b.ray_down(p[0] + x, p[1] + y, b.top(c) + up, mine(b))
                if z is None or z < b.top(c) + .01: break
            if z is None or b.root[b.m.geom_bodyid[g]] != b.root[c]: continue
            o.append((np.hypot(x, y) - 2 * min([.15] + [np.linalg.norm(p[:2] + (x, y) - a) for a in A]), (p[0] + x, p[1] + y, z, b.top(c))))
    return [s for _, s in sorted(o, key=lambda t: t[0])][:most]
def beside(b, name, fx=None, lo=.06, hi=.13, most=24, z=None):
    """free spots in a ring around a thing, on what it stands on"""
    c = b.obj(name); p = b.d.xpos[c]; low = b.points(c)[0][:, 2].min(); o = []; G = geoms(b, fx) if fx else None
    for r in np.linspace(hi, lo, 4):
        for a in np.arange(16) * np.pi / 8:
            x, y = p[0] + r * np.cos(a), p[1] + r * np.sin(a); h, g = b.ray_down(x, y, low + .12, mine(b))
            if h is not None and abs(h - low) < .015 and (G is None or g in G): o.append((x, y, h))
    return [o[i] for i in b.rng.permutation(len(o))[:most]]
def surface(b, fx, near, reach=.35, margin=.10, most=16):
    """free spots on top of a counter, close to a point, not at the edge"""
    G = geoms(b, fx); top = max(b.d.geom_xpos[g][2] + b.m.geom_rbound[g] for g in G); near = np.asarray(near, float)[:2]; o = []
    f = lambda x, y: b.ray_down(x, y, min(top, 1.6), mine(b))
    for x in np.arange(-reach, reach + .01, .07):
        for y in np.arange(-reach, reach + .01, .07):
            q = near + (x, y); z, g = f(*q)
            if g not in G or z < .6: continue
            if all(f(q[0] + i * margin, q[1] + j * margin)[1] in G for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))): o.append((np.hypot(x, y), (*q, z)))
    return [s for _, s in sorted(o, key=lambda t: t[0])][:most]
def first(b, *ways):
    """try ways in turn until one holds"""
    for i, w in enumerate(ways):
        try: return w()
        except Miss as e:
            b.note(way=i, why=str(e))
            if i == len(ways) - 1: raise
def move(b, name, spots, tries=3, pick={}, **k):
    """pick a thing the way its goal asks for, and set it on one of the spots (a function, looked up again once it is in the hand); a lost thing is picked again"""
    if b.round and not b.held:               # a second time through the plan: leave alone what already lies where it should
        b.skip = b.obj(name); S = spots(); b.skip = None; X = b.points(b.obj(name))[0]; m = (X.max(0) + X.min(0)) / 2
        if any(np.linalg.norm(m[:2] - np.asarray(x[:2], float)) < .08 and -.02 < X[:, 2].min() - x[2] < .05 for x in S): return
    for i in range(tries):
        try:
            if not b.held: b.skip = b.obj(name); S = spots(); b.skip = None; b.pick(name, then=(S, k) if S else None, **pick)
            S = spots()
            if not S: raise Miss(f"no free spot for {name}")
            b.place(S, **k); b.wait(3); X = b.points(b.obj(name))[0]; m = (X.max(0) + X.min(0)) / 2
            if min(np.linalg.norm(m[:2] - np.asarray(x[:2], float)) + abs(X[:, 2].min() - x[2]) for x in S) > .10 and not k.get("drop"): raise Miss(f"{name} did not stay there")
            return
        except Miss as e:
            b.note(miss=f"move {name}", why=str(e), k=i)
            if b.held and not b.touch(b.held["body"]): b.detach(); b.grip = -1.0
            if b.d.xpos[b.obj(name)][2] < .25: raise Miss(f"{name} was dropped and lies on the floor, out of reach ({e})")
            if i == tries - 1: raise
def until(b, ok, *ways):
    """do each way, look, and stop as soon as the world agrees"""
    for w in ways:
        if ok(): return
        try: w()
        except Miss as e: b.note(miss="until", why=str(e))
def in_(b, a, c): import robocasa.utils.object_utils as OU; return OU.check_obj_in_receptacle(b.env, a, c)
def fill(b, name, box, avoid=(), n=3, drop=True, upright=False, **k):
    """a thing into or onto another; looks whether it stayed"""
    for i in range(n):
        if in_(b, name, box) and (not upright or b.d.xmat[b.obj(name)][8] > .97): return
        c = b.obj(box); small = b.env.objects[box].horizontal_radius < .05; T = small and [x for x in on(b, box, frac=.2, most=3) if b.top(c) - x[2] < .012]          # a can has a small flat top: set it down on the middle, do not drop it
        move(b, name, (lambda: [x[:3] for x in on(b, box, frac=.2, most=3)]) if T else lambda: on(b, box, avoid) or b.inside(box), drop=drop and not T, **k); b.wait(4)
    if not in_(b, name, box): raise Miss(f"{name} is not in {box}")
def fridge(b, to, part="fridge", f=None):
    f = f or b.env.fridge
    N = list(f._fridge_door_joint_names if part == "fridge" else f._freezer_door_joint_names); ok = lambda n: f.get_joint_state(b.env, [n])[n] > .88 if to > .5 else f.get_joint_state(b.env, [n])[n] < .005
    for r in range(3):                       # one door can stand in the way of the other: take whichever goes
        for n in [n for n in N if not ok(n)]:
            try: b.door(f, to, names=[n], done=lambda n=n: ok(n), rounds=2 if len(N) > 1 and r < 2 else 5)
            except Miss as e: b.note(miss="fridge", why=str(e))
    if not all(map(ok, N)): raise Miss("fridge doors")

def close(b, fx):
    """shut every door of a fixture and make sure"""
    for i in range(3):
        if fx.is_closed(b.env): return
        first(b, lambda: b.door(fx, 0.0), lambda: b.tuck())
def state(b, *pairs, fx=None): b.note(state={f"{a} in {c}": bool(in_(b, a, c)) for a, c in pairs}, doors=fx and {k: round(float(v), 4) for k, v in fx.get_joint_state(b.env, fx.door_joint_names).items()}, far=round(float(np.linalg.norm(b.eef()[0] - b.bodypos(b.obj(pairs[0][0])))), 2), tilt=round(float(np.degrees(np.arccos(np.clip(b.d.xmat[b.obj(pairs[0][0])][8], -1, 1)))), 0))
@task("BreadSelection")
def _(b, e): fill(b, "croissant", "cutting_board"); fill(b, "jam", "cutting_board", ["croissant"])
@task("ArrangeTea")
def _(b, e): fill(b, "obj2", "container"); fill(b, "obj", "container", ["obj2"]); close(b, e.cab); b.tuck(); state(b, ("obj", "container"), ("obj2", "container"), fx=e.cab)
@task("WeighIngredients")
def _(b, e): 
    for _ in range(3): fill(b, "obj", "digital_scale", drop=False, upright=True); close(b, e.cab); b.tuck(); b.wait(5); state(b, ("obj", "digital_scale"), fx=e.cab)
@task("CategorizeCondiments")
def _(b, e):
    for x, y in (("obj1", "cab_obj1"), ("obj2", "cab_obj2")): move(b, x, lambda: beside(b, y, e.cab), facing=b.facing(e.cab))
@task("CuttingToolSelection")
def _(b, e):
    for i in range(3):
        if not e.drawer.is_open(e, th=.35): b.door(e.drawer, .7, done=lambda: e.drawer.is_open(e, th=.5))
        try: return fill(b, e._CUTTING_MAP[e.food], "food_container", ["food"], n=1)
        except Miss as x: b.note(miss="tool", why=str(x))
@task("GarnishPancake")
def _(b, e): fridge(b, 1.0); fill(b, "strawberry", "pancake")
@task("GatherTableware")
def _(b, e):
    if dist(b, "bowl", "glass1") > dist(b, "bowl", "glass2"): keep, go = "glass1", "glass2"
    else: keep, go = "glass2", "glass1"
    f = b.facing(e.cab)
    for g in ("glass3", go): move(b, g, lambda: beside(b, keep, e.cab, .09, .14) or beside(b, keep, e.cab, .10, .22), facing=f)
    k = b.d.xpos[b.obj(keep)][:2]; far = lambda: sorted(b.room(e.cab), key=lambda x: -np.linalg.norm(k - x[:2]))[:10]
    if not e._check_success(): move(b, "bowl", far, facing=f)
@task("HeatKebabSandwich")
def _(b, e):
    t = e.toaster_oven; f = b.facing(t)
    for x in ("baguette", "kebab"): move(b, x, lambda: (lambda S: [S[i] for i in b.rng.permutation(len(S))[:24]])(b.room(t, margin=.05, n=(9, 4), level=.06)), facing=f)
    b.door(t, 0.0); n = b.joints(t, [t._joint_names["time"]])[0]; b.work(n[0], n[1] + (n[2] - n[1]) * .5, turn=True, kinds=("hold",), done=lambda: t.get_state()["time"] >= .15)
@task("MakeIceLemonade")
def _(b, e):
    first(b, *[(lambda c=c: fill(b, c, "glass_cup")) for c in sorted(("ice_cube1", "ice_cube2"), key=lambda x: -b.d.xpos[b.obj(x)][2])]); fridge(b, 1.0); fill(b, "lemon_wedge", "glass_cup")
@task("PanTransfer")
def _(b, e):
    pan, food = "vegetable_container", "vegetable"; v = lambda: b.d.xpos[b.obj(food)]
    def burners():
        o = []
        for q in e.stove.burner_sites.values():
            if q is None: continue
            x = b.d.site(q.get("name")).xpos
            for i, k in ((0, 0), (.04, 0), (-.04, 0), (0, .04), (0, -.04)): z = b.ray_down(x[0] + i, x[1] + k, x[2] + .25, mine(b))[0]; o += [(x[0] + i, x[1] + k, z)] if z else []
        return o
    o = b.obj(pan); rad = np.ptp(b.points(o)[0][:, :2], 0).min() / 2; first(b, *[(lambda r=r: b.pick(pan, tries=3, filt=lambda p, R: np.linalg.norm(p - v()) > .10 and np.linalg.norm((p - b.d.xpos[o])[:2]) > r)) for r in (rad * 1.08, rad * .8)]); pour(b, pan, food, "plate"); move(b, pan, burners, drop=True); b.tuck(); b.note(burner=e._check_obj_location_on_stove(pan), touched=e._robot_touched_food, on=in_(b, food, 'plate'), far=round(float(np.linalg.norm(b.eef()[0] - b.bodypos(b.obj(pan)))), 2))
def pour(b, pan, food, onto):
    """bring the held pan over a plate and tip it about its lip, the lip staying above the middle of the plate"""
    P = b.d.xpos[b.obj(onto)].copy(); p, R = b.eef(); body = b.obj(pan); c = b.d.xpos[body].copy(); arm = c - p; best = None; top = b.top(b.obj(onto)); X = b.points(body)[0]; rad = np.ptp(X[:, :2], 0).min() / 2; Z = np.array([0, 0, 1.0])
    def pose(st, a, h, ax, w): u = np.cross(ax, Z); L = np.array([P[0], P[1], top + h]) - u / np.linalg.norm(u) * .10; d = rz(a) @ arm; Q = exp(ax * w); return L + Q @ (-u * rad * .85 - d), Q @ rz(a) @ R
    for st in [b.base4()] + b.stands(P):
        b.sync(); b.put_base(st)
        for a in np.arange(16) * np.pi / 8:
            d = rz(a) @ arm; d = d * [1, 1, 0] / np.linalg.norm(d[:2])
            for h in (.05, .09):
                for ax in (np.cross(Z, d), -np.cross(Z, d), d, -d):
                    q = None; o = []
                    for w in (0, .5, 1.0, 1.5, 2.0):
                        x, E = pose(st, a, h, ax, w); q = b.ik(x, E, q)
                        if q is None or b.hits(q, pen=.004): break
                        o.append(q)
                    if len(o) == 5 and np.abs(np.diff(o, axis=0)).max() < 1.4 and b.drivable(st): best = (st, a, h, ax, o[0]); break
                    b.sync(); b.put_base(st)
                if best: break
            if best: break
        if best: break
    if not best: raise Miss("no way to pour")
    q = best[4]; best = best[:4]; b.goto(best[0]); b.reach(*pose(*best, 0), q=q)
    for w in np.linspace(0, 2.0, 40): b.step(pose(*best, w))
    b.wait(12)
    for w in np.linspace(2.0, 0, 25): b.step(pose(*best, w))
    b.note(poured=in_(b, food, onto), off=(b.bodypos(b.obj(food)) - P).round(2).tolist(), dir=np.cross(best[3], Z).round(2).tolist())
@task("PortionHotDogs")
def _(b, e):
    for i in "12":
        for x in ("hotdog_bun", "sausage"): fill(b, x + i, "plate" + i, [y + i for y in ("hotdog_bun",) if x != y])
@task("RecycleBottlesByType")
def _(b, e):
    for m, k in 2 * (("bottle_plastic_middle", "plastic"), ("bottle_glass_middle", "glass"), ("mystery_middle", "glass" if e.choice == "alcohol" else "plastic")):
        S = [f"bottle_{k}{i}" for i in (1, 2)]
        if min(dist(b, m, s) for s in S) > .27: move(b, m, lambda: [x for s in S for x in beside(b, s, e.dining_counter, .12, .24)])
@task("SeparateFreezerRack")
def _(b, e):
    f = b.facing(e.fridge)
    for x, i in (("meat_tupperware", -2), ("veg_tupperware", -1)):
        r = list(e.fridge.get_reset_regions(e, compartment="freezer", rack_index=i))[0]; move(b, x, lambda: b.room(e.fridge, region=r, margin=.10)[:14], facing=f)
@task("WaffleReheat")
def _(b, e):
    m = e.microwave; b.door(m, 1.0); move(b, "waffle_container", lambda: b.room(m, margin=.08)[:14], facing=b.facing(m)); b.door(m, 0.0); b.press(f"{m.name}_start_button", lambda: m.get_state()["turned_on"]); state(b, ("waffle", "waffle_container"), fx=m)
@task("WashFruitColander")
def _(b, e):
    s = e.sink; w = b.d.site(f"{s.naming_prefix}water").xpos.copy(); rim = s.get_ext_sites(relative=False)[3][2]
    def spots(): return [(w[0] + x, w[1] + y, z, rim) for x, y in ((0, 0), (.03, 0), (-.03, 0), (0, .03), (0, -.03)) for z in [b.ray_down(w[0] + x, w[1] + y, w[2] - .02, mine(b))[0]] if z is not None]
    move(b, "colander", spots, drop=True, facing=b.facing(s))
    for i in range(e.num_fruit): fill(b, f"fruit{i}", "colander")
    b.work(f"{s.naming_prefix}handle_joint", 1.0, tol=.4, done=lambda: s.get_handle_state(e)["water_on"])
@task("ArrangeBreadBasket")
def _(b, e):
    b.door(e.cab, 1.0); fill(b, "bread", "basket"); b.pick("basket"); p0, px, py, _ = map(np.asarray, e.dining_table.get_ext_sites(relative=False)); T = [p0 + (px - p0) * u + (py - p0) * v for u in (.25, .5, .75) for v in (.3, .7)]
    first(b, *[(lambda t=t: b.place(surface(b, e.dining_table, t), tries=1)) for t in sorted(T, key=lambda t: np.linalg.norm(t[:2] - b.base()[:2]))])
