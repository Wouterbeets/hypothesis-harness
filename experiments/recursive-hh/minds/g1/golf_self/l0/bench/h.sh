#!/bin/bash
# h.sh NAME MINUTES SEEDS : whole creature (fresh copy of the frozen home), l0 fixed to NAME
cd /tmp/gw/rh; echo "$1 1e+09 -1" > /tmp/l0/m/l0/first.txt; export OMP_NUM_THREADS=1; n=$1; m=$2; shift 2
for s in $*; do rm -f /tmp/l0/trace/*; rm -rf /tmp/l0/hrun; cp -r /tmp/l0/home /tmp/l0/hrun; nice ./hh /tmp/l0/golf.cfg tour -robots 4 -minutes $m -speed 0 -push 0 -seed $s -minds none -box /tmp/l0/box -home /tmp/l0/hrun > /tmp/l0/hout.txt 2>&1; echo "$n ky=$KY top=$TOPX s$s $(grep -m1 points /tmp/l0/hout.txt)" | tee -a /tmp/l0/results.txt; done
