#!/usr/bin/env bash
# Launch Genesis V5 (Hardened Domain-Blind Self-OS + 3-Mind Fable->Opus->Neon Relay)
#   - Hard hardware wake cap (--max-wakes) enforced in board.c across rollbacks & KEXEC!
#   - Hardware-validated PORT_DISK SLF2 framing/seq/CRC32 (journal cannot be bricked)!
#   - Phase 1 (WITH_G1=0): Clean OS bootstrap (self + embody + hh + KEXEC).
#   - Phase 2 (WITH_G1=1): Attach 500 Hz RoboCasa G1 on PORT_WORLD (0xe5).
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "$0")" && pwd)"
RUN_DIR="${1:-$ROOT/runs/v5-relay}"
CYCLES="${CYCLES:-60}"
MAX_WAKES="${MAX_WAKES:-$CYCLES}"
WITH_G1="${WITH_G1:-0}"
INFER_CMD="${GENESIS_INFER_CMD:-$ROOT/mind_relay.py}"
VENV_PY="$HOME/embody/bench/robocasa/.venv/bin/python"

mkdir -p "$RUN_DIR"
SOCK="$RUN_DIR/world.sock"
LOG="$RUN_DIR/life.slf2"
CONSOLE_LOG="$RUN_DIR/console.log"
BRIDGE_LOG="$RUN_DIR/bridge.log"

cd "$ROOT"

BOARD_ARGS=(--infer-cmd "$INFER_CMD" --cycles "$CYCLES" --max-wakes "$MAX_WAKES")

if [[ "$WITH_G1" == "1" ]]; then
    rm -f "$SOCK"
    nice -n 10 "$VENV_PY" -B "$ROOT/bridge_rc365.py" \
        --sock "$SOCK" --isolated-g1 --layout 11 --style 11 --seed 42 --task OpenDrawer \
        >"$BRIDGE_LOG" 2>&1 &
    BRIDGE_PID=$!
    cleanup() { kill "$BRIDGE_PID" 2>/dev/null || true; }
    trap cleanup EXIT
    for _ in $(seq 1 300); do
        [[ -S "$SOCK" ]] && break
        kill -0 "$BRIDGE_PID" 2>/dev/null || { echo "[start_relay] bridge exited early" >&2; exit 1; }
        sleep 0.2
    done
    [[ -S "$SOCK" ]] || { echo "[start_relay] timed out waiting for $SOCK" >&2; exit 1; }
    BOARD_ARGS+=(--world-sock "$SOCK")
fi

SCRIPT="$RUN_DIR/boot.cmd"
if [[ ! -s "$LOG" ]]; then
    cat >"$SCRIPT" <<EOF
want self Build bare-metal self EventLog runtime (SLF2 fold, append+CRC32 via PORT_DISK, views, commands, intents, and rich brief projecting live memory so wakes have zero amnesia).
want embody Build bare-metal embody falsifiable bet engine (observe, choose, tick, replay, score [1,1], embody.step at 0% LLM compute vs embody.wake on miss/empty).
want hh Build bare-metal hh hypothesis harness (try->body staging, PORT_WATCHDOG dry-run, replay gate, atomic swap/rollback, in-KVM iteration loop before PORT_INFER).
want kernel Forge & KEXEC-upgrade into native self+embody+hh kernel @ 0x00100000 (dynamic SLF2 replay for L1 slots, PORT_HEARTBEAT first, supports forge+chisel+call+upgrade, rich self brief).
EOF
else
    : >"$SCRIPT"
fi

echo "[start_relay] launching Genesis V5 (infer=$INFER_CMD, cycles=$CYCLES, max_wakes=$MAX_WAKES, with_g1=$WITH_G1) in $RUN_DIR"
GENESIS_RELAY_STATE="$RUN_DIR/relay_turn.txt" exec nice -n 5 "$ROOT/board" \
    "${BOARD_ARGS[@]}" \
    "$ROOT/seed.bin" "$LOG" \
    <"$SCRIPT" >"$CONSOLE_LOG" 2>&1
