#!/usr/bin/env python3
import json, os, re, subprocess, time
from pathlib import Path

CFG = Path(os.environ.get("FLEET_DIR", "/tmp/kitchen_fleet")) / "broker_config.json"

def parse_usage():
    p = subprocess.run(["agy", "usage"], capture_output=True, text=True, timeout=30)
    txt = p.stdout + "\n" + p.stderr
    g_wk = re.search(r"Gemini Models\s+Weekly Limit Remaining\s+(\d+)%", txt)
    g_fh = re.search(r"Gemini Models\s+Five Hour Limit Remaining\s+(\d+)%", txt)
    c_wk = re.search(r"Claude and GPT models\s+Weekly Limit Remaining\s+(\d+)%", txt)
    c_fh = re.search(r"Claude and GPT models\s+Five Hour Limit Remaining\s+(\d+)%", txt)
    return (
        int(g_wk.group(1)) if g_wk else None,
        int(g_fh.group(1)) if g_fh else None,
        int(c_wk.group(1)) if c_wk else None,
        int(c_fh.group(1)) if c_fh else None,
    )

LOG_PATH = Path(os.environ.get("FLEET_DIR", "/tmp/kitchen_fleet")) / "broker.jsonl"

def model_healthy(prefix, window_s=1800):
    if not LOG_PATH.exists():
        return True
    try:
        recent = []
        now = time.time()
        for line in LOG_PATH.read_text().splitlines()[-120:]:
            if not line.strip():
                continue
            d = json.loads(line)
            if str(d.get("model", "")).startswith(prefix) and now - d.get("ts", 0) < window_s:
                recent.append((d.get("rc", 0), d.get("dur_s", 0)))
        if len(recent) >= 3 and all(rc != 0 and dur < 15.0 for rc, dur in recent[-3:]):
            return False
    except Exception:
        pass
    return True

def main():
    g_wk = g_fh = c_wk = c_fh = None
    last_usage = 0.0
    tick = 0
    while True:
        try:
            now = time.time()
            if now - last_usage >= 180:
                g_wk, g_fh, c_wk, c_fh = parse_usage()
                last_usage = now
            if CFG.exists():
                cfg = json.loads(CFG.read_text())
            else:
                cfg = {"model": "gemini-4-neon-high", "max_outer": 14, "max_inner": 16, "timeout_s": 420, "workers": {"w1": 19471, "w2": 19472, "w3": 19473, "local": 19470}, "paused": False}

            g_ok = (g_fh is None or g_fh >= 6) and (g_wk is None or g_wk > 2)
            c_ok = (c_fh is None or c_fh >= 10) and (c_wk is None or c_wk > 3)

            pool = []
            if g_ok:
                pool.extend(["gemini-4-neon-high"] * 4)
            if c_ok:
                pool.extend(["claude-opus-5-5-high"] * 2)

            if pool:
                cfg["model"] = pool[tick % len(pool)]
                cfg["max_outer"] = 20
                cfg["max_inner"] = 20
                cfg["timeout_s"] = 360
                cfg["paused"] = False
            else:
                cfg["paused"] = True
                cfg["max_outer"], cfg["max_inner"] = 0, 0

            CFG.write_text(json.dumps(cfg, indent=2))
            if tick % 10 == 0:
                print(
                    f"[{time.strftime('%H:%M:%S')}] usage gemini(wk={g_wk}%,5h={g_fh}%) agy_claude(wk={c_wk}%,5h={c_fh}%) -> model={cfg['model']} outer={cfg['max_outer']} inner={cfg['max_inner']} paused={cfg['paused']}",
                    flush=True,
                )
            tick += 1
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] pacer err: {e}", flush=True)
        time.sleep(20)

if __name__ == "__main__":
    main()
