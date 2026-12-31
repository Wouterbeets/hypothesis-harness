"""Plans for 30 tasks drawn at random (random.Random(365)) from the 266 RoboCasa365 training tasks that are not among the 50 target tasks.
Written from each task's source in one go, with the words the body already had. Note "more-first" in the ledger is the first time any of them ran."""
import numpy as np
from mind import task
from arm import Miss
from plans_seen import basin, light, on_part, until
from plans_unseen import move, fill, beside, surface, fridge, on, in_, mine, geoms
import robocasa.utils.object_utils as OU
# ---- helpers
def table(b, fx, margin=.09):
    """free spots all over a table, the near ones first"""
    p0, px, py, _ = map(np.asarray, fx.get_ext_sites(relative=False)); me = b.base()[:2]
    T = sorted([p0 + (px - p0) * u + (py - p0) * v for u in (.2, .5, .8) for v in (.25, .75)], key=lambda t: np.linalg.norm(t[:2] - me)); return [x for t in T[:4] for x in surface(b, fx, t, reach=.21, margin=margin, most=6)]
def inline(b, name, fx, yaw, dy, lo, hi, most=20):
    """spots beside a thing along one direction only (the way the check measures it), nearest first"""
    c = b.obj(name); p = b.d.xpos[c]; low = b.points(c)[0][:, 2].min(); G = geoms(b, fx); o = []
    u, v = np.array([np.cos(yaw), -np.sin(yaw)]), np.array([np.sin(yaw), np.cos(yaw)])
    for r in np.linspace(lo, hi, 5):
        for sg in (1, -1):
            for k in (0, dy, -dy):
                x, y = p[:2] + u * r * sg + v * k; h, g = b.ray_down(x, y, low + .12, mine(b))
                if h is not None and abs(h - low) < .015 and g in G: o.append((x, y, h))
    return o[:most]
def rack(b, e): return f"{e.toaster_oven._get_joint_prefix()}{e.chosen_toaster_receptacle}_joint"
def out(b, names, fx):
    """open the fridge if it is shut"""
    if not fx.is_open(b.env): fridge(b, 1.0)
# ---- one part to move
@task("LowerHeat")
def _(b, e):
    n = f"{e.stove.naming_prefix}knob_{e.knob}_joint"; v = b.jval(b.jid(n)); b.work(n, .9 + 2 * np.pi * round((v - .9) / (2 * np.pi)), tol=.3, turn=True, kinds=("hold",)); b.tuck()
@task("TurnOnToasterOven")
def _(b, e): t = e.toaster_oven; n = b.joints(t, [t._joint_names["time"]])[0]; b.work(n[0], n[1] + (n[2] - n[1]) * .5, turn=True, kinds=("hold",), done=lambda: t.get_state(e)["time"] >= .12)
@task("TurnSinkSpout")
def _(b, e): n = f"{e.sink.naming_prefix}spout_joint"; b.work(n, .85 if e.behavior == "right" else -.85, done=lambda: e.sink.get_handle_state(e)["spout_ori"] == e.behavior)
@task("CloseStandMixerHead")
def _(b, e): k = e.stand_mixer; n = b.joints(k, [k._joint_names["head"]])[0]; b.work(n[0], n[1], done=lambda: k.get_state(e)["head"] < .008)
@task("TurnOffMicrowave")
def _(b, e): m = e.microwave; b.press(f"{m.name}_stop_button", lambda: not m.get_state()["turned_on"]); b.tuck()
@task("CloseMicrowave")
def _(b, e): b.door(e.fxtr, 0.0)
# ---- one thing
@task("PickPlaceCounterToSink")
def _(b, e): move(b, "obj", lambda: basin(b, e.sink), drop="middle")
@task("PickPlaceCounterToToasterOven")
def _(b, e): move(b, "obj", lambda: on_part(b, rack(b, e))[:12], drop=True, facing=b.facing(e.toaster_oven))
@task("PickPlaceToasterOvenToCounter")
def _(b, e): fill(b, "obj", "container")
@task("ChooseMeasuringCup")
def _(b, e): b.door(e.drawer, 1.0); move(b, "measuring_cup_large" if e.use_tablespoon else "measuring_cup_small", lambda: surface(b, e.counter, e.drawer.pos, reach=.8, margin=.08))
@task("FillBlenderJug")
def _(b, e):
    s = e.sink; w = b.d.site(s.water_site.get("name")).xpos.copy(); rim = basin(b, s)[0][3]
    def spots(): return [(w[0] + x, w[1] + y, z, rim) for x, y in ((0, 0), (.03, 0), (-.03, 0), (0, .03), (0, -.03)) for z in [b.ray_down(w[0] + x, w[1] + y, w[2] - .02, mine(b))[0]] if z is not None]
    move(b, "blender_jug", spots, drop=True, facing=b.facing(s)); b.work(f"{s.naming_prefix}handle_joint", 1.0, tol=.4, done=lambda: s.get_handle_state(e)["water_on"]); b.wait(40)
@task("SeasoningSteak")
def _(b, e):
    _, R = OU.get_rel_transform(e.dining_counter, e.stool); yaw = np.pi + np.arctan2(R[1, 0], R[0, 0]) - e.dining_counter.rot
    move(b, "shaker", lambda: inline(b, "steak", e.dining_counter, yaw, .05, .13, .23))
# ---- several things
@task("AddSugarCubes")
def _(b, e): fill(b, "sugar_cube_1", "cake_container", ["cake"]); fill(b, "sugar_cube_2", "cake_container", ["cake", "sugar_cube_1"])
@task("ArrangeTeaAccompaniments")
def _(b, e): out(b, None, e.fridge); fill(b, "milk", "tray", ["sugar_cube"], drop=False); fill(b, "sugar_cube", "tray", ["milk"])
@task("HotDogSetup")
def _(b, e):
    fill(b, "hotdog_bun", "plate"); move(b, "condiment", lambda: beside(b, "plate", e.dining_table, .17, .30))
    if not in_(b, "sausage", "plate"): out(b, None, e.fridge); fill(b, "sausage", "plate", ["hotdog_bun"])
@task("MatchCupAndDrink")
def _(b, e):
    for x, y in (("wine_bottle", "wine_glass"), ("juice_bottle", "glass_cup")): move(b, x, lambda: beside(b, y, e.dining_counter, .11, .21))
@task("MixedFruitPlatter")
def _(b, e):
    out(b, None, e.fridge)
    for i in "12": fill(b, "fruit" + i, f"plate{i}_container", ["plate" + i])
@task("SetupFruitBowl")
def _(b, e): out(b, None, e.fridge); fill(b, "fruit1", "bowl"); fill(b, "fruit2", "bowl", ["fruit1"])
@task("SetupSodaBowl")
def _(b, e): out(b, None, e.fridge); fill(b, "soda1", "ice_bowl"); fill(b, "soda2", "ice_bowl", ["soda1"])
@task("PlaceBeveragesTogether")
def _(b, e):
    t = e.dining_counter; there = lambda x: OU.check_obj_fixture_contact(e, x, t)
    if not there("alcohol"): move(b, "alcohol", lambda: table(b, t))
    for x in ("juice", "bottled_water"): move(b, x, lambda: beside(b, "alcohol", t, .10, .20))
@task("DryDishes")
def _(b, e):
    for x in ("obj1", "obj2"):
        if not e.check_contact(e.objects[x], e.counter): move(b, x, lambda: surface(b, e.counter, e.sink.pos, reach=.8, margin=.08))
@task("VeggieDipPrep")
def _(b, e):
    move(b, "cucumber", lambda: on(b, "tray", frac=.55, most=60)[::-1][:14], drop=True) if not in_(b, "cucumber", "tray") else None
    fill(b, "carrot", "tray", ["cucumber"]); fill(b, "bowl", "tray", ["cucumber", "carrot"])
@task("GarnishCupcake")
def _(b, e): move(b, "cinnamon", lambda: beside(b, "cupcake_container", e.dining_counter, .15, .26)); fill(b, "chocolate", "cupcake_container", ["cupcake"])
@task("QuickThaw")
def _(b, e):
    fill(b, "meat", "container")
    if not e.stove.is_burner_on(e, e.knob): light(b, e.stove, e.knob)
    b.tuck()
@task("AlcoholServingPrep")
def _(b, e):
    b.door(e.cab, 1.0)
    for x in ("alcohol", "cup"):
        if not OU.check_obj_fixture_contact(e, x, e.dining_table): move(b, x, lambda: table(b, e.dining_table))
@task("CondimentCollection")
def _(b, e):
    for x in ("condiment1", "condiment2"):
        if not OU.obj_inside_of(e, x, e.cab): move(b, x, lambda: b.room(e.cab)[:12], facing=b.facing(e.cab))
@task("RearrangeFridgeItems")
def _(b, e):
    f = e.fridge; reg = lambda i: list(f.get_reset_regions(e, compartment="fridge", rack_index=i))[0]; F = b.facing(f)
    for x, i in (("item1_source", e.dest_rack_index), ("item2_source", e.dest_rack_index), ("pitcher", e.source_rack_index)):
        if not f.check_rack_contact(e, x, compartment="fridge", rack_index=i): move(b, x, lambda: b.room(f, region=reg(i), margin=.08)[:14], facing=F)
@task("ReorganizeFrozenVegetables")
def _(b, e):
    f = e.fridge; fill(b, "vegetable1", "tupperware"); fill(b, "vegetable2", "tupperware", ["vegetable1"])
    move(b, "tupperware", lambda: [x for n in f.get_reset_regions(e, compartment="freezer") for x in b.room(f, region=n, margin=.10)[:6]], facing=b.facing(f))
@task("PortionOnSize")
def _(b, e):
    for x, y, s, r in (("bowl_small", "plate_small", e.stool1, (.15, .27)), ("bowl_large", "plate_large", e.stool2, (.21, .36))): move(b, x, lambda: inline(b, y, e.dining_counter, np.pi - s.rot, .02, *r))
@task("DivideBasins")
def _(b, e):
    s = e.sink; side = lambda x: s.get_obj_basin_loc(e, x)
    def spots(which):
        c = {"left": "reg_basin_left", "right": "reg_basin_right"}[which]; g = next(i for i in range(b.m.ngeom) if b.m.geom(i).name.startswith(s.naming_prefix) and b.m.geom(i).name.endswith(c)); p = b.d.geom_xpos[g][:2]
        return sorted(basin(b, s), key=lambda x: np.linalg.norm(np.asarray(x[:2]) - p))[:6]
    for x, w in (("obj_drying", "right"), ("obj_to_wash", "left")):
        if side(x) != w: move(b, x, lambda: spots(w), drop="middle")
