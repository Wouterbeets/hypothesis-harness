#!/bin/bash
# Grow a ladder bottom-up. Every level gets the same treatment; only its depth differs.
# climb.sh LADDER OUTROOT FROM TO ["collect opts"] ["train opts"] ; rows per level from ROWS (space separated)
set -e; set +o pipefail; cd "$(dirname "$0")"; L=$1 O=$2 A=$3 B=$4 C=$5 T=$6; PY=${PY:-/home/user/venv/bin/python}; ROWS=(${ROWS:-400000 400000 100000 20000 5000}); D=${DATA:-/tmp/hhdata}/$(basename $L .cfg); mkdir -p $D
for d in $(seq $A $B); do
  s=$SECONDS; ./hh $L collect -depth $((d+1)) -n ${ROWS[$d]} -o $D/l$d.bin -seed $((100+d)) $C | tail -$((d+2))
  $PY -W ignore train.py $D/l$d.bin -o $O/l$d $T
  [ -z "$NOAUD" ] && ./hh $L audition -depth $((d+1)) -at $d $U | tail -1
  echo "== depth $((d+1)) after $((SECONDS-s))s"; ./hh $L push -depth $((d+1)) $P
done
