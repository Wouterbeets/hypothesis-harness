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

def claudecode_healthy():
    if not LOG_PATH.exists():
        return True
    try:
        recent = []
        now = time.time()
        for line in LOG_PATH.read_text().splitlines()[-80:]:
            if not line.strip():
                continue
            d = json.loads(line)
            if str(d.get("model", "")).startswith("claudecode:") and now - d.get("ts", 0) < 900:
                recent.append(d.get("rc", 0))
        if len(recent) >= 3 and all(r != 0 for r in recent[-3:]):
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
            if now - last_usage >= 300:
                g_wk, g_fh, c_wk, c_fh = parse_usage()
                last_usage = now
            if CFG.exists():
                cfg = json.loads(CFG.read_text())
            else:
                cfg = {"model": "gemini-4-neon-high", "max_outer": 24, "max_inner": 24, "timeout_s": 540, "workers": {"w1": 19471, "w2": 19472, "w3": 19473, "local": 19470}, "paused": False}

            g_ok = (g_fh is None or g_fh >= 12) and (g_wk is None or g_wk > 3)
            c_ok = (c_fh is None or c_fh >= 12) and (c_wk is None or c_wk > 3)
            cc_ok = claudecode_healthy()
            cc = "claudecode:claude-opus-5-6"
            ds = "opencode:opencode-go/deepseek-v4.1-flash"

            pool = []
            if g_ok:
                pool.extend(["gemini-4-neon-high"] * (3 if (g_fh or 100) >= 35 else 1))
            if c_ok:
                pool.extend(["claude-opus-5-5-high"] * (2 if (c_fh or 100) >= 35 else 1))
            if cc_ok:
                pool.extend([cc] * 3)
            pool.append(ds)

            cfg["model"] = pool[tick % len(pool)]
            cfg["max_outer"], cfg["max_inner"], cfg["paused"] = 24, 24, False

            CFG.write_text(json.dumps(cfg, indent=2))
            if tick % 10 == 0:
                print(
                    f"[{time.strftime('%H:%M:%S')}] usage gemini(wk={g_wk}%,5h={g_fh}%) agy_claude(wk={c_wk}%,5h={c_fh}%) cc_ok={cc_ok} -> model={cfg['model']} outer={cfg['max_outer']} inner={cfg['max_inner']}",
                    flush=True,
                )
            tick += 1
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] pacer err: {e}", flush=True)
        time.sleep(15)

if __name__ == "__main__":
    main()
