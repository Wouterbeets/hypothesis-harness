#!/usr/bin/env python3
import json, os, signal, subprocess, sys, time
from pathlib import Path

FLEET_DIR = Path(os.environ.get("FLEET_DIR", "/tmp/kitchen_fleet"))
ENV_CFG = json.loads((FLEET_DIR / "fleet_env.json").read_text()) if (FLEET_DIR / "fleet_env.json").exists() else {}
GCLOUD = ["gcloud", "--quiet"]
if ENV_CFG.get("gcp_account"):
    GCLOUD += ["--account", ENV_CFG["gcp_account"]]
if ENV_CFG.get("gcp_project"):
    GCLOUD += ["--project", ENV_CFG["gcp_project"]]
SSH_KEY = ENV_CFG.get("ssh_key", os.path.expanduser("~/.ssh/google_compute_engine"))
SSH_USER = ENV_CFG.get("ssh_user", os.environ.get("USER", "user"))
WORKERS = [
    (wid, w["vm"], w["zone"], int(w["proxy_port"]))
    for wid, w in ENV_CFG.get("workers", {}).items()
]

def get_ips():
    p = subprocess.run(
        GCLOUD + ["compute", "instances", "list", "--format=json"],
        capture_output=True, text=True, check=True,
    )
    ips = {}
    for inst in json.loads(p.stdout):
        name = inst["name"]
        if inst.get("status") == "RUNNING":
            for nic in inst.get("networkInterfaces", []):
                for ac in nic.get("accessConfigs", []):
                    if ac.get("natIP"):
                        ips[name] = ac["natIP"]
    return ips

def main():
    stop = [False]
    def on_sig(s, f):
        stop[0] = True
    signal.signal(signal.SIGTERM, on_sig)
    signal.signal(signal.SIGINT, on_sig)

    procs = {}
    ips = get_ips()
    print("Resolved Spot VM IPs:", ips, flush=True)

    while not stop[0]:
        for wid, vm, zone, lport in WORKERS:
            p = procs.get(wid)
            if p is None or p.poll() is not None:
                ip = ips.get(vm)
                if not ip:
                    ips = get_ips()
                    ip = ips.get(vm)
                if not ip:
                    continue
                cmd = [
                    "ssh", "-i", SSH_KEY,
                    "-o", "StrictHostKeyChecking=no",
                    "-o", "UserKnownHostsFile=/dev/null",
                    "-o", "ServerAliveInterval=15",
                    "-o", "ServerAliveCountMax=3",
                    "-o", "ExitOnForwardFailure=yes",
                    "-o", "ConnectTimeout=10",
                    "-N",
                    "-R", "127.0.0.1:9477:127.0.0.1:9477",
                    "-L", f"127.0.0.1:{lport}:127.0.0.1:9478",
                    f"{SSH_USER}@{ip}",
                ]
                procs[wid] = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                print(f"[tunnel] started {wid} ({vm} {ip}) -R 9477 -L {lport}->9478", flush=True)
        time.sleep(5)

    for p in procs.values():
        if p and p.poll() is None:
            p.terminate()

if __name__ == "__main__":
    main()
