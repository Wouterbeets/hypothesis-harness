# The Hypothesis Harness (`hh`)

**What you can do with AI when you give it the psychotechnology of the scientific method — stake, reputation, responsibility, and a body.**

Three tiny, zero-DSL pieces whose verbatim source is injected into every wakeup prompt so the model knows everything about how it is embodied:

- **`self.py` (98 lines)** — holds **all state** (one append-only event log `state/events.jsonl`; views fold it, commands append to it).
- **`embody.py` (95 lines)** — holds **all bets** (exact-match falsifiable hypotheses, scoring, and replay; identical to [wouterbeets/embody](https://github.com/Wouterbeets/embody)).
- **`hh`** — holds **all world interfaces** (stdio JSONL world protocol, isolated reflex/mind/world execution, promotion gate, and atomic body swap).

> **CORE DESIGN PRINCIPLE — OPTIMIZE FOR PATCHABILITY**
>
> Real-world usefulness does not require a magical 100% zero-shot black box on day one. It requires **small, inspectable, contract-checked reflexes that a coding agent (or human) can read, adapt, and surgically patch on the fly in minutes without regressing anything else.**
>
> Keep the harness free of domain DSLs. Push domain physics, sensing, and invariants into the world or reflex code.

Most agent frameworks keep an LLM inside the control loop. It is slow, expensive, and forgets what it learned when the session ends.

The **hypothesis harness** flips that around: fast code acts in the world and **stakes a falsifiable bet** on what should happen next. When the hypothesis holds, the LLM stays asleep at `0%` compute. When reality breaks the bet, `hh` wakes your coding agent (`claude -p`, `codex`, `opencode`, `agy`, etc.) inside an isolated `bwrap` sandbox with the failure trace and the verbatim `self` + `embody` + `hh` source, lets it write or patch `propose.py`, gates the edit, atomically swaps it live, and puts the mind back to sleep.

```sh
hh run world.py -- claude -p
```

> **Proof of ceiling (simulation only):** Using the 95-line `embody.py` kernel + `bwrap` agent pools, 4 parallel Claude Opus 5.6 instances started from a blank `motor.py` (with prose lesson cards distilled from earlier runs, no legacy code/weights, zero human teleop demos) and cleared **12/12 RoboCasa kitchens (96/96 tasks, 500 Hz Unitree G1, 320×240 mono RGB + 8 waist range rays, 5.8 MB total weights)** — including Kitchen 10 completely unassisted in `6m38s` (`0` falls, `0` mind wakes) and unseen held-out Kitchen 54 (`6/8` cold in `2m58s` on Visit 1; `8/8` in `22m51s` on Visit 2).
> Watch the 2-minute 1080p highlight reel & read the technical writeup: **[embody.beets.cloud/g1](https://embody.beets.cloud/g1)** · **[bench/kitchen60](https://github.com/Wouterbeets/embody/tree/science/bench/kitchen60)**.
>
> This repo contains the harness and a [G1 world adapter](examples/robocasa_g1.py), not the benchmark itself: the adapter needs your own RoboCasa install and the simulation kit it imports.

---

## 10-Second Offline Quickstart

Zero external Python dependencies (Python 3.10+ stdlib; uses Linux `bwrap` automatically when installed, or `--no-sandbox` on macOS).

```sh
git clone https://github.com/Wouterbeets/hypothesis-harness
cd hypothesis-harness

# Run a drifting thermostat whose wiring flips polarity mid-run (offline mock mind):
./bin/hh run examples/thermostat.py -- python3 examples/mock_mind.py

# Inspect the event log and per-hypothesis hit rates:
./bin/hh status
```

What happens during that 1-second run:
1. **Step 0 (`wake: empty`)** — starter `propose.py` returns `{}`. `hh` wakes the mind in a `bwrap` sandbox; it writes a normal-polarity reflex and `hh` promotes `r001`.
2. **Steps 1–13 (0 wakes)** — every bet holds; the mind stays asleep. The wiring flips at step 12, but the room is at target, so nothing tests it yet.
3. **Step 14 (`wake: miss`)** — the first bet staked on the flipped wiring fails: `"heat"` drops the temperature instead of raising it, falsifying the bet. `hh` wakes the mind with the counterexample; it writes an inverted reflex and `hh` promotes `r002`.
4. **Steps 15–25 (0 wakes)** — bets hold again through exit.

Now try it with a real coding agent on the included pure-Python cart-pole world:

```sh
pip install -e .
hh run examples/pendulum.py -- claude -p --permission-mode acceptEdits
```

---

## How It Works

```text
                observation (JSON line)
  ┌─────────────────────────┐          ┌───────────────────────────────┐
  │  world.py (bwrap jail)  │─────────▶│  embody.py (bet loop)         │
  │  --unshare-net default  │◀─────────│  propose(state) -> bet {act,  │
  └─────────────────────────┘  action  │    expect, within, want,      │
                                       │    until, void}               │
                                       └──────────┬──────────┬─────────┘
                                                  │          │
                                    hypothesis    │          │ falsified ("miss")
                                      holds       ▼          │ or uncovered ("empty")
                                         (mind sleeps,       ▼
                                          0% compute)  ┌─────────────────────────────┐
                                                       │  mind (bwrap jail + net)    │
                                                       │  e.g. `claude -p`           │
                                                       │  edits /work/propose.py     │
                                                       └──────────────┬──────────────┘
                                                                      │
                                                    immutable kernel  ▼  syntax + dry-run
                                                       gate -> atomic swap try/ -> body/
```

Every run creates a self-contained directory (`.hh/<world>/` by default):

```text
.hh/<world>/
├── body/                 # Live reflex package (immutable embody.py & self.py + editable propose.py)
├── try/                  # Writable staging copy mounted at /work inside the mind's bwrap jail
├── state/events.jsonl    # Single append-only self log (all state lives here)
└── history/              # Bodies before swaps, numbered wake packets and mind output
```

### What a bet can say

```python
def propose(state: dict) -> dict | None:
    return {"warm": {"act": "heat", "expect": {"temp": state["temp"] + 1}, "within": 1}}
```

| Field | Meaning |
|---|---|
| `act` | Non-null JSON action sent to the world. |
| `expect` | Non-empty dict of state keys and exact values that must hold (`type` and `==` match). |
| `within` | Optional positive int: how many steps the bet has (default `1`). |
| `want` | Optional float in `[0, 1]`: priority weight (default `1`). |
| `until` | Optional dict matched like `expect`: makes the current observation the last chance. |
| `void` | Optional dict matched like `expect`: withdraws the bet unscored. |

Return `None` when the job is complete and no action or wake is needed. Return `{}` (or bets that all already hold) to wake the mind with `empty`. Every missed bet wakes the mind with `miss`.

---

## Writing a World

Any script that prints one JSON state dict per line to stdout and reads one JSON action back on stdin is a valid world. Or subclass `hh.World` in ~15 lines:

```python
from hh import World

class CounterWorld(World):
    def __init__(self):
        self.x = 0

    def reset(self):
        return {"x": self.x, "done": False}

    def step(self, action):
        if action == "inc":
            self.x += 1
        return None if self.x >= 5 else {"x": self.x, "done": False}

if __name__ == "__main__":
    raise SystemExit(CounterWorld().run())
```

Scaffold one immediately:

```sh
hh init my-world
hh run my-world/world.py -- claude -p
```

---

## Bubblewrap (`bwrap`) World Builder

`hh.sandbox` exposes a fluent `BwrapBuilder` so you can compose isolated worlds and coding-agent jails directly from Python:

```python
from hh import BwrapBuilder

argv, pass_fds = (
    BwrapBuilder(hostname="my-world")
    .net(False)                          # --unshare-all without network
    .ro("./world_assets", "/world")      # read-only world files
    .rw("./scratch", "/work")            # writable workspace only
    .memfd_file("/home/agent/cfg", b"{}")# ephemeral in-memory secret/config
    .chdir("/work")
    .build(["python3", "/world/sim.py"])
)
```

By default in `hh run`:
- **World jail:** `--unshare-all` (no network), read-only `/world`, zero access to `$HOME`, `/work`, or `/state`.
- **Mind jail:** `--share-net` (for LLM API calls), writable `/work` (`try/` copy only), read-only `/state` & `/history`, `world.py` hidden by default (pass `--expose-world` to mount it read-only), and access-only Claude OAuth projection via `memfd` (refresh tokens stripped).
- **Reflex jail:** the `propose.py` the mind writes runs in its own process with no network, no credentials, and `/work` (the live body) read-only. If it crashes, exceeds `--reflex-timeout`, or returns invalid bets, `hh` wakes the mind with the error (`wake: error`).
- **Promotion gate:** a timed-out or nonzero mind exit never publishes partial edits. The gate verifies immutable `self.py`/`embody.py`, regular files only, changes, syntax, replay coverage on recent kept stakes, and cold-start dry-run on the trigger state.

`--trusted-world` runs a trusted simulator directly on the host while requiring `bwrap` for both mind and reflex. Without `bwrap` (macOS, or `--no-sandbox`), none of these jails exist.

---

## CLI Reference

```sh
hh run <world.py> [options] -- <mind_cmd...>
    --dir PATH                 Run directory (default: .hh/<world>)
    --max-steps N              Stop after N world ticks (0 = until world exits)
    --max-wakes N              Cap mind wakes (0 = unlimited)
    --live                     For real-time worlds: body keeps acting on newest state while mind works
    --herdr                    Run waking minds interactively inside a live Herdr (`hc`) tab
    --herdr-name PREFIX        Optional Herdr tab name prefix
    --no-replay                Skip historical replay in the promotion gate
    --timeout SEC              Mind timeout for each try within a wake (default: 300)
    --reflex-timeout SEC       Per-call propose(state) timeout (default: 10)
    --no-sandbox               Disable bwrap isolation (for macOS / nested containers)
    --trusted-world            Run world on host while keeping bwrap for mind and reflex
    --world-python PATH        Python interpreter for world.py (supports virtualenvs)
    --world-net                Allow network inside the world bwrap sandbox
    --world-gpu                Bind GPU/EGL devices (/dev/nvidia*, /dev/dri, /sys)
    --world-ro HOST[:GUEST]    Extra read-only bind mount for world sandbox (repeatable)
    --world-overlay HOST[:DST] Read-only dir with ephemeral writable tmpfs overlay
    --world-env KEY=VAL        Extra environment variable for world process (repeatable)
    --expose-world             Mount world directory read-only at /world inside mind jail
    --json                     Print final run summary as JSON on stdout

hh init [dir]                  Scaffold a starter world.py
hh status [run_dir]            Show steps, surprises, revision, and per-hypothesis hit rates
hh log [run_dir] [-n]          Print recent events from state/events.jsonl
```

See [`examples/robocasa_g1.py`](examples/robocasa_g1.py) for a 500 Hz RoboCasa365 / Unitree G1 adapter running inside `hh`'s `bwrap` world jail.

---

## Core Pieces

- [`hh/self.py`](hh/self.py) — **98 lines.** Append-only event-sourced `Self` (all state).
- [`hh/embody.py`](hh/embody.py) — **95 lines.** Exact-match bet/falsification `Loop` (all bets).
- [`hh/world.py`](hh/world.py) — **49 lines.** Line-delimited JSON world protocol helper.
- [`hh/body.py`](hh/body.py) — Starter reflex, log replay, promotion gate, and atomic body swap.
- [`hh/runner.py`](hh/runner.py) — Harness loop connecting world, `embody.Loop`, `self`, and waking minds.
- [`hh/sandbox.py`](hh/sandbox.py) — Composable `BwrapBuilder`, `world_sandbox`, `mind_sandbox`, and `reflex_sandbox`.
- [`hh/reflex.py`](hh/reflex.py) — Runs the mind-written `propose(state)` in its own jailed process.
- [`hh/live.py`](hh/live.py) & [`hh/herdr.py`](hh/herdr.py) — Optional `--live` real-time mode and `--herdr` interactive tab mode (kept out of the wakeup prompt).

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## License

[Apache 2.0](LICENSE)
