# Potential Primitives & Open Design Questions

Candidate additions to `hh` distilled from stress-testing the harness against real long-running daemons (site monitors, multi-subject supervisors, hardware/sim bridges). Every item below is deliberately **not implemented yet** — the goal is to keep `hh` small and push domain policy into `world` or `mind` whenever possible.

---

## Candidate Primitives for `hh` Core

### 1. Executable worlds (not only `.py`)
- **Idea:** If `<world>` is executable and not a `.py` file (or has its own shebang), execute it directly inside `world_sandbox` instead of forcing `[python, -u, "/world/<name>"]`.
- **Why:** Many real worlds are shell wrappers around a simulator, a Go/Rust binary, or a language-specific toolchain (e.g. `#!/bin/sh` launching a compiled multi-subject supervisor or a virtualenv script with custom flags).

### 2. Scoped mind mounts (`--mind-ro`, `--mind-rw`) and custom gate (`--gate CMD`)
- **Idea:** Let the operator explicitly grant read-only or writable paths into the mind's `bwrap` jail, and optionally run an operator-supplied gate command before atomic `try/` → `body/` promotion.
- **Why:**
  - *Example (persistent workspace):* A site-operator agent needs to edit a persistent `work/` repository or static media directory during a wake, not only `propose.py`. Without `--mind-rw`, edits outside `/work` (`try/`) are discarded on exit.
  - *Example (domain gate):* A live site agent may need to run a leak/schema check (`gate/check`) or replay test before any body change promotes.

### 3. Daemon safety rails (`--restart-world`, `--cooldown SEC`, `--max-wakes-per-day N`)
- **Idea:**
  - `--restart-world`: restart a crashed world process with exponential backoff (`1s → 30s`) instead of exiting on EOF.
  - `--cooldown SEC`: minimum interval between consecutive wakes for the same reason.
  - `--max-wakes-per-day N`: calendar-day wake cap computed from `state/events.jsonl` timestamps (survives `systemd` restarts).
- **Why:** *Example (flapping sensor / broken endpoint):* A site monitor pulsing every 10 seconds against an upstream outage will fail its health bet on every tick. Without a cooldown and persistent daily cap, a supervisor restart loop can burn through an API budget in minutes.

### 4. Environment scrubbing in `mind_sandbox`
- **Idea:** Strip host terminal/multiplexer session variables (e.g. outer orchestrator or terminal-tab IDs) when spawning minds, even under `--no-sandbox`.
- **Why:** *Example (nested agent sessions):* When `hh` itself runs under a terminal supervisor or agent orchestrator, inherited session environment variables can cause a woken coding agent to accidentally target the operator's active tab or session.

### 5. Non-blocking / async wakes (for real-time control loops)
- **Idea:** Optional mode where the world + current `body/propose.py` keep ticking while the mind edits `try/` asynchronously, hot-swapping `body/` only when the mind exits and passes the gate.
- **Why:** *Example (500 Hz robotics / live server):* Pausing the world loop while a coding agent thinks for 60 seconds works for turn-based sims and polling monitors, but fails for real-time physics or live request handlers where the body must keep executing fallbacks while the mind works.

---

## Explicit Non-Goals (Keep Out of `hh`)

These often show up in production agent runners, but belong **outside `hh`** (in `world` or `mind`) to prevent feature sprawl:

- **Pre-propose enrichment hooks (`sense.py`):** Run sensing/enrichment inside `world` before emitting each JSON state line.
- **Scheduled wakes (`wake_daily`), external wake files (`boot_wake`), or event allowlists:** Have `world` emit an ordinary state field (e.g. `{"daily_check": "2026-12-24"}` or `{"operator_wake": "deploy"}`) that `propose.py` intentionally leaves uncovered (`empty`) or bets against (`miss`).
- **Action rate limits (`per_day`, free-action exemptions):** Enforce action budgets in `world`'s operator safety frame and emit `{"budget_exhausted": true}` when hit, falsifying the reflex's bet naturally.
- **Multi-provider LLM routing / fallback:** Implement provider selection and quota fallback inside the `-- <mind_cmd>` script itself (e.g. `hh run world.py -- ./mind-router.sh`).
- **Custom wire dialects (`{"acts": [...]}` wrappers):** Adapt in a 5-line wrapper around `world` rather than adding protocol flags to `hh`.

---

## Open Design Question: `hh` State Log vs. External `SELF_HOME`

Right now `hh` owns `.hh/<world>/state/events.jsonl` (bets, wakes, promotions) and keeps `body/propose.py` as a file executed in its own jailed reflex worker (`hh/reflex.py`).

For long-running agents that already use a full `self` CLI home (`view/*`, `command/*`, `intent/*` mutated by both the mind and external tools):

1. **Separate logs (simpler, stricter):** `hh` owns its own `state/events.jsonl` and jailed `body/propose.py`; the external `SELF_HOME` is mounted explicitly via `--mind-rw` (and `--world-ro` if needed). Zero concurrent-writer complexity in `hh`.
2. **Unified `events.jsonl`:** `hh` shares and continuously tails `SELF_HOME/events.jsonl` alongside external appenders (requires live tailing, inode-rotation handling, and sequence deduplication).
