# The Hypothesis Harness (`hh`)

**What you can do with AI when you give it the psychotechnology of the scientific method — stake, reputation, responsibility, and a body.**

`self.py` + `embody.py` + a `bwrap` world builder.

> **CORE DESIGN PRINCIPLE — OPTIMIZE FOR PATCHABILITY**
>
> Real-world usefulness does not require a magical 100% zero-shot black box on day one. It requires **small, inspectable, contract-checked reflexes that a coding agent (or human) can read, adapt, and surgically patch on the fly in minutes without regressing anything else.**
>
> Keep reflexes short, modular, and decoupled from physics/transport plumbing, with explicit falsifiable contracts (`expect`, `void`, `until`, `hold`) and clean entry/exit hand-offs. A slightly simpler body that can be patched cleanly in 2 minutes on an unseen real-world edge case beats a tangled monolith that scores 1% higher on a fixed benchmark.

Most agent frameworks keep an LLM inside the control loop. It is slow, expensive, and forgets what it learned when the session ends.

The **hypothesis harness** flips that around: fast code acts in the world and **stakes a falsifiable bet** on what should happen next. When the hypothesis holds, the LLM stays asleep at `0%` compute. When reality breaks the bet, `hh` wakes your coding agent (`claude -p`, `codex`, `opencode`, etc.) inside an isolated `bwrap` sandbox with the failure trace, lets it write or compile a sharper reflex, gates the edit, atomically swaps it live, and puts the mind back to sleep.

```sh
hh run world.py -- claude -p
```

> **Proof of ceiling (simulation only):** Using the original 95-line `embody.py` kernel + `bwrap` agent pools, 4 parallel Claude Opus 5.6 instances started from a blank `motor.py` (with prose lesson cards distilled from earlier runs, no legacy code/weights, zero human teleop demos) and cleared **12/12 RoboCasa kitchens (96/96 tasks, 500 Hz Unitree G1, 320×240 mono RGB + 8 waist range rays, 5.8 MB total weights)** — including Kitchen 10 completely unassisted in `6m38s` (`0` falls, `0` mind wakes) and unseen held-out Kitchen 54 (`6/8` cold in `2m58s` on Visit 1; `8/8` in `22m51s` on Visit 2).
> Watch the 2-minute 1080p highlight reel & read the technical writeup: **[embody.beets.cloud/g1](https://embody.beets.cloud/g1)** · **[bench/kitchen60](https://github.com/Wouterbeets/embody/tree/science/bench/kitchen60)**.
>
> This repo contains the harness and a [G1 world adapter](examples/robocasa_g1.py), not the benchmark itself: the adapter needs your own RoboCasa install and the simulation kit it imports. The kitchen runs live at the links above.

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
  └─────────────────────────┘  action  │    expect, within, want}      │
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
├── state/events.jsonl    # Event log visible to the mind, including external notes
└── history/              # Runner checkpoint.jsonl, bodies before swaps, numbered wake packets and output
```

### World-owned checks

A world can put any combination of checks in **its first observation**. A reflex cannot reset them by changing bet IDs or being replaced.

```json
{"score": 0, "hh_contract": {"progress": {"key": "score", "goal": 8, "within": 240}, "reach_m": 0.025}}
```

- `progress` watches a numeric state path on every observation, independently of local bets. After `within` observations without a new high it raises `stalled`, repeating each window until progress. Counts observations, not seconds. Emit the final goal observation before ending the world. Once reached, no more actions or wakes are requested.
- `reach_m` checks world-frame `arm_to` actions (`pos` in metres, `side` defaults to `r`) against `hands.<side>.ee_world`. A tagged move needs `nav.status == "ok:<tag>"` and measured distance within tolerance. A false acknowledgement, `unreached:<tag>`, or missing/out-of-tolerance measurement at deadline forces a miss even with `odds`. This check does not infer task success or validate non-Cartesian actions.

For a missed bet, inspect `origin` in the wake packet for the original observation and action, even beyond the recent trace. Delayed wakes preserve the triggering `state` and record `current_state` separately. Resume replays `history/checkpoint.jsonl` independently of compaction of `state/events.jsonl`. On first use with an older run the existing log seeds the checkpoint. Old bodies are retained under `history/bodies/`; archive these files with the run and budget disk accordingly.

### Preconditions: stop the action before it happens

Add `preconditions` to `hh_contract` to separate an acknowledgement from permission to take the next step. For example, a world that reports measured fingertip depth can require this:

```json
{
  "preconditions": [
    {"when": {"act.tag": "fct_start"}, "after": ["fct_hover"], "needs": {"upright": true}},
    {"when": {"state.task": "TurnOnSinkFaucet", "act.op": "arm_by", "act.delta.0": {"min": 0.09}},
     "after": ["fct_in", "fct_slide"], "needs": {"upright": true, "right_tip_depth_m": {"min": 0.01}}}
  ]
}
```

`when` matches `id`, `act`, and `state` using the same predicates as `expect`. Prefer matching the actual command over a name the reflex can change. Every matching rule must pass. `needs` tests the current observation; missing measurements fail. `after` requires one of the listed bet IDs to have just succeeded synchronously for this subject, on **this observation**. An old `me.last`, an async receipt or a miss discounted by `odds` does not qualify. Use `needs` alone for continuous steering: each update is checked anew.

A blocked proposal is never staked or scored. Offer a lower-priority recovery (retry, realign, withdraw) to keep acting. Otherwise the world receives `null` and the wake records `blocked` with the failed rule, retaining a simultaneous miss as the primary reason. An already-open steer that loses permission is forfeited. The same checks apply at promotion and in gate replay. These rules only cover the commands the world identifies; unlisted actions are unaffected.

### What a bet can say

```python
def propose(state, me):  # `me` is optional: last result, last action, open bet, scores
    return {"warm": {"act": "heat", "expect": {"temp": {"min": 19.5}}, "within": 5, "steer": True}}
```

| Field | Meaning |
|---|---|
| `act` | The action. `None` bets on doing nothing. |
| `expect` | State keys and the values that must hold. A number can be a range: `{"min": 19, "max": 21}`, or one side of it. A key can reach inside (`imu.rpy.1`), and a nested value only has to be contained. |
| `within` | How many steps the bet has (default 1). |
| `steer` | Ask `propose` for a fresh `act` on every step while the bet is open. Without it the action is sent once. If `propose` stops offering the bet's id, the bet is missed at once. |
| `async` | Go on betting while this bet is open. For results that arrive later. |
| `hold` | `expect` must hold on every one of the `within` steps, and may already hold now. |
| `odds` | How often the bet should be kept, such as `0.95`. For noisy worlds. |
| `want`, `until`, `void` | Priority, early deadline, and withdrawal without a score. |

Every miss wakes the mind. A bet that states its `odds` wakes it only once its misses are 100,000 to 1 evidence that it is right only half as often as it says. A bet that says `0.9` and stops working wakes the mind after 7 misses. Leave `odds` out where a single miss is costly: the mind then hears of it later.

### Writing Good Reflexes (Lessons from 500 Hz Live Runs)

Field runs on live 500 Hz humanoid manipulation (Unitree G1 in RoboCasa) surfaced four sharp architectural rules for `propose.py` / `body.py`:

1. **Never wrap `embody` in an open-loop `run_plan()` checklist.**
   Indexing through a static step list (`if not last.get("kept"): return {}`) bypasses `embody` completely: every 5–10 cm stance offset, transient `blocked` flag, empty pinch, or single-arm joint limit stalls the plan and wakes the LLM for ~50 s as a 0.02 Hz teleop joystick, bloating `body.py` into a 1,700-line graveyard of one-off scripts. Write **pure state-conditioned policies** (~200–350 lines total) that inspect live `state` on every tick and pick the next corrective action directly (e.g. `walk_to` when far, proportional body-frame `move` nudge when within 30 cm or `blocked`; auto step-in on joint `limit:`; auto re-aim on `empty:`/`slip:`; asymmetric free-hand sweep when one arm hits a shoulder-roll limit during bimanual grasp).
2. **Use `odds` + physical `expect` bounds for bounded self-healing (no manual retry counters).**
   - Put `odds: 0.98` on transient physical sub-steps: 1–3 misses self-heal silently in ~1 s (`0%` LLM compute), and the **4th consecutive miss** automatically crosses `embody`'s SPRT threshold (`4 × log(0.51 / 0.02) ≈ 12.95 > log(1e5)`) and wakes the mind. Omit `odds` on hard safety bets (like fall recovery) so a single failure wakes immediately.
   - **Stake physical consequences, not rubber-stamp completion tags.** A self-healing nudge that only checks `{"nav.status": "ok:nudge"}` will report `kept: true` forever even when wedged against a counter. Stake the actual pose box (`pose.x`/`pose.y`) or grasp band (`hands.gap_m`) so a genuine obstruction fails its bet and wakes the mind.
3. **Keep physics in the fast spinal cord and decisions in the thin reflex body.**
   Reusable continuous control belongs in the high-rate controller (stateful dual arms, zero-sag carry-while-walking, curl-aware FK, joint-limit guards, capped contact squeeze, <1.5 ms onboard visual blob servo). The `hh` reflex layer stays small, readable, and patchable on the fly.
4. **Guard against tautologies and false-positive phase transitions.**
   `embody.Loop.choose()` skips any bet whose `expect` already holds: never emit a bare `stand` right after `walk_to` (`nav.status == "standing"` already holds), avoid raw `[min, max]` yaw ranges across the `±180°` wrap seam, and verify physical invariants (e.g. `hands.gap_m` within object width, not just `phase == "carry"`) before transitioning from grasp to transport.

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
- **Reflex jail:** the `propose.py` the mind writes runs in its own process with no network, no credentials, and `/work` (the live body) read-only. If it crashes, exceeds `--reflex-timeout`, or returns malformed bets, `hh` wakes the mind with the error (`wake: error`).
- **Promotion gate:** a timed-out or nonzero mind exit never publishes partial edits. The gate checks kernel integrity, file types, changes and syntax. It replays recent stakes and requires selectable coverage on recorded successes, then tests the trigger in a fresh worker using the same selection rule as live play. Unless the world goal is met, `None`, `{}`, zero priority and already-true non-hold bets cannot substitute for a repair. A successful exit can receive up to two retries on rejection. These checks establish coverage, not that an action will succeed in the world.

`--trusted-world` runs a trusted simulator directly on the host while requiring `bwrap` for both mind and reflex. Only use this with world code you trust; `--expose-world` makes its directory visible to the mind.

Without `bwrap` (macOS, or `--no-sandbox`) none of these jails exist: the world, the mind, and the code it writes all run with your user's permissions.

---

## CLI Reference

```sh
hh run <world.py> [options] -- <mind_cmd...>
    --dir PATH                 Run directory (default: .hh/<world>)
    --max-steps N              Stop after N world ticks (0 = until world exits)
    --max-wakes N              Cap mind wakes (0 = unlimited)
    --live                     For real-time worlds: the body keeps acting on the newest state while the mind works
    --timeout SEC              Mind timeout for each try within a wake (default: 300)
    --reflex-timeout SEC       Per-call propose(state) timeout (default: 10)
    --no-sandbox               Disable bwrap isolation (for macOS / nested containers)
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

See [`examples/robocasa_g1.py`](examples/robocasa_g1.py) for a full 500 Hz RoboCasa365 / Unitree G1 adapter running inside `hh`'s `bwrap` world jail with a virtualenv, GPU/EGL devices, and tmpfs asset overlays.

---

## Core Pieces

- [`hh/embody.py`](hh/embody.py) — The immutable bet/falsification `Loop` (`expect`, `within`, `want`, `until`, `void`, `hold`, `steer`, `odds`, `async`, scoring on recent outcomes, deterministic log replay). From [wouterbeets/embody](https://github.com/wouterbeets/embody).
- [`hh/self.py`](hh/self.py) — **98 lines.** Append-only event-sourced `Self` (`project`, `evolve`, `hear`, `make`, `want`, `close`, `give`, `learn`). From [wouterbeets/self](https://github.com/wouterbeets/self).
- [`hh/sandbox.py`](hh/sandbox.py) — Composable `BwrapBuilder`, `world_sandbox`, `mind_sandbox`, and `reflex_sandbox`.
- [`hh/reflex.py`](hh/reflex.py) — Runs the mind-written `propose(state)` in its own jailed process.
- [`hh/runner.py`](hh/runner.py) — Harness loop, wake packet writer, and atomic promotion gate.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## License

[Apache 2.0](LICENSE)
