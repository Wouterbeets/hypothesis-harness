#!/bin/bash
# h.sh LABEL "files" "retire names" MINUTES SEEDS
cd /tmp/gw/rh; export OMP_NUM_THREADS=1; n=$1; files=$2; ret=$3; m=$4; shift 4
for s in $*; do B=/tmp/l0/w2/run.$n; rm -rf $B; cp -r /tmp/l0/w2/home0 $B; rm -f $B/l0/*.mind $B/l0/*.c $B/l0/RETIRE; for f in $files; do cp $f $B/l0/; done; for r in $ret; do echo $r >> $B/l0/RETIRE; done
for g in $B/l0/*.c $B/l0/*.mind; do [ -e "$g" ] && touch -d "1 hour ago" "$g"; done
nice ./hh ladders/golf_self.cfg tour -robots 4 -minutes $m -speed 0 -push 0 -seed $s -minds none -box /tmp/l0/w2/box.$n -home $B > /tmp/l0/w2/out.$n.txt 2>&1
echo "$n s$s $(grep -m1 points /tmp/l0/w2/out.$n.txt)" | tee -a /tmp/l0/w2/results.txt; sed -n '/^l0:/,/^l1:/p' /tmp/l0/w2/out.$n.txt | grep drove; cat $B/l0/*.error 2>/dev/null; done
