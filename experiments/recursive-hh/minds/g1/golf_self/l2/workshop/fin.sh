#!/bin/bash
# fin.sh NAME SEED RETIRE-lines : whole creature as it would start, l2 from my live home, others from base5
n=$1;s=$2;H=/tmp/l2/r_$n;rm -rf $H /tmp/l2/b_$n;cp -a /tmp/l2/base5 $H;rm -rf $H/l2;mkdir $H/l2;cp /tmp/gw/rh/home/l2/net.c $H/l2/;touch -d '1 hour ago' $H/l2/net.c; printf "$3" > $H/l2/RETIRE; sleep 1.2
cd /tmp/gw/rh; echo "$n $s [$3] $(OMP_NUM_THREADS=1 nice ./hh ladders/golf_self.cfg tour -robots 4 -minutes 10 -speed 0 -push 0 -seed $s -box /tmp/l2/b_$n -home $H 2>&1 | grep -A3 -E 'holes and|^l2:|^l1:' | cut -c1-130)"
