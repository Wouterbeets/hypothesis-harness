#!/bin/bash
# Fast paired local test for a candidate C reflex at LEVEL across multiple wishes (Golf + Pad + Cruise)
# Usage: tools/eval_level.sh HOME LEVEL CANDIDATE_C_PATH [SEED]
set -euo pipefail
HOME_DIR="$1"
LEVEL="$2"
CAND="$3"
SEED="${4:-2027}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="/tmp/eval_${LEVEL}_$$"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/home" "$TMP/box_golf" "$TMP/box_pad" "$TMP/box_cruise"
cp -a "$HOME_DIR/." "$TMP/home/"
if [ "$CAND" != "BASELINE" ]; then
  cp "$CAND" "$TMP/home/$LEVEL/$(basename "$CAND")"
  # Ensure file mtime is >2s old so home_files loads it immediately on start
  touch -d "10 seconds ago" "$TMP/home/$LEVEL/$(basename "$CAND")"
fi

# Build temporary wish ladders for Pad and Cruise
cat > "$TMP/golf.cfg" <<EOF
body golf
level l0 models/clean_rsi/l0 ratio 5 cooldown 800 adapt 1 live 1 ahead 160 swap 0.25 misstol 2.0 wakeat 0.25
level l1 models/clean_rsi/l1 cooldown 120 live 1 ahead 40 lambda 0.2 swap 0.1 misstol 2.0 wakeat 0.25
level l2 models/clean_rsi/l2 cooldown 20 live 1 ahead 8 lambda 0.2 swap 0.1 misstol 1.8 wakeat 0.25
level l3 models/clean_rsi/l3 cooldown 4 live 1 ahead 4 lambda 0.2 swap 0.1 misstol 1.8 wakeat 0.25
root down 0 1
root aim_d 0 0.5
root holes 50 3.2
root charge 1 4.5
root ball_d 0 0.15
EOF

cat > "$TMP/pad.cfg" <<EOF
body golf
level l0 models/clean_rsi/l0 ratio 5 cooldown 800 adapt 1 live 1 ahead 160 swap 0.25 misstol 2.0 wakeat 0.25
level l1 models/clean_rsi/l1 cooldown 120 live 1 ahead 40 lambda 0.2 swap 0.1 misstol 2.0 wakeat 0.25
level l2 models/clean_rsi/l2 cooldown 20 live 1 ahead 8 lambda 0.2 swap 0.1 misstol 1.8 wakeat 0.25
level l3 models/clean_rsi/l3 cooldown 4 live 1 ahead 4 lambda 0.2 swap 0.1 misstol 1.8 wakeat 0.25
root down 0 1
root pad_d 0 4.0
root charge 1 6.0
root ball_v 0 0.5
EOF

cat > "$TMP/cruise.cfg" <<EOF
body golf
level l0 models/clean_rsi/l0 ratio 5 cooldown 800 adapt 1 live 1 ahead 160 swap 0.25 misstol 2.0 wakeat 0.25
level l1 models/clean_rsi/l1 cooldown 120 live 1 ahead 40 lambda 0.2 swap 0.1 misstol 2.0 wakeat 0.25
level l2 models/clean_rsi/l2 cooldown 20 live 1 ahead 8 lambda 0.2 swap 0.1 misstol 1.8 wakeat 0.25
level l3 models/clean_rsi/l3 cooldown 4 live 1 ahead 4 lambda 0.2 swap 0.1 misstol 1.8 wakeat 0.25
root down 0 1
root vel_x 1.0 3.0
root vel_y 0 1.5
root spin_z 0 1.0
root charge 1 2.0
EOF

cd "$ROOT"
echo "=== [1/3] GOLF (4 robots x 4 min, seed $SEED) ==="
OMP_NUM_THREADS=1 taskset -c 6-7 nice -n 19 ./hh "$TMP/golf.cfg" tour -robots 4 -minutes 4 -speed 0 -push 15 -seed "$SEED" -box "$TMP/box_golf" -home "$TMP/home" -maxwakes 0 2>&1 | grep -E 'none:|asked of|'"$LEVEL"':|drove|REFUSED|could not' || true

# Fresh copy for Pad and Cruise so live.bin doesn't contaminate
rm -rf "$TMP/home2" "$TMP/home3"
cp -a "$TMP/home" "$TMP/home2"
cp -a "$TMP/home" "$TMP/home3"

echo "=== [2/3] DOCK & CHARGE WISH (4 robots x 2 min, seed $SEED) ==="
OMP_NUM_THREADS=1 taskset -c 6-7 nice -n 19 ./hh "$TMP/pad.cfg" tour -robots 4 -minutes 2 -speed 0 -push 0 -seed "$SEED" -box "$TMP/box_pad" -home "$TMP/home2" -maxwakes 0 2>&1 | grep -E 'none:|asked of|'"$LEVEL"':|drove' || true

echo "=== [3/3] CRUISE FORWARD WISH (4 robots x 2 min, seed $SEED) ==="
OMP_NUM_THREADS=1 taskset -c 6-7 nice -n 19 ./hh "$TMP/cruise.cfg" tour -robots 4 -minutes 2 -speed 0 -push 0 -seed "$SEED" -box "$TMP/box_cruise" -home "$TMP/home3" -maxwakes 0 2>&1 | grep -E 'none:|asked of|'"$LEVEL"':|drove' || true

if [ "$CAND" != "BASELINE" ] && [ -f "$TMP/home/$LEVEL/$(basename "$CAND").error" ]; then
  echo "=== COMPILE/LOAD ERROR ==="
  cat "$TMP/home/$LEVEL/$(basename "$CAND").error"
  exit 1
fi
