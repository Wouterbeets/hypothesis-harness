# Genesis V4 — Bare-Metal x86-64 KVM Self-OS Bootstrap Experiment

Minimal, **domain-blind**, zero-compiler bare-metal x86-64 `/dev/kvm` substrate where visiting frontier minds bootstrap native **`self`**, **`embody`**, and **`hh`** directly in raw x86-64 machine code (inside a 32 KiB L1 instruction-cache arena) and KEXEC (`upgrade`) into their own kernel at `0x00100000` — **before** any physical world (Unitree G1 via RoboCasa) is attached on `PORT_WORLD`.

## Design Principles

- **Zero domain code in Gen 0 (`seed.c`):** No G1 structs, no hardcoded fitness functions, no binary promotion schemas, no special-case slot ranges. Gen 0 only boots `/dev/kvm`, replays the CRC32 append-only `SLF2` log (`0x08000000`), syncs with guest `PORT_DISK` appends (`sync_journal_tail`), and exposes `chisel`, `forge`, `call`, `upgrade`, `want`/`close`/`hear`/`metis`.
- **Exact-RIP hardware rollback (`board.c`):** Installs a built-in 64-bit GDT (`0x4400`) and 32-vector IDT (`0x4000`) on every vCPU reset so any `#UD`, `#GP`, `#PF`, or watchdog timeout in a chiseled slot or KEXEC kernel reports the exact faulting `RIP` (`slotN+0x...` or `kernel+0x...`), exception vector, error code, and `CR2` before rolling back automatically.
- **Direct millisecond testing (`call <slot> [arg]`):** Invokes any L1 slot under `PORT_WATCHDOG` + `rdtsc` (`uint64_t fn(uint64_t rdi_arg, char *rsi_out, uint32_t edx_cap)`) and logs `ret`, `cyc`, and up to 256 B ASCII output straight into `SLF2`.
- **3-mind alternating relay (`mind_relay.py`):** Round-robins wakes across **Claude Fable (`claude-fable-5-2`) → Claude Opus (`claude-opus-5-6`) → Gemini Neon (`gemini-4-neon-high`)** over stdin (no `E2BIG`, zero host tools) sharing one `SLF2` history.
- **Two-phase world injection (`start_relay.sh`):**
  - **Phase 1 (`WITH_G1=0`, default):** Pure OS bootstrap (`~58 MB` RAM) until `self` + `embody` + `hh` + KEXEC kernel are live and verified.
  - **Phase 2 (`WITH_G1=1`):** Attaches `bridge_rc365.py` (500 Hz RoboCasa Unitree G1) on `PORT_WORLD` (`0xe5`, `WORLD_MMIO @ 0x02000000`).

## Build & Verify

Requires Linux x86-64 with `/dev/kvm`, `cc`/`ld`/`objcopy`, and Python 3.10+.

```sh
make all        # builds ./board and freestanding ./seed.bin (17 KiB)
make test       # 6 black-box /dev/kvm tests (call, #UD/#PF exact-RIP IDT rollback, KEXEC + heartbeat, guest PORT_DISK sync, forge)
```

## Run

```sh
# Phase 1: Clean OS bootstrap (Fable -> Opus -> Neon relay, no G1)
./start_relay.sh runs/v4-relay

# Watch live play-by-play (read-only SLF2 viewer)
./pbp.py runs/v4-relay/life.slf2

# Phase 2: Attach RoboCasa G1 once self + embody + hh + KEXEC are up
WITH_G1=1 ./start_relay.sh runs/v4-relay
```
