#!/bin/bash
# stack.sh NOTE JOBS Task:seed Task:seed ... : the whole stack, one kitchen per harness process. The minds must be reading the letters (mail.py).
cd "$(dirname "$0")/../../recursive-hh"; export PYTHONHASHSEED=0 HH_NOTE=$1 OMP_NUM_THREADS=1; J=$2; shift 2
printf '%s\n' "$@" | xargs -P $J -I{} env HH_KITCHEN={} timeout ${LIMIT:-2400} ./hh ${LADDER:-ladders/stack.cfg} push -depth 1 -j 0 -n 1 -noise 0 -secs 400 with solo ${SOLO:-1} quick 1 > /dev/null 2>/tmp/stack-$HH_NOTE.err
[ -n "$KEEP" ] || touch ${HH_MAIL:-/tmp/hhmail}/stop          # tells the minds that no more letters come
