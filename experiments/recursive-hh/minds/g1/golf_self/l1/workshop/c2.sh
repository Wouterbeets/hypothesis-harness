#!/bin/bash
# c2.sh tag seed min robots mod  ; runs base home with my files changed by shell snippet `mod` (cwd = l1 of the copy)
BASE=${BASE:-/tmp/l1/w2/now}; h=/tmp/l1/w2/h_$1; rm -rf $h; cp -r ${BASE:-/tmp/l1/w2/base} $h; rm -f $h/l?/ticks.tsv $h/l?/SLEEP*; (cd $h/l1; eval "$5")
cd /tmp/gw/rh; rm -rf /tmp/l1/w2/box_$1; OMP_NUM_THREADS=1 nice ./hh ${CFG:-ladders/golf_self.cfg} tour -robots $4 -minutes $3 -speed 0 -push 0 -seed $2 -box /tmp/l1/w2/box_$1 -home $h > /tmp/l1/w2/out_$1 2>&1
echo "[$1 $2] $(grep ^none /tmp/l1/w2/out_$1)"; sed -n '/^l1:$/,/^l2:$/p' /tmp/l1/w2/out_$1 | grep drove | cut -c1-150
