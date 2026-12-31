#!/usr/bin/env python3
"""./me ...: how an awake mind works on its self. It asks the kitchen, which keeps the log. See `Level.ask` in tower.py."""
import json, sys, time
from pathlib import Path
box, *a = sys.argv[1:]; box = Path(box); cmd, *a = a or ["brief"]
last = box / "waiting"
if cmd == "again":
    if not last.exists(): sys.exit("nothing is on its way")
    r = Path(last.read_text())
else:
    text = sys.stdin.read() if cmd == "make" or cmd in ("fitness", "hear") and not a else ""; n = time.time_ns(); f = box / f"ask-{n}.json"; r = box / f"reply-{n}.json"
    if not box.exists(): sys.exit("this mind is asleep: its scratch is gone")
    up = "--up" in a; a = [x for x in a if x != "--up"]; last.write_text(str(r)); f.with_suffix(".tmp").write_text(json.dumps(dict(cmd=cmd, args=a, text=text, up=up))); f.with_suffix(".tmp").rename(f)
t0 = time.time()
while True:
    try: print(r.read_text()); break
    except FileNotFoundError: pass
    if not box.exists(): print("asleep" if cmd == "sleep" else "the kitchen has closed, this mind is asleep now"); break
    if time.time() - t0 > 100: print("no answer yet: it is still going on, maybe a mind below me is awake and working. `./me again` waits on for the answer"); break
    time.sleep(.1)
