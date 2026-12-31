"""Plans for the 16 composite_seen tasks."""
from mind import task
from arm import Miss, Over, rz, frame, wrap
from plans_unseen import move, fill, until, in_
import numpy as np
import robocasa.utils.object_utils as OU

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
def over(b, st, loc, r=.07):
    """spots on one burner, middle first, a little off if walls or hoods are in the way"""
    x, y, z = dict(burners(b, st))[loc]; return [(x + i * r, y + j * r, z) for i, j in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7), (-.7, .7), (.7, -.7), (-.7, -.7))]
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

def shelf(b, fx, margin=.1, most=12):
    """free spots on the lowest shelf"""
    S = b.room(fx, margin=margin); lo = min([x[2] for x in S], default=0); return [x for x in S if x[2] < lo + .06][:most]
def basin(b, sink):
    """spots on the bottom of a sink, with the height of its rim"""
    S = [x for x in b.room(sink, margin=.12, level=.08)]; rim = max([v[3][2] for v in sink.get_int_sites(relative=False).values()]); return [(*x, rim) for x in S[:12]]
def near(b, x, y): return np.linalg.norm(b.d.xpos[b.obj(x)][:2] - b.d.xpos[b.obj(y)][:2])
def fill2(b, x, y, box, part=.33, n=4):
    """two things into one deep vessel, one each side of its middle"""
    c = b.obj(box); r = b.env.objects[box].horizontal_radius * part
    def side(me, other):
        p = b.d.xpos[c][:2]; u = p - b.d.xpos[b.obj(other)][:2] if in_(b, other, box) else b.d.xpos[b.obj(me)][:2] - p; u = u / max(np.linalg.norm(u), 1e-6) * r
        return b.inside(box, [(u[0] * k, u[1] * k) for k in (1, .5, 0)])
    for i in range(n):
        for me, other in ((x, y), (y, x)):
            if not in_(b, me, box): move(b, me, lambda: side(me, other), drop=True); b.wait(4)
        if in_(b, x, box) and in_(b, y, box): return
    raise Miss(f"{x} and {y} are not both in {box}")
# ---- plans
@task("RinseSinkBasin")
def _(b, e):
    water(b, e.sink); n = f"{e.sink.naming_prefix}spout_joint"
    for sg in (1, -1): b.work(n, sg * .75, done=lambda: b.jval(b.jid(n)) * sg > .55)
@task("WashLettuce")
def _(b, e):
    water(b, e.sink); w = b.d.site(e.sink.water_site.get("name")).xpos.copy(); P, _ = b.points(b.obj("lettuce")); box = "lettuce_container"; n = box if box in e.obj_body_id and np.ptp(P[:, :2], 0).min() > .075 else "lettuce"
    z, _ = b.ray_down(*w[:3]); S = [(w[0] + x, w[1] + y, z, basin(b, e.sink)[0][3]) for x in (0, .02, -.02) for y in (0, .02, -.02)]
    move(b, n, lambda: S, drop="middle", let=False, tries=4); b.wait(40); b.release()
@task("KettleBoiling")
def _(b, e): loc = burners(b, e.stove)[0][0]; move(b, "obj", lambda: over(b, e.stove, loc), drop=True); light(b, e.stove, loc); b.tuck()
@task("PreSoakPan")
def _(b, e):
    for n in ("obj1", "obj2"): move(b, n, lambda: basin(b, e.sink), drop="middle")
    water(b, e.sink); b.tuck()
@task("PrepareCoffee")
def _(b, e):
    m = e.coffee_machine; move(b, "obj", lambda: [spot(b, m.naming_prefix + "receptacle_place_site")], drop=True, facing=b.facing(m), pick=dict(prefer=(np.cos(b.facing(e.cab)), np.sin(b.facing(e.cab)), -.25)))
    b.press([b.m.geom(m.naming_prefix + n).id for n in m._start_button_names], lambda: m.get_state()["turned_on"]); b.tuck()
@task("ScrubCuttingBoard")
def _(b, e):
    low = b.points(b.obj("sponge"))[0][:, 2].min(); high = lambda p, R: (p + R[:, 2] * .011)[2] > low + .012 and R[2, 2] < -.88      # the sponge must stick out below the fingers
    try: b.pick("sponge", maxw=.066, filt=high, tries=3)
    except Miss: b.pick("sponge", maxw=.066)
    c = b.obj("cutting_board"); P, _ = b.points(c); u = np.linalg.svd((P - P.mean(0))[:, :2], full_matrices=False)[2][0]
    b.place([(*(P.mean(0)[:2] + u * k), P[:, 2].max()) for k in (0, .03, -.03)], gap=.004, let=False); p, R = b.eef()
    d = np.array([*R[:2, 1], 0]); d = d / np.linalg.norm(d); G = set(b.geoms(c)); S = set(b.geoms(b.obj("sponge"))); down = 0
    on = lambda: any(x in G and y in S or x in S and y in G for x, y in b.d.contact.geom[:b.d.ncon])
    side = np.array([-d[1], d[0], 0]); rub = lambda: any(x in G and b.hand[y] or y in G and b.hand[x] for x, y in b.d.contact.geom[:b.d.ncon])
    for a in [0] * 8 + [*np.linspace(0, 12 * np.pi, 330)]:       # press by feel; sweep across the closing direction, else the fingers slide sideways and it no longer counts as held
        down = min(.05, down + .003) if not on() and not rub() else down - .001 if rub() else down
        b.step((p + d * .075 * np.sin(a) + side * .012 * np.sin(2 * a) - [0, 0, down], R))
        if e.board_contact_timer >= 6 and np.linalg.norm(np.ptp(np.array(e.board_contact_positions), 0)) > .11: break
    b.note(down=round(down, 3), fingers=b.d.qpos[b.fq].round(3).tolist())
    b.note(marks=e.board_contact_timer, at=[x.round(3).tolist() for x in e.board_contact_positions][:8]); b.release()
@task("StackBowlsCabinet")
def _(b, e):
    up = lambda: OU.obj_inside_of(e, "bowl2", e.cabinet); f = b.facing(e.cabinet)
    try: fill(b, "bowl1", "bowl2"); move(b, "bowl2", lambda: shelf(b, e.cabinet), facing=f)                   # stack them where they stand, carry the stack
    except Miss as x: b.note(way="one by one", why=str(x))
    if not up(): move(b, "bowl2", lambda: shelf(b, e.cabinet), facing=f)
    fill(b, "bowl1", "bowl2", facing=f)
@task("SetUpCuttingStation")
def _(b, e): j, c, o = b.joints(e.drawer)[0]; b.work(j, o, done=lambda: abs(b.jval(b.jid(j)) - c) > .85 * abs(o - c)); fill(b, "knife", "receptacle"); fill(b, "meat", "receptacle", avoid=("knife",))
@task("GetToastedBread")
def _(b, e):
    t = e.toaster; k = next(i for i in t._slot_pairs if t.check_slot_contact(e, "obj", slot_pair=i)); n = t._joint_names[f"lever_{k}"]; on = lambda: t.get_state(e, k)["turned_on"]
    lo, hi = b.m.jnt_range[b.jid(n)]; v = b.jval(b.jid(n)); b.work(n, hi if hi - v > v - lo else lo, kinds=("push",), done=on)
    b.tuck()
    while on(): b.wait(5)
    b.wait(20); fill(b, "obj", "plate")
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
    for n in ("dish0", "dish1"):
        if b.jval(b.jid(r)) < .8 * b.m.jnt_range[b.jid(r)][1]: b.work(r, b.m.jnt_range[b.jid(r)][1], tol=.03)
        move(b, n, lambda: on_part(b, r)[:12], drop="middle")
    b.work(r, b.m.jnt_range[b.jid(r)][0], tol=.03); b.door(d, 0.0, done=lambda: d.is_closed(e, th=.04))
@task("SearingMeat")
def _(b, e):
    pan = lambda: np.linalg.norm(b.d.xpos[b.obj("pan")][:2] - b.d.site(e.stove.burner_sites[e.knob].get("name")).xpos[:2])
    until(b, lambda: pan() < .12, *[lambda: move(b, "pan", lambda: over(b, e.stove, e.knob), drop=True)] * 3)
    [move(b, "meat", lambda: b.inside("pan"), drop=True) for _ in range(3) if near(b, "meat", "pan") > .055 or not in_(b, "meat", "pan")]; light(b, e.stove, e.knob); b.tuck()
@task("PackIdenticalLunches")
def _(b, e):
    B = ("tupperware0", "tupperware1"); has = lambda x, kind: any(in_(b, f"{kind}{i}", x) for i in (0, 1))
    for k in range(4):                    # whichever can be reached now, into a box that still lacks its kind
        for n in ("vegetable0", "meat0", "vegetable1", "meat1"):
            free = [x for x in B if not has(x, n[:-1])]
            if not free or any(in_(b, n, x) for x in B): continue
            other = ("meat" if n[0] == "v" else "vegetable")
            try: fill(b, n, free[0], avoid=[f"{other}{i}" for i in (0, 1) if in_(b, f"{other}{i}", free[0])], n=1, tries=1)
            except Miss as x: b.note(later=n, why=str(x)[:120])
        if all(has(x, y) for x in B for y in ("vegetable", "meat")): return b.tuck()
    raise Miss("lunches not complete")
@task("SteamInMicrowave")
def _(b, e):
    m = e.microwave; fill(b, "vegetable", "bowl")
    until(b, lambda: OU.obj_inside_of(e, "bowl", m), *[lambda: move(b, "bowl", lambda: shelf(b, m, .08), facing=b.facing(m))] * 2)
    b.door(m, 0.0); b.press(f"{m.name}_start_button", lambda: m.get_state()["turned_on"])
    b.note(closed=bool(m.is_closed(env=e)), veg=bool(in_(b, "vegetable", "bowl")), bowl=bool(OU.obj_inside_of(e, "bowl", m)), on=m.get_state()["turned_on"]); b.tuck()
@task("StoreLeftoversInBowl")
def _(b, e):
    fill2(b, "chicken_drumstick", "vegetable", "bowl")
    names = list(e.fridge.get_reset_regions(e)); move(b, "bowl", lambda: [x for n in names for x in b.room(e.fridge, margin=.1, region=n)[:6]], facing=b.facing(e.fridge))
@task("StirVegetables")
def _(b, e):
    fill2(b, "veg1", "veg2", "pot")
    b.pick("spatula"); c = b.d.xpos[b.obj("pot")].copy()
    for k, R in enumerate(lengthwise(b, b.obj("spatula"))):
        try: b.place(b.inside("pot"), R0=R, drop=True, tries=2, let=False); break
        except Miss:
            if k or not b.held: raise
    p, R = b.target_now(); S = set(b.geoms(b.obj("spatula"))); down = 0
    feel = lambda: any((x in S) != (y in S) and not (b.robot[x] or b.robot[y]) for x, y in b.d.contact.geom[:b.d.ncon])
    rub = lambda: any(b.hand[x] != b.hand[y] and not (x in S or y in S) for x, y in b.d.contact.geom[:b.d.ncon])
    while down < .25 and not feel() and not rub(): down += .005; b.step((p - [0, 0, down], R))          # lower it until it touches something
    for a in np.arange(0, 60 * np.pi, .22):
        if a % (2 * np.pi) < .22 and not rub(): down += .008                                            # a little deeper each round
        r = .025 + .012 * (int(a / 2 / np.pi) % 4); b.step((p + [r * np.cos(a), r * np.sin(a), -down], R))
