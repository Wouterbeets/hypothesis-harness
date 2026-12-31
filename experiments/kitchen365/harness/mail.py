#!/usr/bin/env python3
"""Letters between running kitchens and the LLM minds. A kitchen writes BOX/LEVEL/ID.letter and waits for ID.answer.
  mail.py wait LEVEL [MINUTES]    take the next letter for this level (task | skill) and print it; exit 4 if none came
  mail.py answer ID < file        send the answer (JSON) back"""
import os, sys, time, json, glob
from pathlib import Path
BOX = Path(os.environ.get("HH_MAIL", "/tmp/hhmail"))
def ask(level, id, text, limit=1500):
    d = BOX / level; d.mkdir(parents=True, exist_ok=True); t = d / f"{id}.tmp"; t.write_text(text); t.rename(d / f"{id}.letter"); a = BOX / f"{id}.answer"; t0 = time.time()
    while time.time() - t0 < limit:
        if a.exists():
            try: r = json.loads(a.read_text()); a.rename(BOX / f"{id}.done"); return r
            except json.JSONDecodeError: pass
        time.sleep(.2)
    return None
if __name__ == "__main__":
    if sys.argv[1] == "wait":
        end = time.time() + 60 * float(sys.argv[3] if len(sys.argv) > 3 else 9)
        while time.time() < end:
            for f in sorted((BOX / sys.argv[2]).glob("*.letter"), key=lambda f: f.stat().st_mtime if f.exists() else 0):
                try: f.rename(f.with_suffix(".taken"))
                except OSError: continue
                print(f"LETTER {f.stem}\n" + f.with_suffix(".taken").read_text()); sys.exit(0)
            if (BOX / "stop").exists(): print("STOP: no more letters, you are done"); sys.exit(0)
            time.sleep(.3)
        print("no letter yet, wait again"); sys.exit(4)
    x = sys.stdin.read(); i = x.find("{"); json.loads(x[i:x.rfind("}") + 1]); p = BOX / f"{sys.argv[2]}.tmp"; p.write_text(x[i:x.rfind("}") + 1]); p.rename(BOX / f"{sys.argv[2]}.answer"); print("sent")
