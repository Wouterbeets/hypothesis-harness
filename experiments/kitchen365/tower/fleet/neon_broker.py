#!/usr/bin/env python3
import json, os, shutil, subprocess, sys, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(os.environ.get("FLEET_DIR", "/tmp/kitchen_fleet"))
CFG_PATH = ROOT / "broker_config.json"
LOG_PATH = ROOT / "broker.jsonl"
SCRATCH_ROOT = ROOT / "scratch"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 9477

ME_CLIENT = '''#!/usr/bin/env python3
import json, os, sys, urllib.request
box = os.environ["ME_REMOTE_BOX"]
url = os.environ["ME_PROXY_URL"]
a = sys.argv[1:]
cmd, *a = a or ["brief"]
text = sys.stdin.read() if cmd == "make" or (cmd in ("fitness", "hear") and not a) else ""
up = "--up" in a
a = [x for x in a if x != "--up"]
payload = json.dumps({"box": box, "cmd": cmd, "args": a, "text": text, "up": up}).encode("utf-8")
req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
with urllib.request.urlopen(req, timeout=300) as resp:
    print(json.loads(resp.read().decode("utf-8")).get("output", ""))
'''

def load_cfg():
    default = {
        "model": "gemini-4-neon-high",
        "max_outer": 14,
        "max_inner": 16,
        "timeout_s": 540,
        "workers": {"w1": 19471, "w2": 19472, "w3": 19473, "local": 19470},
        "paused": False,
    }
    if CFG_PATH.exists():
        try:
            default.update(json.loads(CFG_PATH.read_text()))
        except Exception:
            pass
    return default

LOCK = threading.Lock()
ACTIVE = {"outer": 0, "inner": 0}
COND = threading.Condition(LOCK)
STATS = {"total": 0, "ok": 0, "err": 0, "by_level": {}}

def log_ev(d):
    with LOCK:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a") as f:
            f.write(json.dumps({**d, "ts": round(time.time(), 2)}) + "\n")

def acquire_slot(pool):
    with COND:
        while True:
            cfg = load_cfg()
            cap = cfg["max_outer"] if pool == "outer" else cfg["max_inner"]
            if not cfg.get("paused") and ACTIVE[pool] < cap:
                ACTIVE[pool] += 1
                return cfg
            COND.wait(timeout=2.0)

def release_slot(pool):
    with COND:
        ACTIVE[pool] = max(0, ACTIVE[pool] - 1)
        COND.notify_all()

def run_wake(req):
    worker = req["worker"]
    remote_box = req["box"]
    level = int(req.get("level", 4))
    kitchen = req.get("kitchen", "?")
    prompt = req["prompt"]
    pool = "outer" if level >= 4 else "inner"
    t_q = time.time()
    cfg = acquire_slot(pool)
    wait_s = round(time.time() - t_q, 1)
    wid = f"{worker}-L{level}-{uuid.uuid4().hex[:8]}"
    sdir = SCRATCH_ROOT / wid
    sdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    rc = 0
    out_tail = ""
    try:
        proxy_port = cfg["workers"].get(worker, 19471)
        me_sh = sdir / "me"
        me_sh.write_text(ME_CLIENT)
        me_sh.chmod(0o755)
        fixed_prompt = prompt.replace(f"{remote_box}/scratch", str(sdir))
        (sdir / "PROMPT.md").write_text(fixed_prompt)
        env = {
            **os.environ,
            "ME_REMOTE_BOX": remote_box,
            "ME_PROXY_URL": f"http://127.0.0.1:{proxy_port}/me",
        }
        model = cfg.get("model", "gemini-4-neon-high")
        timeout_s = int(cfg.get("timeout_s", 540))
        arg_prompt = fixed_prompt if len(fixed_prompt.encode("utf-8")) < 80000 else (
            "Read PROMPT.md in the current directory completely (it is your full wake prompt, including your level, log, commands, scene, and source code) "
            "and follow every instruction in it. Use ./me in this directory to work on your self and call ./me sleep when done."
        )
        if model.startswith("opencode:"):
            oc_model = model.split(":", 1)[1]
            cmd = [
                "opencode", "run", "--auto", "--archived",
                "-m", oc_model,
                arg_prompt,
            ]
        elif model.startswith("claudecode:"):
            cc_model = model.split(":", 1)[1]
            cc_bin = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or "claude"
            cmd = [
                cc_bin, "-p",
                "--model", cc_model,
                "--dangerously-skip-permissions",
                "--disable-slash-commands",
                "--max-turns", "35",
                arg_prompt,
            ]
        else:
            cmd = [
                "agy",
                "--dangerously-skip-permissions",
                "--model", model,
                "--disable-slash-commands",
                "--print-timeout", f"{timeout_s}s",
                "-p", arg_prompt,
            ]
        p = subprocess.run(cmd, cwd=sdir, env=env, capture_output=True, text=True, timeout=timeout_s + 30)
        rc = p.returncode
        out_tail = (p.stdout or p.stderr or "")[-600:]
    except subprocess.TimeoutExpired:
        rc = 124
        out_tail = "timeout"
    except Exception as e:
        rc = 1
        out_tail = f"{type(e).__name__}: {e}"
    finally:
        release_slot(pool)
        shutil.rmtree(sdir, ignore_errors=True)
        dur = round(time.time() - t0, 1)
        with LOCK:
            STATS["total"] += 1
            STATS["ok" if rc == 0 else "err"] += 1
            STATS["by_level"][f"L{level}"] = STATS["by_level"].get(f"L{level}", 0) + 1
        log_ev(dict(id=wid, worker=worker, level=level, kitchen=kitchen, pool=pool, model=model, wait_s=wait_s, dur_s=dur, rc=rc))
    return {"rc": rc, "dur_s": dur, "summary": out_tail}

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        pass
    def do_GET(self):
        if self.path == "/status":
            with LOCK:
                st = {"active": dict(ACTIVE), "stats": dict(STATS), "cfg": load_cfg()}
            body = json.dumps(st, indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()
    def do_POST(self):
        if self.path != "/wake":
            self.send_response(404)
            self.end_headers()
            return
        n = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(n).decode("utf-8"))
        res = run_wake(req)
        body = json.dumps(res).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    if not CFG_PATH.exists():
        CFG_PATH.write_text(json.dumps(load_cfg(), indent=2))
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"neon_broker listening on 127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()
