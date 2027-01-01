#!/bin/bash
# c.sh LABEL MINUTES SEEDS: true live competition, home copy /tmp/l0/home plus the files in /tmp/l0/add
cd /tmp/gw/rh; export OMP_NUM_THREADS=1; n=$1; m=$2; shift 2
for s in $*; do rm -rf /tmp/l0/hrun; cp -r /tmp/l0/home /tmp/l0/hrun; cp ${ADD}/* /tmp/l0/hrun/l0/; nice ./hh ladders/golf_self.cfg tour -robots 4 -minutes $m -speed 0 -push 0 -seed $s -minds none -box /tmp/l0/box -home /tmp/l0/hrun > /tmp/l0/hout.txt 2>&1; echo "$n s$s $(grep -m1 points /tmp/l0/hout.txt)" | tee -a /tmp/l0/results.txt; sed -n '/^l0:/,/^l1:/p' /tmp/l0/hout.txt | grep drove; done
