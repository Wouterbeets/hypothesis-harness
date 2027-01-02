#!/usr/bin/env python3
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 9478

def call_me(box_path, cmd, args, text, up):
    box = Path(box_path)
    last = box / "waiting"
    if cmd == "again":
        if not last.exists():
            return "nothing is on its way"
        r = Path(last.read_text())
    else:
        if not box.exists():
            return "this mind is asleep: its scratch is gone"
        n = time.time_ns()
        f = box / f"ask-{n}.json"
        r = box / f"reply-{n}.json"
        last.write_text(str(r))
        f.with_suffix(".tmp").write_text(json.dumps(dict(cmd=cmd, args=args, text=text, up=bool(up))))
        f.with_suffix(".tmp").rename(f)
    t0 = time.time()
    while True:
        try:
            return r.read_text()
        except FileNotFoundError:
            pass
        if not box.exists():
            return "asleep" if cmd == "sleep" else "the kitchen has closed, this mind is asleep now"
        if time.time() - t0 > 240:
            return "no answer yet: it is still going on, maybe a mind below me is awake and working. `./me again` waits on for the answer"
        time.sleep(0.08)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        pass
    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
            return
        self.send_response(404)
        self.end_headers()
    def do_POST(self):
        if self.path != "/me":
            self.send_response(404)
            self.end_headers()
            return
        n = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(n).decode("utf-8"))
        out = call_me(req["box"], req["cmd"], req.get("args", []), req.get("text", ""), req.get("up", False))
        body = json.dumps({"output": out}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"me_proxy listening on 127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()
