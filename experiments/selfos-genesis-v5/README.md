# Genesis V5 — Hardened, Domain-Blind Bare-Metal x86-64 KVM Self-OS

Clean upgrade over V4 that closes three hardware/verification gaps directly at the KVM board boundary (zero domain code in Gen 0):

1. **Hard hardware wake budget (`--max-wakes N` in `board.c`):** Enforced directly on `PORT_INFER` (`0xe3`) across all reboots, fault rollbacks, and post-KEXEC custom kernels (plus `cycles_done++` on Gen 0 fault-recovery wakes). Neither a repeating fault loop nor a runaway KEXEC kernel can ever overspend.
2. **Hardware-validated `PORT_DISK` writes (`board.c`):** Every guest `outl(0xe1, N)` is validated for exact `SLF2_MAGIC`, sequential `seq`, 8B-aligned framing, and IEEE CRC32 *before* `write()`/`fdatasync()`. Corrupt writes are rejected and rolled back without touching disk, so the journal can never be bricked.
3. **Independent black-box external verifier (`verify_v5.py`):** Verifies SLF2 integrity, honest real wake counts, and cold offline KEXEC boot with **NO LLM attached** (`--require-kexec`) so self-declared text replies can never pass as hollow success.
4. **Built-in 64-bit GDT + IDT (`board.c`):** Any `#UD`, `#GP`, `#PF`, or watchdog timeout reports exact faulting `RIP` (`slotN+0x...` or `kernel+0x...`), vector, error code, and `CR2` before rolling back cleanly.

## Build & Verify

```sh
make all        # builds ./board and freestanding ./seed.bin (17 KiB)
make test       # 9 black-box /dev/kvm tests (call, IDT #UD/#PF, KEXEC+heartbeat, PORT_DISK sync, forge, fault-loop wake cap, runaway-kernel wake cap, corrupt-SLF2 rejection)
```

## Run & Verify Offline

```sh
# Phase 1: Pure OS bootstrap (Fable -> Opus -> Neon relay, hard-capped at 60 wakes, zero G1)
./start_relay.sh runs/v5-relay

# Independent black-box verification (zero LLM!)
./verify_v5.py runs/v5-relay/life.slf2 --console runs/v5-relay/console.log --max-wakes 60 --require-kexec

# Phase 2: Attach 500 Hz RoboCasa G1 on PORT_WORLD (0xe5) once verified
WITH_G1=1 ./start_relay.sh runs/v5-relay
```
