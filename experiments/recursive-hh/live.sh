#!/bin/bash
# live.sh LADDER MODELROOT DEPTH ROUND_FROM ROUND_TO [live opts] [train opts]: run the ladder, let every level learn from its own rows, repeat
set -e; cd "$(dirname "$0")"; L=$1 O=$2 N=$3; PY=${PY:-/home/user/venv/bin/python}; D=${DATA:-/tmp/hhdata}/$(basename $L .cfg); KEEP=${KEEP:-3}
for r in $(seq $4 $5); do
  mkdir -p $D/r$r; ./hh $L live -depth $N -o $D/r$r -seed $((1000+r)) $6 | head -1
  for d in $(seq 0 $((N-1))); do
    f="$D/l$d.bin"; for q in $(seq $((r-KEEP+1)) $r); do [ -f $D/r$q/l$d.bin ] && f="$f $D/r$q/l$d.bin"; done
    ( OMP_NUM_THREADS=1 $PY -W ignore train.py $f -o $O.new/l$d --init $O/l$d --threads 1 $7 > $D/r$r/train$d.log 2>&1 || echo "level $d training failed" ) &
  done; wait
  for d in $(seq 0 $((N-1))); do rm -rf $O.old/l$d; mkdir -p $O.old; mv $O/l$d $O.old/l$d; mv $O.new/l$d $O/l$d; done
  echo "round $r at ${SECONDS}s"; ./hh $L push -depth $N $P | grep -v 'wrong shape'
done
