#!/bin/bash
# live.sh LADDER MODELROOT DEPTH ROUND_FROM ROUND_TO [live opts] [train opts]: run the ladder, let every level learn from its own rows, repeat
set -e; set +o pipefail; cd "$(dirname "$0")"; L=$1 O=$2 N=$3; PY=${PY:-/home/user/venv/bin/python}; D=${DATA:-/tmp/hhdata}/$(basename $L .cfg); KEEP=${KEEP:-4}
for r in $(seq $4 $5); do
  mkdir -p $D/r$r; ./hh $L live -depth $N -o $D/r$r -seed $((1000+r)) $6 with quick 1 | head -1
  for d in $(seq 0 $((N-1))); do up=; for u in $(seq $((d+1)) $((N-1))); do up="$up $O/l$u"; done; [ -n "$up" ] && up="--up$up"; [ -n "$NOFAR" ] && up=
    f=; [ -f $D/l$d.bin ] && f=$D/l$d.bin; for q in $(seq $((r-KEEP+1)) $r); do [ -f $D/r$q/l$d.bin ] && f="$f $D/r$q/l$d.bin"; done
    ( OMP_NUM_THREADS=1 $PY -W ignore train.py $f -o $O.new/l$d --init $O/l$d $up --threads 1 --seed $r $7 > $D/r$r/train$d.log 2>&1 || echo "level $d training failed" ) &
  done; wait
  for d in $(seq 0 $((N-1))); do mkdir -p $O.old/l$d; cp $O/l$d/* $O.old/l$d/; mv $O.new/l$d/*.rfx $O.new/l$d/skill.txt $O/l$d/; done
  [ -z "$NOAUD" ] && ./hh $L audition -depth $N $U | tee $D/r$r/audition.log | grep incumbent
  # nothing to lose: while the best team still falls early in life, do not hold on to it (WILD=0 turns this off). Injected reflexes keep their place
  [ -z "$NOAUD" ] && [ "${WILD:-1}" != 0 ] && [ -z "$(ls $O/l0 | grep -E 'rule|walker')" ] && awk '/audition l/{v=$7} END{exit !(v<0.4)}' $D/r$r/audition.log && rm -f $O/l*/first.txt $O/l*/champ.rfx && echo "team let go"
  echo "round $r at ${SECONDS}s"; ./hh $L push -depth $N $P | grep -v 'wrong shape' || true
done
