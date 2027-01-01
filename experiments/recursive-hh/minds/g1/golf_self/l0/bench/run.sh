#!/bin/bash
# run.sh NAME MINUTES SEED
cd /tmp/gw/rh; echo "$1 1e+09 -1" > /tmp/l0/m/l0/first.txt; rm -f /tmp/l0/trace/*; export OMP_NUM_THREADS=1
nice ./hh ${CFG:-/tmp/l0/t.cfg} tour -robots 4 -minutes $2 -speed 0 -push ${PUSH:-0} -seed $3 -minds none -box /tmp/l0/box > /tmp/l0/out.txt 2>&1; grep -m1 points /tmp/l0/out.txt; grep "^l0" /tmp/l0/out.txt|cut -c1-200; grep -i "error\|no reflex\|crash" /tmp/l0/out.txt|head; /home/user/venv/bin/python /tmp/l0/an2.py "$1"
