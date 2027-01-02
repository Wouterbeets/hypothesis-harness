#!/bin/bash
# run.sh EXP ARMSFILE SEED0 NRUNS [robots] [reflex]   : one life = one arm
e=/tmp/l3/w/$1; mkdir -p $e; cp $2 $e/arms.txt; R=${5:-8}; C=${6:-/tmp/l3/t/lab.c}; cd /tmp/l3/gw; export OMP_NUM_THREADS=1
for ((i=0;i<$4;i++)); do s=$(($3+i)); h=/tmp/l3/w/home_$1; rm -rf $h $e/slot; mkdir -p $e/slot; cp -a /tmp/l3/snap/h0 $h
rm -f $h/l3/* $h/l4/* $h/l5/* 2>/dev/null; cp -p $C $h/l3/lab.c; touch -d '1 minute ago' $h/l3/lab.c; echo rest > $h/l3/RETIRE
L3ARMS=$e/arms.txt L3SLOT=$e/slot L3ROT=$((i*R)) L3TAB=$e/tab_$s timeout 590 nice ./hh ${LAD:-ladders/golf_self.cfg} tour -robots $R -minutes ${MIN:-10} -speed 0 -push 0 -seed $s -box /tmp/l3/w/box_$1 -home $h > $e/out_$s 2>&1
echo "$s $(grep -E 'none:' $e/out_$s | cut -c6-)"; grep -h "REFUSED" /tmp/l3/w/box_$1/log.tsv 2>/dev/null | head -2; done
