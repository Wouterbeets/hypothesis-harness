"""What a body is born with: the given arm skills, as commands in the self log of the level that moves the hand. Levels above are born knowing nothing.
A mind may read, rewrite or retire any of them."""
CARRY = '''
def offers():
    for f, a in calls("inside", "on", "beside", "under_water", "on_burner"):
        x = a[0]
        if x not in objects(): continue
        if f in ("inside", "on"):
            y, part = a[1], a[2] if len(a) > 2 else None
            if y in objects() or y in fixtures(): yield (x, y, part), on(x, y, part)
        if f == "beside" and a[1] in objects(): yield (x, a[1], "beside"), {f"beside({x},{a[1]})": 1, f"held({x})": 0, f"clear({x})": 1, "hand_empty()": 1}
        if f == "under_water":
            for y in fixtures():
                if "sink" in y: yield (x, y, "under_water"), {**on(x, y), f"under_water({x})": 1}
        if f == "on_burner": yield (x, a[1], "burner:" + a[2]), {**on(x, a[1]), f"on_burner({x},{a[1]},{a[2]})": 1}
def act(x, y, part=None):
    k = dict(grasp="GRASP")
    if part == "beside": k["beside"] = y
    elif part and part.startswith("burner:"): k.update(burner=part[7:]); k["in"] = y
    else: k["on" if "counter" in y or "island" in y or "dining" in y else "in"] = y; k["part"] = part
    do("put", obj=x, **k)
'''
HANDS = {
    "carry": ("take a thing and set it down in, on or beside another thing, under the tap, or on a burner; any grip", CARRY.replace("GRASP", "any")),
    "carry_from_above": ("the same, gripping from above", CARRY.replace("GRASP", "top")),
    "carry_from_the_side": ("the same, gripping from the side: low shelves, tall things", CARRY.replace("GRASP", "side")),
    "pick": ("take a thing and keep it in the hand", '''
def offers():
    for f, a in calls("held"):
        if a[0] in objects(): yield (a[0],), {f"held({a[0]})": 1, "hand_empty()": 0, "@moved": (a[0],)}
def act(x): b.pick(S.o(x))
'''),
    "let_go": ("set down what is in the hand, and get the hand clear", '''
def offers():
    if not fact("hand_empty"): yield (), {"hand_empty()": 1, **{f"held({x})": 0 for x in objects()}, **{f"clear({x})": 1 for x in objects()}}
def act(): do("let_go"); fold()
'''),
    "step_away": ("roll back a little and fold the arm, so that the hand is clear of everything", '''
def offers():
    if fact("hand_empty"): yield (), {f"clear({x})": 1 for x in objects()}
def act(): fold(); do("back_up")
'''),
    "open_or_close": ("doors, drawers, and the lid of a blender", '''
def offers():
    for f, a in calls("open", "lid"):
        part = a[1] if len(a) > 1 else None; n = f"{f}({a[0]}{',' + part if part else ''})"
        for v in (0, 1): yield (a[0], part, v if f == "open" else 1 - v), {n: v}
def act(f, part, v): do("open" if v else "close", what=f, part=part)
'''),
    "turn": ("move a joint (knob, lever, tap, spout, lid, rack, mixer head) to a value", '''
def offers():
    for f, a in calls("joint"):
        lo, hi = b.m.jnt_range[b.jid(S.f(a[0]).naming_prefix + a[1])]
        for v in sorted({round(float(x), 3) for x in [*np.linspace(lo, hi, 13), 0, .8, 1.0, 1.6, -1.0, -1.6] if lo <= x <= hi}): yield (a[0], a[1], v), {f"joint({a[0]},{a[1]})": v}
    for f, a in calls("water"):
        lo, hi = b.m.jnt_range[b.jid(S.f(a[0]).naming_prefix + "handle_joint")]
        for v in (0, 1): yield (a[0], "handle_joint", min(.8, float(hi)) * v), {f"water({a[0]})": v}
def act(f, j, v): do("turn", what=f, joint=j, to=v)
'''),
    "press": ("press a button", '''
def offers():
    for f, a in calls("pressed"): yield tuple(a), {f"pressed({a[0]},{a[1]})": fact("pressed", *a) + 1}
    for f, a in calls("running"):
        for n in S.buttons(S.f(a[0])):
            if "stop" in n: yield (a[0], n), {f"running({a[0]})": 0}
            elif "start" in n or "button" in n: yield (a[0], n), {f"running({a[0]})": 1}
def act(f, n): do("press", what=f, button=n)
'''),
    "go": ("drive to stand in front of a fixture", '''
def offers():
    for f, a in calls("near"): yield tuple(a), {f"near({a[0]})": 1}
def act(f): do("go", to=f)
'''),
    "tilt": ("lean what is held over and level it again", '''
def offers():
    for f, a in calls("tilted"):
        for d in (15, 25, 40, 55): yield (a[0], d), {f"tilted({a[0]})": d, f"held({a[0]})": 1}
def act(x, d): do("tilt", obj=x, deg=d, secs=1)
'''),
    "pour": ("tip a pan over a plate so that what lies in it falls there", '''
def offers():
    for f, a in calls("inside", "on"):
        if a[0] in objects() and a[1] in objects():
            for p in objects():
                if p != a[1] and fact("inside", a[0], p): yield (p, a[1]), {f"{f}({a[0]},{a[1]})": 1, "@moved": (a[0],)}
def act(p, y): do("pour", obj=p, onto=y)
'''),
    "wait": ("let two seconds pass", '''
def offers():
    g = {"elapsed()": fact_elapsed() + 2}
    for f, a in calls("soaked", "secs_running"):
        if f == "secs_running" and fact("running", *a) or f == "soaked" and fact("under_water", *a): g[f"{f}({','.join(a)})"] = fact(f, *a) + 2
    yield (), g
def act(): do("wait", secs=2)
'''),
}
MOTION = {
    "reach_free": ("a planned way for the arm to where the hand should be, touching nothing", '''
def offers():
    if aim() and aim()["kind"] == "reach": yield (), {"at_aim()": 1}
def act(): aim()["call"]()
'''),
    "reach_after_folding": ("fold the arm first, then the planned way", '''
def offers():
    if aim() and aim()["kind"] == "reach": yield (), {"at_aim()": .9}
def act(): fold(); aim()["call"](q=None)
'''),
    "reach_after_easing_off": ("back the hand out and up a little, then the planned way", '''
def offers():
    if aim() and aim()["kind"] == "reach": yield (), {"at_aim()": .85}
def act():
    p, R = b.eef(); b.go(p - R[:, 2] * .05 + [0, 0, .04], v=.03, settle=3, stop=b.slipping if b.held else None); aim()["call"](q=None)
'''),
    "roll_free": ("a planned way for the wheels to where the base should be", '''
def offers():
    if aim() and aim()["kind"] == "goto": yield (), {"at_aim()": 1}
def act(): aim()["call"]()
'''),
    "roll_after_backing_up": ("a little straight back first, then the planned way", '''
def offers():
    if aim() and aim()["kind"] == "goto": yield (), {"at_aim()": .9}
def act(): do("back_up"); aim()["call"]()
'''),
}
def born(level, n):
    if any(e["name"] == "life.began" for e in level.log): return
    import fcntl
    with open(level.log.path.parent / "birth.lock", "w") as f:
        fcntl.flock(f, 2); level.sync()
        if level.me.commands or any(e["name"] == "life.began" for e in level.log): return
        given = MOTION if n > 1 and level.k == 1 else HANDS if n == 1 or level.k == 2 else {}
        for name, (summary, source) in given.items(): level.me.make("command", name, summary, source.strip() + "\n")
        level.me.hear({"name": "life.began", "payload": {"level": level.k, "of": n}}); level.sync()
