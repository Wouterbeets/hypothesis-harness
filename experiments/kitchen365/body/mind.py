"""Which reflexes to call, in which order, for which task."""
from arm import Miss, Over, wrap
from works import Works
import time
import numpy as np
from robocasa.models.fixtures import *
TASKS = {}
def task(*names):
    def w(f):
        for n in names: TASKS[n] = f
        return f
    return w
class Mind(Works):
    round = 0
    def joints(s, fx, names=None):
        """(joint name, closed value, open value) of a fixture's doors"""
        out = []
        for n in (names or fx.door_joint_names):
            j = s.jid(n if any(s.m.joint(i).name == n for i in range(s.m.njnt)) else f"{fx.naming_prefix}{n}"); lo, hi = s.m.jnt_range[j]
            out.append((s.m.joint(j).name, *((lo, hi) if hi > -lo else (hi, lo))))
        return out
    def door(s, fx, to, names=None, done=None, **k):
        """to: 0 closed, 1 open"""
        L = s.joints(fx, names); r = k.pop("rounds", 5)
        for i in range(3):                   # one door can stand in the way of the other: take whichever goes
            left = []
            for n, c, o in L:
                try: s.work(n, c + (o - c) * to, tol=(.03 if to > .5 else .0035) * abs(o - c), done=done, rounds=2 if len(L) > 1 and i < 2 else r, **k)
                except Miss:
                    left.append((n, c, o))
                    if len(L) == 1 or i == 2: raise
            if not left: return
            L = left if i else left + [x for x in L if x not in left]
    def room(s, fx, margin=.05, n=(7, 4), region=None, front=0.0, level=.03):
        """free spots inside a fixture, front ones first: (x, y, z)"""
        out = []
        for name, (p0, px, py, pz) in fx.get_int_sites(relative=False).items():
            if region and region not in name: continue
            p0, px, py, pz = map(np.asarray, (p0, px, py, pz)); u, v = px - p0, py - p0; U, V = np.linalg.norm(u), np.linalg.norm(v)
            for a in np.linspace(min(.5, margin / U), max(.5, 1 - margin / U), n[0]):
                for b in np.linspace(min(.5, margin / V), max(.5, 1 - margin / V), n[1]):
                    x = p0 + u * a + v * b; z, _ = s.ray_down(x[0], x[1], pz[2] - .01, lambda g: s.held and s.root[s.m.geom_bodyid[g]] == s.root[s.held["body"]])
                    if z is not None and abs(z - p0[2]) < level: out.append((b + abs(a - .5), (x[0], x[1], z)))
        return [x for _, x in sorted(out, key=lambda t: t[0])]
    def facing(s, fx): return wrap(fx.rot + np.pi / 2)

    def recover(s, k):
        """after a failure: empty hand, arm folded, a step back"""
        s.skip = None; s.nogo = []; s._lost = []
        if s.held:
            for i in range(12):              # put it down on whatever is below, if anything is near
                if s.landed(): break
                p, R = s.target_now(); s.step((p - [0, 0, .015], R))
            s.release(0)
        s.grip = -1.0; s.tuck(); b = s.base(); a = b[2] + s.rng.normal(0, .5)
        s.drive([b[0] - .2 * np.cos(a), b[1] - .2 * np.sin(a), b[2]], tol=(.05, .1))
    def settle(s):
        """the plan is finished: wait a little for the world to agree"""
        for _ in range(30): s.wait(1)
        s.note(finished_but={n: [round(float(np.linalg.norm(s.eef()[0] - s.d.xpos[b])), 2), *s.d.xpos[b].round(2).tolist()] for n, b in s.env.obj_body_id.items()})
def make(env, horizon, on_step, seed): b = Mind(env, horizon, on_step, seed); b.remember(); return b
def act(b, name):
    if name not in TASKS: raise Miss("no plan for this task yet")
    b.wait(8)                # things are still dropping onto their places
    t0 = time.time()
    for b.round in range(5):                 # as long as there is time, look again at how things stand and go through the plan once more
        k = b.round
        try: TASKS[name](b, b.env); b.settle(); err = None
        except Miss as e: err = e
        b.note(again=k + 1, why=str(err)[:120])
        if b.t > .85 * b.horizon or time.time() - t0 > 420: break
        if err and k and "no grasp" in str(err) and any(b.d.xpos[x][2] < .25 for x in b.env.obj_body_id.values()): break      # it lies on the floor, out of the arm's reach
        try: b.recover(k)
        except Miss as e: b.note(miss="recover", why=str(e)[:120])
    if err: raise err
@task("PickPlaceCounterToStove", "PickPlaceSinkToCounter")
def _(b, e): b.pick("obj"); b.place(b.inside("container"), drop=True)
@task("PickPlaceToasterToCounter")
def _(b, e): b.pick("obj", prefer=(0, 0, -1)); b.place(b.inside("plate"), drop=True)
@task("OpenCabinet")
def _(b, e): b.door(e.fxtr, 1.0)
@task("CloseFridge")
def _(b, e): b.door(e.fxtr, 0.0)
@task("CloseToasterOvenDoor")
def _(b, e): b.door(e.toaster_oven, 0.0)
@task("OpenDrawer")
def _(b, e): b.door(e.drawer, 1.0)
@task("TurnOnSinkFaucet")
def _(b, e): b.work(f"{e.sink.naming_prefix}handle_joint", 1.0, tol=.4)
@task("TurnOffStove")
def _(b, e):
    n = f"{e.stove.naming_prefix}knob_{e.knob}_joint"; v = b.jval(b.jid(n)); full = 2 * np.pi * round(v / (2 * np.pi)); b.work(n, full, tol=.3, turn=True, kinds=('hold',))
@task("TurnOnMicrowave")
def _(b, e): m = e.microwave; b.press(f"{m.name}_start_button", lambda: m.get_state()["turned_on"]); b.tuck()
@task("NavigateKitchen")
def _(b, e): b.tuck(); b.drive([*e.target_pos[:2], e.target_ori[2]])
@task("SlideDishwasherRack")
def _(b, e):
    d = e.dishwasher; n = [x for x in (b.m.joint(i).name for i in range(b.m.njnt)) if x.startswith(d.naming_prefix) and "rack" in x][-1]; lo, hi = b.m.jnt_range[b.jid(n)]; b.work(n, hi if e.should_pull else lo, tol=.02)
@task("TurnOnElectricKettle")
def _(b, e): k = e.electric_kettle; n = b.joints(k, [k._joint_names["switch"]])[0]; b.work(n[0], n[2], kinds=("push",), done=lambda: k.get_state(e)["turned_on"])
@task("OpenStandMixerHead")
def _(b, e): k = e.stand_mixer; n = b.joints(k, [k._joint_names["head"]])[0]; b.work(n[0], n[2])
try: import plans_unseen
except ImportError: pass
try: import plans_seen
except ImportError as e:
    if e.name != 'plans_seen': raise
from plans_seen import move, spot
from plans_unseen import surface
@task("PickPlaceDrawerToCounter")
def _(b, e): move(b, "obj", lambda: surface(b, e.counter, e.drawer.pos, reach=.8, margin=.08))
@task("CoffeeSetupMug")
def _(b, e): m = e.coffee_machine; f = b.facing(m); move(b, "obj", lambda: [spot(b, m.naming_prefix + "receptacle_place_site")], drop=True, facing=f, pick=dict(prefer=(np.cos(f), np.sin(f), -.25)))
@task("CloseBlenderLid")
def _(b, e):
    lid = b.m.body(f"{e.blender.blender_lid.name}_main").id; b.start_R[lid] = b.pose(lid)[1]; g = np.asarray(e.blender.get_lid_closed_pos(e)); low = b.points(lid)[0][:, 2].min() - b.d.xpos[lid][2]
    b.pick("blender lid", body=lid); b.place([(g[0], g[1], g[2] + low)], drop=True, away=.2)
@task("PickPlaceCounterToCabinet")
def _(b, e): move(b, "obj", lambda: b.room(e.cab)[:12], facing=b.facing(e.cab))          # taken from the side if that is the only way it fits under the shelf

import plans_more
