"""The tower: self + embody + hh, once per level, stacked.

Every level is one *self* (hh/self.py, verbatim): an append-only log that holds all it can do and all it remembers. Its skills are the commands in
that log. Every level bets with *embody* (hh/embody.py, verbatim): a skill promises what the world will be like after it ran, and is scored on that.
This file is the world around them (the hh part). It joins the levels:

    down   a fitness function, {expression: price} over the facts in facts.py. Never a skill's name, never advice.
    up     what was earned. Never how.

One turn of a level (Level.pursue):
    each of my commands offers what it could change (offers) -> its gain under my parent's fitness function is `want` of a bet
    embody chooses: want * kept / (kept + missed) -> the command acts, mostly by handing fitness functions of its own to the level below
    I look again; embody settles the bet; both go into my log
    miss, or no bet at all -> my mind wakes, with nothing but my log. It changes me, and decides itself when to sleep. Then I go on.
The lowest level moves the hand and the wheels, 20 times a second. A bet that lost is not staked again until something else has worked or its command was rewritten.
There is no training phase and there are no tryouts: what a self learned in one kitchen it still knows in the next one, and the other bodies that live at the same time share the same log.
  HH_KITCHEN=Task:seed  HH_NOTE=name of this life  HH_LEVELS=4|1  HH_MIND=command that thinks (reads the prompt on stdin), else a mind is awaited in the box"""
import contextlib, fcntl, io, json, math, os, shutil, subprocess, sys, time, traceback
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path[:0] = [str(H), str(H.parent), str(H.parent / "body"), str(H.parents[2])]; os.environ.setdefault("MUJOCO_GL", "egl"); os.environ["OMP_NUM_THREADS"] = "1"
import yaml; yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
import numpy as np
from hh.self import Self
from hh.embody import Loop
class Log:
    """the history of a self that lives in several bodies at once: one file, read on from where I was"""
    def __init__(s, path): s.path = Path(path); s.path.parent.mkdir(parents=True, exist_ok=True); s.path.touch(); s.at = 0; s.fresh = []
    def __iter__(s): return (json.loads(l) for l in s.path.open() if l.strip())
    def new(s):
        with s.path.open("rb") as f: f.seek(s.at); z = f.read()
        z = z[:z.rfind(b"\n") + 1]; s.at += len(z); return [json.loads(l) for l in z.splitlines() if l.strip()]
    def append(s, batch):
        with s.path.open("a") as f:
            fcntl.flock(f, 2)
            for e in batch: f.write(json.dumps({**e, "at": round(time.time(), 2)}, default=str) + "\n")
        return []                                            # Level.sync folds them, together with what my other bodies wrote
class Broke(Exception):
    """a level takes the wheel back from everything below it"""
    def __init__(s, level, why): super().__init__(why); s.level = level
class Level:
    def __init__(s, T, k, below):
        s.T, s.k, s.below = T, k, below; s.name = f"L{k}"; s.log = Log(T.home / s.name / "events.jsonl"); s.me = Self([], execute=s, by=T.id); s.me.history = s.log; s.bets = Loop(); s.want = None; s.t0 = 0; s.end = None; s.lost = {}; s.code = {}; s.facts = {}; s.up = None; s.wakes = 0; s.sync()
    # ---- my self
    def sync(s):
        from hh.self import evolve
        for e in s.log.new():
            s.me.state = evolve(s.me.state, e)
            if e["name"] in ("embody.step", "embody.wake"): s.bets.replay([json.dumps(e)])
            if e["name"] == "fact.made": s.T.F.own[e["payload"]["name"]] = e["payload"]["source"]; s.facts[e["payload"]["name"]] = e["payload"]["summary"]
    def hear(s, name, /, _via="body", **p): s.me.hear({"name": name, "payload": dict(json.loads(json.dumps(p, default=str)), kitchen=s.T.id, tick=s.T.b.t)}, via=_via); s.sync()
    def read(s, spec, history, args):                        # a view: initial(), update(knowledge, event), answer(knowledge, args), a pure fold of my log
        from hh.self import project
        N = {}; exec(spec["source"], N); return project(history, N.get("initial", lambda: None), N["update"], N.get("answer", lambda k, _=(): k), args)
    def act(s, spec, history, args): s.command(spec["name"])["act"](*args); return None, []
    def command(s, name):
        """the text of a command, brought to life: offers() yields (arguments, {fact: value it will have}); act(*arguments) does it"""
        p = s.me.commands.get(name)
        if p is None: raise s.T.Miss(f"I have no command called {name}")
        if s.code.get(name, (None,))[0] != p["source"]: N = s.hands(); exec(compile(p["source"], f"<{s.name}/{name}>", "exec"), N); s.code[name] = p["source"], N
        return s.code[name][1]
    def hands(s):
        """what the text of my commands can use"""
        T = s.T; b = T.b; Miss = T.Miss
        def want(terms, secs=None):
            """hand a fitness function to the level below. True if all of it was earned. secs: take the wheel back after that long"""
            if s.below is None: raise Miss("there is no level below me: use(command, ...)")
            v = s.below.pursue(terms, secs); s.handed = s.below.gave or s.handed; s.hear("below.earned", want=terms, got={k: round(x, 2) for k, x in v.items()}); return all(x > .97 if terms[k] > 0 else x < .03 for k, x in v.items())
        def must(terms, secs=None):
            if not want(terms, secs): raise Miss(f"the level below did not earn {terms}")
        def fact(fn, *a): return T.F.get(fn, a)
        def use(name, *a): return s.command(name)["act"](*a)
        A = dict(want=want, must=must, use=use, fact=fact, fact_elapsed=lambda: (b.t - s.t0) / 20, Miss=Miss, np=np, math=math, on=T.on, objects=lambda: list(T.S.names), fixtures=lambda: [n for _, n, _ in T.S.seen()], calls=lambda *fn: [c for c in (s.want.calls if s.want else []) if not fn or c[0] in fn], hear=lambda *a, **p: s.hear("note.heard", **p, **({"text": " ".join(map(str, a))} if a else {})))
        if s.k == 1 or T.n > 1 and s.k == 2:
            from arm import frame
            def hand_to(x, y, z, toward=(0, 0, -1), v=.03):
                """the grip point to a place, the fingers pointing along `toward`, by a free way"""
                d = np.asarray(toward, float); b.reach(np.array([x, y, z], float), frame(d / np.linalg.norm(d), b.eef()[1][:, 0]), v=v)
            def slide_to(x, y, z, v=.02): b.go(np.array([x, y, z], float), v=v, stop=b.slipping if b.held else None)          # straight, touching allowed
            def roll(forward=0.0, left=0.0, turn=0.0): c = b.base(); f = np.array([np.cos(c[2]), np.sin(c[2])]); b.drive([*(c[:2] + f * forward + np.array([-f[1], f[0]]) * left), c[2] + turn], tol=(.03, .06))
            A.update(b=b, S=T.S, aim=lambda: T.F.aim, do=T.do, hand_to=hand_to, slide_to=slide_to, roll=roll, grip=lambda close: b.gripper(bool(close)), fold=b.tuck, raw=T.raw)
        return A
    # ---- the loop
    def look(s, exp=()):
        """my world for embody: is each promise true?"""
        v = s.want.values(); return {"subject": f"{s.T.id}/{s.name}", **{k: bool(v[k] >= x - .03 if up else v[k] <= x + .03) for k, (x, up) in dict(exp).items()}}, v
    def offers(s):
        """every command's best offer under my parent's fitness function"""
        now = s.want.values(); P = {}; s.sync()
        for n in list(s.me.commands):
            best = None
            try:
                for a, brings in s.command(n)["offers"]():
                    a = tuple(a); then = s.want.values({k if k[0] == "@" else k.replace(" ", ""): v for k, v in brings.items()}); g = s.want.gain(now, then)
                    if g > .01 and (best is None or g > best[0]) and s.lost.get((n, a)) != s.me.commands[n]["source"]: best = g, a, then
            except Exception as e:
                if (n, "offers") not in s.lost: s.lost[n, "offers"] = 1; s.hear("command.broke", command=n, why=f"offers: {type(e).__name__}: {e}")
            if best:
                g, a, then = best; prom = {k: (then[k], p > 0) for k, p in s.want.terms.items() if (then[k] - now[k]) * p > .01}
                P[n] = dict(act={"command": n, "args": a}, expect={**{k: True for k in prom}, "paid": True}, want=min(1.0, g), void={"refused": True}), prom
        return P
    def pursue(s, terms, secs=None):
        """earn what my parent pays for; returns what every term is worth now"""
        from facts import Want
        T = s.T; b = T.b; was = s.want, s.t0, s.end, s.lost, s.up; s.t0 = b.t; s.want = Want(T.F, terms, b.t); s.end = None if secs is None else b.t + int(20 * secs); s.lost = {}; s.up = None
        if s.k > 1: s.hear("intent.declared", name=f"pay/{T.id}", summary=str(s.want), secs=secs)
        try:
            while not s.want.done() and s.up is None and not (s.end and b.t >= s.end):
                P = s.offers(); state, _ = s.look(); bet = s.bets.choose(state, {n: p for n, (p, _) in P.items()})
                if bet is None:
                    if s.k == 1 and T.n > 1: break                 # the reflexes declined: a place the arm cannot get to is for the level above to know
                    if not s.wake("empty: none of my commands promises anything for what I am paid for") and s.up is None: s.up = "nothing I can do"
                    continue
                s.stake(bet, P[bet["id"]][1], state)
            s.gave = s.up
            if s.k > 1: s.hear("intent.closed", name=f"pay/{T.id}", outcome="earned" if s.want.done() else "not earned", reason=s.up or "")
            return s.want.values()
        finally: s.want, s.t0, s.end, s.lost, s.up = was
    def stake(s, bet, prom, state):
        T = s.T; b = T.b; n, a = bet["act"]["command"], tuple(bet["act"]["args"]); t0 = b.t; why = ""; over = None; s.handed = None; before = s.want.values()
        s.log.append([dict(by=T.id, via="embody", name="embody.step", payload=dict(state=state, result=None, bet={k: v for k, v in bet.items()}, wake=None, tick=t0))]); s.sync(); T.stack.append(s)
        try: s.me.run(n, *a)
        except T.Over as e: over = e                        # the kitchen closed around me: what is true now counts, what is not yet true is not held against the bet
        except Broke as e:
            if e.level is not s: raise
            why = str(e)
        except T.Miss as e: why = str(e)
        except Exception as e: why = f"{type(e).__name__}: {e} | " + " ".join(x.strip() for x in traceback.format_exc().splitlines()[-4:-1])[:260]
        finally: T.stack.pop()
        if why and not over and s.k == min(2, T.n) and b.t > t0:
            try: b.recover(0)                                # an empty hand and a folded arm, whatever went wrong
            except T.Miss: pass
        after, v = s.look(prom); after["paid"] = bool(s.want.gain(before, v) >= .5 * bet["want"] or over and b.success); kept = after["paid"] and all(after[k] for k in prom)      # true, but one wish given up for another: not paid
        after["refused"] = bool((over or why and b.t - t0 < 3 and not s.handed) and not kept)      # declined at once is no miss, unless a mind below looked at it and handed it back
        wake = None if kept or after["refused"] else "miss"; s.why = why
        s.log.append([dict(by=T.id, via="embody", name="embody.wake" if wake else "embody.step", payload=dict(state=after, result=dict(id=n, args=a, kept=kept, earned=round(s.want.gain(before, v), 2), secs=(b.t - t0) / 20, why=why[:300]), bet=None, wake=wake, tick=b.t))]); s.sync()
        T.trace.append(dict(t=b.t, level=s.k, command=n, args=a, kept=kept, refused=after["refused"], by=s.me.commands[n].get("by", "birth"), secs=(b.t - t0) / 20, why=why[:160]))
        if over: raise over
        if kept: s.lost = {k: v for k, v in s.lost.items() if k[1] == "offers"}
        else: s.lost[n, a] = s.me.commands[n]["source"]
        if wake: s.wake(f"miss: {n}{a} promised {', '.join(prom)} and did not bring it{'' if all(after[k] for k in prom) is False else ' at a gain: something else I am paid for was lost on the way'}. {why}" + (f" The level below handed it back: {s.handed}" if s.handed else ""))
    # ---- my mind
    def wake(s, why):
        """my mind looks after me until it goes to sleep. The kitchen stands still meanwhile. True if it changed me"""
        T = s.T; b = T.b
        s.wakes += 1; s.sync(); b.sync(); id = f"{T.id}-{s.name}-{s.wakes}"; box = T.box / id; (box / "scratch").mkdir(parents=True); old = dict(s.me.state["commands"]), s.fitness if s.k == T.n else None; s.known = {(k, n): p["source"] for k in ("command", "view") for n, p in s.me.state[k + "s"].items()}; s.hear("mind.woke", why=why)
        me = box / "scratch" / "me"; me.write_text(f"#!/bin/sh\nexec python3 {H}/me.py {box} \"$@\"\n"); me.chmod(0o755); (box / "prompt.md").write_text(T.prompt(s, why, box)); t = time.time(); s.awake = True; proc = None; closed = None; note = "(the mind ended without a word)"
        if T.mind: proc = subprocess.Popen(T.mind, shell=True, cwd=box / "scratch", env={**os.environ, "HH_LEVEL": str(s.k), "HH_BOX": str(box), "HH_KITCHEN_ID": str(T.id)}, stdin=open(box / "prompt.md"), stdout=open(box / "said.txt", "w"), stderr=subprocess.STDOUT)
        else: (T.box / f"{id}.wake").write_text(json.dumps(dict(box=str(box), inner=any(l.awake for l in T.levels if l is not s))))
        try:
            while True:
                q = sorted(box.glob("ask-*.json"))
                for f in q:
                    r = json.loads(f.read_text()); f.unlink()
                    if closed and r["cmd"] in ("do", "offers", "look", "fact"): r = dict(r, cmd="log", args=[3])
                    if r["cmd"] == "sleep": note = " ".join(r["args"]); s.up = r["up"] and (note or "handed back up") or None; out = "Good night. Everything in scratch is gone now."
                    else:
                        try: out = s.ask(r["cmd"], r["args"], r["text"])
                        except T.Over as e:              # the kitchen closed under my hands; I still decide myself when to sleep
                            closed = e; s.hear("mind.did", command=" ".join(r["args"]), outcome="the kitchen closed while I did this: " + ("the job was finished" if b.success else "not finished")); out = ("The kitchen closed while I did this: " + ("the job is finished." if b.success else "the job was not finished.") + " I can no longer act here, but I am awake and can still work on myself.")
                        except Exception as e: out = f"{type(e).__name__}: {e}"
                    p = box / f.name.replace("ask", "reply"); p.with_suffix(".tmp").write_text(out if isinstance(out, str) else json.dumps(out, indent=1, default=str)); p.with_suffix(".tmp").rename(p)
                    if r["cmd"] == "sleep" and closed: raise closed
                    if r["cmd"] == "sleep": return (s.me.state["commands"], s.fitness if s.k == T.n else None) != old
                if closed and proc and proc.poll() is not None: raise closed
                if not proc and time.time() - t > 1200 and any(l.awake for l in T.levels if l is not s) and (T.box / f"{id}.wake").exists(): (T.box / f"{id}.wake").unlink(); note = "(nobody came to think)"; return False
                if proc and proc.poll() is not None: return (s.me.state["commands"], s.fitness if s.k == T.n else None) != old
                time.sleep(.15)
        finally:
            s.awake = False; s.hear("mind.slept", note=note, secs=round(time.time() - t)); T.letters.append(dict(level=s.k, t=b.t, why=why, note=note, secs=round(time.time() - t))); T.dreams.append((box / "prompt.md").read_text()); shutil.rmtree(box, ignore_errors=True)
    awake = False; fitness = None; why = ""; gave = None; handed = None
    def ask(s, cmd, a, text):
        """what `./me ...` can do while my mind is awake"""
        T = s.T; me = s.me; s.sync()
        if cmd == "brief": return me.brief(*a)
        if cmd == "look": return T.S.tell()
        if cmd == "fact": from facts import Want; return Want(T.F, {" ".join(a): 1}, s.t0).values()
        if cmd == "log": return "\n".join(json.dumps(e) for e in list(s.log)[-int(a[0] if a else 40):])
        if cmd == "view": return me.view(a[0], *a[1:])
        if cmd == "make":
            brief = "--brief" in a; kind, name, *summary = [x for x in a if x != "--brief"]; compile(text, name, "exec")
            if kind == "fact":
                from facts import Facts
                if name in Facts.FN or not name.isidentifier(): return "that name is taken, or is not a name"
                N = {}; exec(text, N)
                if not callable(N.get("value")): return "a fact needs value(*args)"
                s.hear("fact.made", name=name, summary=" ".join(summary), source=text); return f"made fact/{name}: use {name}(...) in a fitness function, in calls() and in fact()"
            old = me.state[kind + "s"].get(name, {}).get("source")
            if old is not None and old != s.known.get((kind, name)): s.known[kind, name] = old; return f"not made: another of my bodies wrote {kind}/{name} while I was awake. This is its text; make yours again if it should replace it:\n{old}"
            if kind == "command":
                N = s.hands(); exec(compile(text, f"<{name}>", "exec"), N)
                if not callable(N.get("offers")) or not callable(N.get("act")): return "a command needs offers() and act(*args)"
            me.hear({"name": f"{kind}.made", "payload": {"name": name, "summary": " ".join(summary), "source": text, "by": "mind", **({"brief": True} if brief else {})}}); s.sync(); s.known[kind, name] = text; return f"made {kind}/{name}" + (f"\noffers now: {list(N['offers']())[:6] if s.want else '(nobody pays me yet)'}" if kind == "command" else "")
        if cmd == "retire": me.retire(*a[:2]); s.sync(); return "retired"
        if cmd == "want": me.want(a[0], a[1], " ".join(a[2:])); s.sync(); return "declared"
        if cmd == "close": me.close(a[0], a[1], " ".join(a[2:])); s.sync(); return "closed"
        if cmd == "hear": e = json.loads(text or " ".join(a)); me.hear(e); s.sync(); return "heard"
        if cmd == "offers":
            if not s.want: return "nobody pays me yet"
            return {n: dict(args=p["act"]["args"], promises=list(x), want=round(p["want"], 2), kept_missed=s.bets.score[n]) for n, (p, x) in s.offers().items()} or "none of my commands promises anything"
        if cmd == "fitness":
            if s.k != T.n: return "your fitness function comes from the level above you"
            from facts import Want
            f = json.loads(text or " ".join(a)); w = Want(T.F, f, s.t0); v = w.values(); s.fitness = f; s.want = w; s.hear("fitness.written", terms=f, instruction=T.lang); return {"now": v}
        if cmd == "do":
            def val(x):
                try: return json.loads(x)
                except ValueError: return x or None
            a = [a[0], *map(val, a[1:])]; t0 = T.b.t; T.stack.append(s)
            try: s.command(a[0])["act"](*a[1:]); r = "done"
            except T.Miss as e: r = f"Miss: {e}"
            except Broke as e: r = f"broke off: {e}"
            finally: T.stack.pop()
            s.hear("mind.did", command=a[0], args=a[1:], outcome=r); return f"{r} ({(T.b.t - t0) / 20:.0f} s)" + (f"\nwhat I am paid for is now {s.want.values()}" if s.want else "")
        return f"no such word: {cmd}"
class Tower:
    def __init__(s, b, n, home, id, lang, official):
        from words import Scene; from facts import Facts; from arm import Miss, Over; import birth
        s.official = official; s.b, s.n, s.home, s.id, s.lang, s.Miss, s.Over = b, n, Path(home), id, lang, Miss, Over; s.box = s.home / "box"; s.box.mkdir(parents=True, exist_ok=True); s.mind = os.environ.get("HH_MIND"); s.S = Scene(b); s.F = Facts(b, s.S); s.stack, s.trace, s.letters, s.dreams, s.levels = [], [], [], [], []
        s.raw = dict(reach=b.reach, goto=b.goto)
        for k in range(1, n + 1): s.levels.append(Level(s, k, s.levels[-1] if s.levels else None))
        for l in s.levels: birth.born(l, n)
        if n > 1: s.wire()
        b.on_step = s.tick
    def wire(s):
        """the given skills of level 2 move the hand and the wheels only through level 1"""
        b, L = s.b, s.levels[0]; busy = [False]; raw = s.raw
        def through(kind, call, **aim):
            if busy[0]: return call()
            busy[0] = True; s.F.aim = dict(aim, kind=kind, call=call); L.why = ""
            try:
                ok = L.pursue({"at_aim()": 1})["at_aim()"] > .97
                if not ok: raise s.Miss(L.why or f"the hand did not get there")
                return s.F.aim.get("result")
            finally: busy[0] = False; s.F.aim = None
        def reach(p, R, ignore=None, v=.045, budget=3.0, q=None, tol=.015, again=True):
            if ignore is not None: return raw["reach"](p, R, ignore, v, budget, q, tol, again)          # touching on purpose, close to the goal
            return through("reach", lambda **k: raw["reach"](p, R, **{**dict(v=v, budget=budget, q=q, tol=tol), **k}), p=np.asarray(p, float), R=R)
        def goto(g):
            g = np.asarray(g, float); c = b.base4()
            if np.linalg.norm(g[:2] - c[:2]) < .10: return raw["goto"](g)
            through("goto", lambda: raw["goto"](g), goal=g); return True
        b.reach, b.goto = reach, goto
    def on(s, x, y, part=None):
        """a forecast: x ends up in or on y, the hand off it"""
        return {f"inside({x},{y})": 1, f"on({x},{y})": 1, f"held({x})": 0, f"clear({x})": 1, "hand_empty()": 1, "@moved": (x,), **({f"inside({x},{y},{part})": 1, f"on({x},{y},{part})": 1} if part else {})}
    def do(s, word, **k):
        """one of the body's given skills (body/words.py)"""
        import words; words.do(s.b, s.S, {"do": word, **{a: v for a, v in k.items() if v is not None}})
        if word == "press": n = f"pressed({k['what']},{k['button']})"; s.F.ev[n] = s.F.ev.get(n, 0) + 1
    def tick(s, b):
        """twenty times a second: time runs on; now and then every level looks whether its time is up or something fell"""
        if b.t % 2 == 0: s.F.track()
        if b.t % 20 == 0:
            fell = [x for x in s.S.names if ("fell", x) not in s.F.ev and s.F.get("floor", (x,))]
            for x in fell: s.F.ev["fell", x] = 1; [l.hear("fact.fell", thing=x) for l in s.levels[1:] or s.levels]
            for l in s.stack:
                if l.end and b.t > l.end + 40: raise Broke(l, "the time my parent gave me is up")
            if fell and s.stack: raise Broke(next((l for l in s.stack if l.k == min(2, s.n)), s.stack[0]), f"{fell[0]} fell on the floor, where the arm cannot reach it")
    def prompt(s, l, why, box):
        me = l.me; t = (H / "WAKE.md").read_text(); src = "\n\n".join(f"### `{f.name}`\n```python\n{f.read_text().rstrip()}\n```" for f in (H.parents[2] / "hh/self.py", H.parents[2] / "hh/embody.py", H / "tower.py", H / "facts.py"))
        E = [e for e in l.log if e["payload"].get("kitchen") == s.id or e["by"] == s.id and e["name"].startswith("embody")]; b = s.b; lines = []
        for e in E[-60:]:
            p = e["payload"]
            if e["name"].startswith("embody"): x = f"bet: {p['bet']['act']['command']}{tuple(p['bet']['act']['args'])} promises {list(p['bet']['expect'])}" if p["bet"] else ("KEPT" if p["result"]["kept"] else "declined" if p["state"].get("refused") else "MISSED") + f" by {p['result']['id']}, earned {p['result']['earned']} in {p['result']['secs']:.0f} s. {p['result']['why']}"
            else: x = e["name"] + " " + json.dumps({k: v for k, v in p.items() if k not in ("kitchen", "tick", "source")})
            lines.append(f"{p.get('tick', 0) / 20:5.0f}s  {x[:420]}")
        dreams = [f"- {e['payload'].get('note', '')[:600]}" for e in l.log if e["name"] == "mind.slept"][-8:]; br = me.brief(); sc = l.bets.score
        cmds = "\n".join(f"- `{n}` (kept {sc[n][0] - 1}, missed {sc[n][1] - 1}): {x}" for n, x in br["commands"].items()) or "- none yet"; views = "\n".join(f"- `{n}`: {x}" for n, x in br["views"].items()) or "- none yet"; ints = "\n".join(f"- `{n}`: {x}" for n, x in br["intents"].items()) or "- none"
        top = l.k == s.n; now = l.want.values() if l.want else {}
        return t.format(level=l.k, n=s.n, name=l.name, box=box / "scratch", why=why, time=f"{b.t / 20:.0f} s into this kitchen. The benchmark counts it as solved if it is done within {s.official / 20:.0f} s; after that the kitchen stays open and what I learn still counts", place=(H / "places" / (f"L{l.k}.md" if s.n > 1 else "one.md")).read_text().strip(),
            paid=(f"The instruction of this kitchen: **{s.lang}**\n\n" if top else "") + ("I am paid for:\n" + "\n".join(f"- `{k}` at price {p:g}, now {now[k]:.2f}" for k, p in l.want.terms.items()) + "".join(f"\n\n`{n}` is a fact made by a level of me:\n```python\n{s.F.own[n].strip()}\n```" for n in dict.fromkeys(c[0] for c in l.want.calls) if n in s.F.own) if l.want else "Nobody is above me: I write the fitness function of this kitchen myself (`./me fitness`)."),
            log="\n".join(lines) or "(nothing yet in this kitchen)", commands=cmds, views=views, facts="\n".join(f"- `{n}`: {x}" for n, x in l.facts.items()) or "- none yet", intents=ints, projected="\n\n".join(f"#### {k}\n{v if isinstance(v, str) else json.dumps(v)}" for k, v in br["projected"].items()) or "(I have no view that shows itself on waking)", dreams="\n".join(dreams) or "- this is my first wake ever", scene=s.S.tell(), source=src)
    def live(s):
        top = s.levels[-1]; b = s.b; top.t0 = 0; top.wake("empty: a new kitchen, a new instruction, and no fitness function yet")
        while top.fitness and b.t < b.horizon:
            top.up = None
            try: v = top.pursue(top.fitness)
            except s.Miss as e: v, why = None, f"error: my fitness function cannot be measured: {e}"
            if v is not None:
                if any(x < .97 if top.fitness[k] > 0 else x > .03 for k, x in v.items()): return              # my mind let it go
                b.settle(); why = "miss: everything in my fitness function is true, and yet the kitchen is not finished. It leaves out something the instruction asks for"
            top.up = None; top.wake(why)
            if top.up: return
def main():
    task, seed = os.environ["HH_KITCHEN"].split(":"); seed = int(seed); note = os.environ.get("HH_NOTE", "try"); n = int(os.environ.get("HH_LEVELS", 4)); home = Path(os.environ.get("HH_HOME", f"/tmp/tower/{note}")); import run; keep = run.slot()
    with contextlib.redirect_stdout(io.StringIO()): import robocasa; from robocasa.utils.env_utils import create_env; from robocasa.utils.dataset_registry_utils import get_task_horizon; import mind; from arm import Over, Miss
    env = create_env(task, split=os.environ.get("HH_SPLIT", "pretrain"), seed=seed); env.use_camera_obs = False; env.has_offscreen_renderer = False; env.reset(); official = get_task_horizon(task); b = mind.make(env, 10 ** 9, None, seed); lang = env.get_ep_meta().get("lang", ""); start = bool(env._check_success()); end = "let go"; T = None; t0 = time.time()
    k = f"kitchen{int(time.time()) % 10 ** 7}{os.getpid() % 1000:03d}"                       # a self is told the instruction, not the name of the task
    try: b.wait(8); T = Tower(b, n, home, k, lang, official); T.live()
    except Over: end = "over"
    except Exception as x: end = f"error: {type(x).__name__}: {x} " + traceback.format_exc()[-700:]
    W = T.letters if T else []; r = dict(task=task, seed=seed, note=note, levels=n, kitchen=k, success=bool(b.success) and not start and b.t <= official, solved_late=bool(b.success) and not start and b.t > official, true_at_start=start, steps=b.t, horizon=official, wakes={f"L{i}": sum(x["level"] == i for x in W) for i in range(1, n + 1)}, bets={f"L{i}": [sum(x["level"] == i and x["kept"] for x in T.trace), sum(x["level"] == i and not x["kept"] and not x["refused"] for x in T.trace)] for i in range(1, n + 1)} if T else {}, wall=round(time.time() - t0), end=end, lang=lang)
    if T and not end.startswith("error"): [l.hear("kitchen.closed", instruction=lang, secs=round(b.t / 20), how="the kitchen closed because the job was finished" if b.success else "the kitchen closed and the job was not finished") for l in T.levels]
    f = open(os.environ.get("HH_LEDGER", H / "ledger.jsonl"), "a"); fcntl.flock(f, 2); f.write(json.dumps(r) + "\n"); f.close()
    d = home / "talk"; d.mkdir(parents=True, exist_ok=True); (d / f"{task}-{seed}.json").write_text(json.dumps(dict(r, minds=W, trace=T.trace if T else [], prompts=T.dreams[:3] if T else [], events=b.events[-150:]), default=str, indent=1)); print(task, seed, r["success"], b.t, end[:900], flush=True); os._exit(0)
if __name__ == "__main__": main()
