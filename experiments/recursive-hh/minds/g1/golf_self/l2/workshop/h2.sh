#!/bin/bash
# h2.sh NAME SEED MIN BASE p.c : my filming build, only p.c at l2, films every robot to logs/f_NAME.K
cd /tmp/l2/hs; n=$1 s=$2 m=$3 b=$4; H=/tmp/l2/r_$n; rm -rf $H /tmp/l2/b_$n /tmp/l2/m_$n; cp -a $b $H; mkdir /tmp/l2/m_$n; cp $5 /tmp/l2/m_$n/p.c; rm -f $H/l2/*.c $H/l2/*.mind $H/l2/live.bin $H/l2/RETIRE
sed "s#MDIR#m_$n#" /tmp/l2/tmpl.cfg > /tmp/l2/$n.cfg
sleep 1.2; TR=""; [ -z "$NOFILM" ] && TR="-trace /tmp/l2/logs/f_$n"
echo "$n seed $s: $(OMP_NUM_THREADS=1 L2LOG=${LOGP} nice ./hh /tmp/l2/$n.cfg tour -robots ${R:-4} -minutes $m -speed 0 -push 0 -seed $s -box /tmp/l2/b_$n -home $H $TR 2>&1 | grep -E 'holes and|drove' | sed -E 's/of my ticks. In ([0-9]+) turns of [0-9.]+ s V changed by/\1/; s/on average; its forecasts of that are off by/off/' | grep -vE 'rest drove 100|l0_0')"
