#!/bin/bash
# sur.sh POLICY.c "DEFS" [N MIN SEED]
b=/tmp/l2/bin_$(echo "$1 $2"|md5sum|cut -c1-8); D=""; for d in $2; do D="$D -D$d"; done
gcc -O3 -march=native -ffast-math -fno-finite-math-only -std=gnu11 -w -I/tmp/l2 -I/tmp/gw/rh/src -I$(ls -d /home/user/venv/lib/python*/site-packages/mujoco)/include -DPOL="\"$1\"" $D -o $b /tmp/l2/surmain.c -lm 2>/tmp/l2/cc.err || { head -3 /tmp/l2/cc.err; exit 1; }; nice $b ${3:-64} ${4:-10} ${5:-1}; rm -f $b
