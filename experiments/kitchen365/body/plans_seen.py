"""Plans for the 16 composite_seen tasks."""
from mind import task
from arm import Miss, Over, rz, frame, wrap
import numpy as np

# ---- helpers
def spot(b, site, up=.06):
    """surface below a named site"""
    p = b.d.site(site).xpos; h = b.held and b.root[b.held["body"]]
    z, _ = b.ray_down(p[0], p[1], p[2] + up, lambda g: h is not None and b.root[b.m.geom_bodyid[g]] == h); return (p[0], p[1], p[2] if z is None else z)
def burners(b, st):
    """(burner, spot) for burners that have a knob, emptiest first"""
    o = []
    for loc in st.get_knobs_state(b.env):
        p = b.d.site(st.burner_sites[loc].get("name")).xpos
        room = min([np.linalg.norm(b.points(k)[0][:, :2] - p[:2], axis=1).min() for n, k in b.env.obj_body_id.items() if (not b.held or k != b.held["body"]) and abs(b.d.xpos[k][2] - p[2]) < .2] or [1])
        o.append((-min(room, .2), loc, spot(b, st.burner_sites[loc].get("name"))))
    return [(l, x) for _, l, x in sorted(o, key=lambda t: t[0])]
def light(b, st, loc):
    n = f"{st.naming_prefix}knob_{loc}_joint"; lo, hi = b.m.jnt_range[b.jid(n)]; v = b.jval(b.jid(n)); g = hi if hi - v > v - lo else lo
    b.work(n, v + np.sign(g - v) * min(abs(g - v), .8), tol=.1, turn=True, kinds=("hold",), done=lambda: st.is_burner_on(b.env, loc, th=.45))
def water(b, sink): b.work(f"{sink.naming_prefix}handle_joint", 1.0, tol=.4, done=lambda: .5 < b.jval(b.jid(f"{sink.naming_prefix}handle_joint")) < 3)
def lengthwise(b, body):
    """orientations with the long axis of a thing upright, both ways up"""
    P, _ = b.cloud(body); w, V = np.linalg.eigh(np.cov((P - P.mean(0)).T)); a = V[:, 2]; o = []
    for sg in (1, -1):
        z = a * sg; x = V[:, 0]; o.append(np.stack([x, np.cross(z, x), z]))
    return o
def on_part(b, joint, n=7):
    """free spots on top of a moving part (a rack), middle first"""
    G = set(b.part(b.jid(joint))); P = np.concatenate([b.d.geom_xpos[list(G)]]); lo, hi = P.min(0), P.max(0); o = []; m = (lo + hi) / 2
    for x in np.linspace(lo[0], hi[0], n + 2)[1:-1]:
        for y in np.linspace(lo[1], hi[1], n + 2)[1:-1]:
            z, g = b.ray_down(x, y, hi[2] + .3, lambda g: b.held and b.root[b.m.geom_bodyid[g]] == b.root[b.held["body"]])
            if g in G: o.append((np.hypot(x - m[0], y - m[1]), (x, y, z)))
    return [x for _, x in sorted(o, key=lambda t: t[0])]
def move(b, name, to, off=((0, 0),), **k): b.pick(name); b.place(b.inside(to, off), drop=True, **k)

# ---- plans
@task("RinseSinkBasin")
def _(b, e):
    water(b, e.sink); n = f"{e.sink.naming_prefix}spout_joint"
    for sg in (1, -1): b.work(n, sg * .75, done=lambda: b.jval(b.jid(n)) * sg > .55)
@task("WashLettuce")
def _(b, e): water(b, e.sink); b.pick("lettuce"); b.place([spot(b, e.sink.water_site.get("name"), up=0)], drop=True); b.wait(40)
@task("KettleBoiling")
def _(b, e): b.pick("obj"); loc, x = burners(b, e.stove)[0]; b.place([x], drop=True); light(b, e.stove, loc); b.tuck()
@task("PreSoakPan")
def _(b, e):
    for n in ("obj1", "obj2"): b.pick(n); b.place(b.room(e.sink, margin=.12, level=.08)[:12], drop='middle')
    water(b, e.sink); b.tuck()
@task("PrepareCoffee")
def _(b, e):
    m = e.coffee_machine; b.pick("obj"); b.place([spot(b, m.naming_prefix + "receptacle_place_site")], drop=True, facing=b.facing(m))
    b.press([b.m.geom(m.naming_prefix + n).id for n in m._start_button_names], lambda: m.get_state()["turned_on"]); b.tuck()
@task("ScrubCuttingBoard")
def _(b, e):
    b.pick("sponge", lift=.05); c = b.obj("cutting_board"); P, _ = b.points(c); u = np.linalg.svd((P - P.mean(0))[:, :2], full_matrices=False)[2][0]
    b.place([(*(P.mean(0)[:2] - u * .07 * sg), P[:, 2].max()) for sg in (1, -1)], gap=.004, let=False); p, R = b.eef()
    d = np.array([*(P.mean(0)[:2] - p[:2]), 0]); d = d / np.linalg.norm(d); b.go(p + [0, 0, -.012], R, v=.01, settle=4)
    for x in (.16, 0): b.go(p + d * x + [0, 0, -.012], R, v=.008, settle=4)
    b.release()
@task("StackBowlsCabinet")
def _(b, e): b.pick("bowl2"); b.place(b.room(e.cabinet, margin=.1)[:12], facing=b.facing(e.cabinet)); move(b, "bowl1", "bowl2", facing=b.facing(e.cabinet))
@task("SetUpCuttingStation")
def _(b, e): move(b, "knife", "receptacle", ((0, 0), (.03, 0), (-.03, 0), (0, .03), (0, -.03))); move(b, "meat", "receptacle", ((0, 0), (.05, 0), (-.05, 0), (0, .05), (0, -.05)))
@task("GetToastedBread")
def _(b, e):
    t = e.toaster; k = next(i for i in t._slot_pairs if t.check_slot_contact(e, "obj", slot_pair=i)); n = t._joint_names[f"lever_{k}"]; on = lambda: t.get_state(e, k)["turned_on"]
    lo, hi = b.m.jnt_range[b.jid(n)]; v = b.jval(b.jid(n)); b.work(n, hi if hi - v > v - lo else lo, kinds=("push",), done=on)
    b.tuck()
    while on(): b.wait(5)
    b.wait(20); move(b, "obj", "plate")
@task("DeliverStraw")
def _(b, e):
    b.door(e.drawer, 1.0); b.pick("straw")
    for k, R in enumerate(lengthwise(b, b.obj("straw"))):
        try: return b.place(b.inside("glass_cup"), R0=R, drop=True, tries=2)
        except Miss:
            if k or not b.held: raise
@task("LoadDishwasher")
def _(b, e):
    d = e.dishwasher; r = d._joint_names["rack"]; r = r if isinstance(r, str) else r[0]
    for n in ("dish0", "dish1"): b.pick(n); b.place(on_part(b, r)[:12], drop='middle')
    b.work(r, b.m.jnt_range[b.jid(r)][0], tol=.03); b.door(d, 0.0, done=lambda: d.is_closed(e, th=.04))
@task("SearingMeat")
def _(b, e): b.pick("pan"); b.place([dict(burners(b, e.stove))[e.knob]], drop=True); move(b, "meat", "pan"); light(b, e.stove, e.knob); b.tuck()
@task("PackIdenticalLunches")
def _(b, e):
    for i in (0, 1):
        for n, s in (("vegetable", 1), ("meat", -1)): move(b, f"{n}{i}", f"tupperware{i}", ((0, .035 * s), (.035 * s, 0), (0, 0)))
@task("SteamInMicrowave")
def _(b, e):
    m = e.microwave; move(b, "vegetable", "bowl"); b.pick("bowl"); b.place(b.room(m)[:12], facing=b.facing(m))
    b.door(m, 0.0); b.press(f"{m.name}_start_button", lambda: m.get_state()["turned_on"]); b.tuck()
@task("StoreLeftoversInBowl")
def _(b, e):
    for n, s in (("chicken_drumstick", 1), ("vegetable", -1)): move(b, n, "bowl", ((0, 0), (.02 * s, 0), (0, .02 * s)))
    b.pick("bowl"); names = list(e.fridge.get_reset_regions(e)); b.place([x for n in names for x in b.room(e.fridge, margin=.1, region=n)[:6]], facing=b.facing(e.fridge))
@task("StirVegetables")
def _(b, e):
    for n, s in (("veg1", 1), ("veg2", -1)): move(b, n, "pot", ((.02 * s, 0), (0, .02 * s), (0, 0)))
    b.pick("spatula"); c = b.d.xpos[b.obj("pot")].copy()
    for k, R in enumerate(lengthwise(b, b.obj("spatula"))):
        try: b.place(b.inside("pot"), R0=R, drop=True, tries=2, let=False); break
        except Miss:
            if k or not b.held: raise
    p, R = b.eef()
    for a in np.arange(0, 40 * np.pi, .25): b.go(p + [.04 * np.cos(a) - .04, .04 * np.sin(a), -.01], R, v=.02, settle=0)
