#!/usr/bin/env python3
import json, os, sys, urllib.request
from pathlib import Path

def main():
    prompt = sys.stdin.read()
    worker = os.environ.get("HH_WORKER", "w1")
    box = os.environ.get("HH_BOX", str(Path.cwd().parent))
    level = int(os.environ.get("HH_LEVEL", "4"))
    kitchen = os.environ.get("HH_KITCHEN", "unknown")
    broker = os.environ.get("HH_BROKER_URL", "http://127.0.0.1:9477/wake")
    payload = json.dumps({
        "worker": worker,
        "box": box,
        "level": level,
        "kitchen": kitchen,
        "prompt": prompt,
    }).encode("utf-8")
    req = urllib.request.Request(broker, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=1800) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    print(data.get("summary", ""), flush=True)
    if data.get("rc", 0) != 0:
        sys.exit(data["rc"])

if __name__ == "__main__":
    main()
