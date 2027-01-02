#!/bin/bash
# full.sh SNAP SEED0 N ladders... : whole homes, live competition
H=$1; s0=$2; n=$3; shift 3; cd /tmp/l3/gw; export OMP_NUM_THREADS=1
for k in $*; do e=/tmp/l3/w/full_${H}_$k; mkdir -p $e; echo $H > $e/arms.txt; for ((s=s0;s<s0+n;s++)); do [ -s $e/out_$s ] && grep -q none: $e/out_$s && continue
h=/tmp/l3/w/home_full; rm -rf $h; cp -a /tmp/l3/snap/$H $h; L3TAB=$e/tab_$s nice ./hh ladders/golf_wishes/$k.cfg tour -robots 8 -minutes ${MIN:-10} -speed 0 -push 0 -seed $s -box /tmp/l3/w/box_full -home $h > $e/out_$s 2>&1
echo "$H $k $s $(grep none: $e/out_$s | cut -c6-) | $(grep -A3 '^l3:$' $e/out_$s | grep drove | cut -c1-30 | tr '\n' ' ')"; done; done
