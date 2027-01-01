#!/bin/bash
# one.sh SNAP VARIANT.c|rest SEED [robots] [minutes] ; logs kept in logs/NAME_SEED
n=$(basename $2 .c); d=/tmp/l3/w2/v_$n; rm -rf $d; mkdir -p $d/m /tmp/l3/w2/logs; cp -rp $1 $d/home; rm -rf $d/home/l3/* $d/home/*/{WAKE.md,SLEEP}
rm -rf /tmp/l3/w2/log/*; echo "$n 1e+09 -1" > $d/m/first.txt; [ $n != rest ] && cp $2 $d/m/$n.c
sed "s#^level l3.*#level l3 $d/m cooldown 4#" /tmp/gw/rh/ladders/golf_self.cfg > $d/g.cfg
cd /tmp/l3/gw; export OMP_NUM_THREADS=1
for try in 1 2 3; do nice ./hh $d/g.cfg tour -robots ${4:-8} -minutes ${5:-10} -speed 0 -push 0 -seed $3 -box $d/box -home $d/home > $d/out.$3 2>&1; grep -q none: $d/out.$3 && break; done
cat /tmp/l3/w2/log/* > /tmp/l3/w2/logs/${n}_$3 2>/dev/null
echo "$(grep -A9 "^l2:$" $d/out.$3 | grep -m1 drove | cut -c1-30) | $(basename $1) $n seed $3 $(grep -E 'none:' $d/out.$3 | cut -c6-)" | tee -a /tmp/l3/w2/results.txt
