#!/bin/bash
# Autonomous surprise-triggered Opus 5.6 mind launcher for Recursive HH
# Invoked automatically by: ./hh LADDER tour -home HOME -mind tools/wake_mind.sh
# Args: $1 = HOME, $2 = LEVEL (e.g. l0, l1, l2, l3)
set -euo pipefail

HOME_DIR="$(realpath "$1")"
LEVEL="$2"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LEVEL_DIR="$HOME_DIR/$LEVEL"
LOCK="$LEVEL_DIR/.mind.lock"
LOG_DIR="$HOME_DIR/_mind_logs"
mkdir -p "$LOG_DIR"

# Prevent overlapping wakes for the same level
exec 9>"$LOCK"
flock -n 9 || exit 0

TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_JSON="$LOG_DIR/${TS}_${LEVEL}.json"
CLAUDE_BIN="${CLAUDE_BIN:-$(command -v claude)}"

# Sync isolated Claude config dir per level so concurrent levels never clobber ~/.claude
CFG_DIR="$HOME_DIR/_claude_cfg/$LEVEL"
mkdir -p "$CFG_DIR"
if [ -f "$HOME/.claude/.credentials.json" ]; then
  cp -u "$HOME/.claude/.credentials.json" "$CFG_DIR/.credentials.json"
  chmod 600 "$CFG_DIR/.credentials.json"
fi
if [ -f "$HOME/.claude.json" ] && [ ! -f "$CFG_DIR/.claude.json" ]; then
  cp "$HOME/.claude.json" "$CFG_DIR/.claude.json"
  chmod 600 "$CFG_DIR/.claude.json"
fi

unset CLAUDE_CODE_USE_BEDROCK ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN
export CLAUDE_CONFIG_DIR="$CFG_DIR"
export DISABLE_UPDATES=1
export DISABLE_INSTALLATION_CHECKS=1
export SELF_RECALL_SKIP=1

BRIEF="$(sed "s|HOME|$HOME_DIR|g; s|LEVEL|$LEVEL|g" "$ROOT/minds/clean_brief.md")"
WAKE_TXT="$(cat "$LEVEL_DIR/WAKE.md" 2>/dev/null || echo '(no WAKE.md)')"
LOG_TXT="$(tail -n 80 "$LEVEL_DIR/LOG.md" 2>/dev/null || echo '(empty LOG.md)')"

PROMPT="$BRIEF

---
## Current WAKE.md ($LEVEL_DIR/WAKE.md)
$WAKE_TXT

---
## Recent LOG.md ($LEVEL_DIR/LOG.md)
$LOG_TXT

Working directory is $ROOT. Begin by inspecting what broke, designing a clean V-responsive C reflex for $LEVEL, verifying it with tools/eval_level.sh $HOME_DIR $LEVEL /tmp/clean_rsi_${LEVEL}/cand.c, installing the verified reflex into $LEVEL_DIR/, updating $LEVEL_DIR/LOG.md, and writing $LEVEL_DIR/SLEEP."

T0="$(date +%s)"
set +e
(
  cd "$ROOT"
  timeout 420 "$CLAUDE_BIN" -p \
    --model claude-opus-5-6 \
    --max-turns 28 \
    --dangerously-skip-permissions \
    --disable-slash-commands \
    --output-format json \
    "$PROMPT" > "$OUT_JSON" 2>"$OUT_JSON.stderr"
)
RC=$?
set -e
T1="$(date +%s)"
DUR=$((T1 - T0))

# Guarantee the level goes back to sleep (default: wake on next surprise) even on timeout/error
if [ ! -f "$LEVEL_DIR/SLEEP" ]; then
  printf "blamed 1\nworse 0.35\n" > "$LEVEL_DIR/SLEEP"
fi

# Append structured telemetry row to HOME/wakes.jsonl
python3 - "$HOME_DIR/wakes.jsonl" "$TS" "$LEVEL" "$RC" "$DUR" "$OUT_JSON" "$LEVEL_DIR" <<'PY'
import json, sys
from pathlib import Path
out_jsonl, ts, lvl, rc, dur, out_json, lvl_dir = sys.argv[1:]
cost, turns, res_preview = None, None, ""
try:
    data = json.loads(Path(out_json).read_text(encoding="utf-8"))
    cost = data.get("total_cost_usd")
    turns = data.get("num_turns")
    res_preview = str(data.get("result") or "")[:300]
except Exception:
    pass
c_files = sorted(p.name for p in Path(lvl_dir).glob("*.c"))
row = {
    "ts": ts, "level": lvl, "rc": int(rc), "dur_s": int(dur),
    "cost_usd": cost, "turns": turns, "c_files": c_files, "summary": res_preview,
}
with open(out_jsonl, "a", encoding="utf-8") as f:
    f.write(json.dumps(row) + "\n")
PY
