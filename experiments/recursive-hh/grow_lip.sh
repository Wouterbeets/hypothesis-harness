#!/bin/bash
# The simple balance body, from nothing: no injected reflex, no mind. LEVELS and ROUNDS as for the G1.
cd "$(dirname "$0")"; export OMP_NUM_THREADS=${OMP_NUM_THREADS:-4}; L=${1:-ladders/lip.cfg}; TOP=${2:-3}; R=${3:-6}; M=${4:-models/lip}
T="-k 5 --hp 48 --hm 48 --batch 2048 --effort 0.05"; H=${DATA:-/tmp/hhdata}/$(basename $L .cfg); export P="${P:--j 0,3,6,9 -n 100}" U="${U:--j 9 -n 200}"; mkdir -p $H; rm -rf $H/* $M/l[0-9]/*
ROWS="300000 200000 60000 10000" U="$U -teams 0" ./climb.sh $L $M 0 $TOP "-sig 1 -vmix 0.7 -secs 6 -push 9" "--steps 1200 $T"
[ $R -gt 0 ] && ./live.sh $L $M $((TOP+1)) 1 $R "-n 100000 -eps 3000 -secs 8 -sig 0.5 -push 9" "--steps 800 --psteps 500 $T"
