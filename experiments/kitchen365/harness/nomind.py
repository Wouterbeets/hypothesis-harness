"""LLMs off. The same letters as mail.py, answered by matching words: verbs, the names in the scene, and the nearest fixture of the kind that is named. A failed step is tried once more as it is. No task was given a rule of its own."""
import json, re
FX = [("toaster oven", "ToasterOven"), ("coffee machine", "CoffeeMachine"), ("stand mixer", "StandMixer"), ("mixer", "StandMixer"), ("electric kettle", "ElectricKettle"), ("microwave", "Microwave"), ("dishwasher", "Dishwasher"), ("fridge", "Fridge"), ("refrigerator", "Fridge"), ("freezer", "Fridge"),
      ("toaster", "Toaster"), ("blender", "Blender"), ("oven", "Oven"), ("oven", "ToasterOven"),  ("sink", "Sink"), ("faucet", "Sink"), ("tap", "Sink"), ("spout", "Sink"), ("water", "Sink"), ("stove", "Stove"), ("burner", "Stove"), ("dining counter", "dining"), ("dining table", "dining"), ("island", "dining"), ("counter", "Counter"), ("table", "dining"), ("cabinet", "Cabinet"), ("shelf", "Cabinet"), ("cupboard", "Cabinet"), ("drawer", "Drawer")]
KIND = dict(meat="steak chicken fish shrimp drumstick", drink="juice wine beer water can soda liquor milk", fruit="apple banana peach mango orange lemon lime kiwi pear strawberry grape", vegetable="carrot corn onion potato tomato squash broccoli cucumber garlic mushroom pepper lettuce eggplant", condiment="ketchup mustard shaker syrup bottle", dish="bowl plate cup mug", container="tupperware")
def scene(t):
    O = [m[1] for m in re.finditer(r"^  (\S+) \([-\d. ]+\) [\d.x]+ on/in:", t, re.M)]; F = [(m[1], m[2], m[0]) for m in re.finditer(r"^  (\S+) (\w+)(?: \(dining.*?\))? at \(.*$", t, re.M)]
    return O, F, {m[1]: m[2] for m in re.finditer(r"^  (\S+) \([-\d. ]+\) [\d.x]+ on/in: (.*)$", t, re.M)}
def plan(lang, t):
    O, F, W = scene(t); steps = []; last = []; lastf = None; base = lambda o: re.sub(r"_\d+$", "", o).replace("_", " ")
    def fx(s, i=0):
        """nearest fixture of the first kind named in s"""
        H = sorted([(s.find(w), -len(w), k) for w, k in FX if w in s])
        for _, _, k in H:
            for n, c, l in F:
                if k == "dining" and "dining counter" in l or k == c or k in ("Fridge", "Stove") and (c.startswith(k)) or k == "Stove" and "Stove" in c or k == "Cabinet" and "Cabinet" in c: return n, c, l
        return None
    def things(s):
        """objects named in s, all of a kind when the word is plural or 'all', in the order of the words"""
        o = []
        for x in O:
            b = base(x); k = next((k for k, v in KIND.items() if re.search(rf"\b{k}s?\b", s) and any(w in v.split() for w in b.split())), None); m = re.search(rf"\b{re.escape(b)}(e?s)?\b", s) or re.search(rf"\b{b.split()[-1]}(e?s)?\b", s) or (re.search(rf"\b{k}s?\b", s) if k else None)
            if m: o.append((m.start(), bool(m[0].endswith("s") and not b.endswith("s")) or bool(re.search(r"\b(all|both|two|each|every)\b", s)), b if not k else k, x))
        out = []; seen = set()
        for p, many, b, x in sorted(o, key=lambda z: z[0]):
            if (p, b) in seen and not many: continue
            seen.add((p, b)); out.append(x)
        return out
    for c in re.split(r"[.;]\s*|,?\s*\bthen\b\s*|,?\s+and\s+(?=(?:place|put|close|open|turn|press|start|set|move|pick|take|return|bring|pour|push)\b)|,\s*(?=(?:place|put|close|open|turn|press)\b)", lang.lower()):
        c = c.strip(" ,")
        if not c: continue
        f = fx(c); n = f[0] if f else None; J = re.findall(r"(\w+)=(-?[\d.]+)\[(-?[\d.]+),(-?[\d.]+)\]", f[2]) if f else []
        if not f and lastf and re.search(r"\b(it|button|door|doors|knob|timer|lever|on|off)\b", c) and re.match(r"(press|turn|set|start|close|open|push)\b", c): f = lastf; n = f[0]; J = re.findall(r"(\w+)=(-?[\d.]+)\[(-?[\d.]+),(-?[\d.]+)\]", f[2])
        lastf = f or lastf
        if re.match(r"(\w+ )?(open|close|shut)\b", c) and f and "StandMixer" in f[1]: steps.append({"do": "turn", "what": n, "joint": "head_joint", "to": 1.5 if "open" in c else 0}); continue
        if re.match(r"(\w+ )?(open|close|shut)\b", c) and f and f[1] != "Counter": steps.append({"do": "open" if "open" in c else "close", "what": n, **({"part": "freezer" if "freezer" in c else "fridge"} if "Fridge" in f[1] else {})}); continue
        if re.search(r"\b(navigate|go) to\b", c) and f and not things(c): steps.append({"do": "go", "to": n}); continue
        if re.search(r"\b(press|push|start|turn|set|switch|adjust|lower|preheat|slide|run)\b", c) and f and not re.search(r"\b(place|put|pick|move)\b", c):
            B = re.search(r"buttons: (.*?)(?: running|$)", f[2]); off = re.search(r"\b(off|stop)\b", c)
            if B and ("button" in c or "Microwave" in f[1] or "Coffee" in f[1]): b = B[1].split(); steps.append({"do": "press", "what": n, "button": next((x for x in b if ("stop" if off else "start") in x), b[0])}); continue
            key = ["spout"] if "spout" in c else ["temp"] if "temp" in c or "preheat" in c else ["time"] if "tim" in c else ["rack"] if "rack" in c else ["lever", "switch", "handle_joint", "time", "knob", "head"]
            j = next((x for k in key for x in J if k in x[0] and all(w in x[0] for w in re.findall(r"\b(front|rear|left|right|center)\b", c) if "knob_" in x[0])), None)
            if j: v, lo, hi = map(float, j[1:]); far = hi if abs(hi - v) > abs(v - lo) else lo; steps.append({"do": "turn", "what": n, "joint": j[0], "to": 0 if off or "slide" in c and " in" in c and "out" not in c else hi if "right" in c and "spout" in c else lo if "spout" in c else .9 if "lower" in c else far * (.6 if "knob" in j[0] else 1)})
            continue
        if re.match(r"(\w+ )?tilt\b", c) and things(c): last = things(c)[-1:]; steps.append({"do": "tilt", "obj": last[0]}); continue
        m = re.search(r"\b(next to|beside|alongside|near|into|inside|onto|on top of|on|in|under|to)\b(?!.*\b(next to|beside|alongside|into|inside|onto|on top of|on|in|under|to)\b)", c)
        cut = [z for z in re.finditer(r"\b(next to|beside|alongside|into|inside|onto|on top of|on|in|under|to)\b", c)]; src = re.search(r"\bfrom\b", c)
        A = things(c.split(" from ")[0] if src else c[:cut[0].start()] if cut else c)
        if not A and re.search(r"\b(it|them|both|these)\b", c): A = last
        if A: last = A
        if not re.search(r"\b(place|put|move|bring|return|add|stack|transfer|arrange|set|store)\b", c) or not A or not cut: continue
        z = next((q for q in cut if not src or q.start() > src.start()), cut[0]); tail = c[z.start():]; z2 = next((q for q in cut if q.start() >= z.start()), z); dest = [x for x in things(tail) if x not in A]; f = fx(tail); w0 = re.match(r"\S+(?: (?:to|top of))?(?: (?:the|a|an|that|this|its|their|each))? (.*)", tail)
        if f and w0 and dest and any(w0[1].startswith(w) for w, _ in FX): dest = []          # the first thing named after the word is a fixture
        for i, a in enumerate(A):
            if z[1] in ("next to", "beside", "alongside") and dest: steps.append({"do": "put", "obj": a, "beside": dest[min(i, len(dest) - 1)]})
            elif dest: steps.append({"do": "put", "obj": a, "in": dest[i % len(dest)] if "each" in tail else dest[0], "avoid": A[:i]})
            elif f: steps.append({"do": "put", "obj": a, ("on" if f[1] == "Counter" else "in"): f[0]})
    return steps
def ask(level, id, text, limit=0):
    lang = re.search(r"INSTRUCTION[^:]*: (.*)", text)[1]
    if level == "skill": return {}                       # nobody repairs: back to the plan, once more from the top with the scene as it is now
    done = set(re.findall(r"^done: (.*)$", text, re.M)); return {"steps": [s for s in plan(lang, text) if json.dumps(s) not in done]}
if __name__ == "__main__":
    import glob
    for f in sorted(glob.glob("/tmp/hhtalk/*.json")):
        r = json.load(open(f))
        if r["talk"]: print(r["task"], "|", r["lang"], "|", " ; ".join(" ".join(f"{k}={v}" if k != "do" else v for k, v in s.items()) for s in plan(r["lang"], r["talk"][0]["letter"])))
