# Distributed Multi-Engine RSI Fleet (`kitchen365/tower/fleet`)

Runs the 4-level recursive `kitchen365/tower` across disposable cloud Spot VMs while keeping all LLM credentials local on a single control host.

## Architecture
- `neon_broker.py`: local loopback HTTP broker (`127.0.0.1:9477`) with separate `outer` (`L4`) and `inner` (`L1–L3`) concurrency pools (eliminates nested-wake deadlocks), >80 KB prompt file handoff (avoids Linux `E2BIG`), and 4-engine dispatch:
  - `agy` (`gemini-4-neon-high`, `claude-opus-5-5-high`, etc.)
  - `claudecode:<model>` (`claude -p --model claude-opus-5-6`)
  - `opencode:<provider/model>` (`opencode run --auto --archived -m opencode-go/deepseek-v4.1-flash`)
- `quota_pacer.py`: polls `agy usage` + recent `broker.jsonl` circuit-breaker health and rotates `broker_config.json` live across all healthy token pools with zero broker downtime.
- `tunnel_manager.py` + `me_proxy.py` + `remote_mind.py`: bidirectional SSH tunnels (`-R 9477`, `-L <port>:127.0.0.1:9478`) bridging `./me` RPC calls between cloud kitchens and local minds. No credentials ever leave the host.
- `merge_gen.py`: hourly RSI merger that pulls `L1..L4/events.jsonl` and `fleet_ledger.jsonl` from all workers, prunes zero-win scratch commands, synthesizes conflicting edits into a unified superset, promotes `gen{N+1}`, and publishes atomically via `fleet_g{N+1}` + `active_gen.txt`.
- `setup_vm.sh`, `build_gen0.py`, `build_shards.py`, `worker_runner.py`, `launch_fleet.sh`: Spot VM provisioning and weighted task sharding across all RoboCasa365 kitchen tasks.

## Config
Place your local environment config at `${FLEET_DIR:-/tmp/kitchen_fleet}/fleet_env.json` (kept outside git):
```json
{
  "gcp_account": "you@example.com",
  "gcp_project": "your-project-id",
  "ssh_user": "user",
  "ssh_key": "/path/to/ssh_key",
  "workers": {
    "w1": {"vm": "worker-1", "zone": "us-central1-a", "ip": "1.2.3.4", "jobs": 24, "proxy_port": 19471}
  }
}
```
