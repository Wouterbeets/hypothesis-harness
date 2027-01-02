#!/usr/bin/env python3
"""take.py HOME [inner]: a fresh mind waits here until some level of some kitchen wakes, and gets its prompt. Used when the minds are not started by HH_MIND.
inner: only for a level that wakes below another awake mind, so that such a one never waits in vain. Says WAIT AGAIN as long as the life goes on, NOT NEEDED when it is over."""
import json, os, sys, time
from pathlib import Path
H = Path(sys.argv[1]); box = H / "box"; inner = "inner" in sys.argv; here = H / f"waiting-{'inner' if inner else 'any'}-{os.getpid()}"; box.mkdir(parents=True, exist_ok=True); here.touch(); t0 = time.time(); calm = seen = t0
def live(p):
    try: os.kill(int(p.name.split("-")[-1]), 0); return True
    except OSError: p.unlink(missing_ok=True); return False
try:
    while time.time() - t0 < 560:
        for w in sorted(box.glob("*.wake"), key=lambda p: p.name):
            try: r = json.loads(w.read_text())
            except (OSError, ValueError): continue
            if inner and not r["inner"]: continue
            try: w.rename(w.with_suffix(".given"))
            except OSError: continue
            print(f"{r['box']}/prompt.md"); sys.exit()
        if any((box / p.stem).is_dir() for p in box.glob("*.given")) or inner and any(live(p) for p in H.glob("waiting-any-*")): calm = time.time()
        if (H / "alive").exists(): seen = time.time()  # between two sets of kitchens it is gone for a moment
        if time.time() - seen > 60 or inner and time.time() - calm > 60: print("NOT NEEDED"); sys.exit()
        time.sleep(.3)
    print("WAIT AGAIN" if inner or (H / "alive").exists() else "NOT NEEDED")
finally: here.unlink(missing_ok=True)
