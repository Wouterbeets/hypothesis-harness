#!/bin/bash
# The simple balance body, from nothing: no injected reflex, no mind. The same recipe whatever the number of levels.
# grow_lip.sh LADDER LEVELS ROUNDS MODELS : wander, then rounds of run + learn, then rounds where a change must win an audition
cd "$(dirname "$0")"; export OMP_NUM_THREADS=${OMP_NUM_THREADS:-4}; L=${1:-ladders/lip.cfg}; N=${2:-3}; R=${3:-16}; M=${4:-models/lip}
export KEEP=${KEEP:-2} P="${P:--j 0,3,6,9 -n 100}" U="${U:--j 7 -n 100 -teams 6}"; S=${SEED:-0}; H=${DATA:-/tmp/hhdata}/$(basename $L .cfg); mkdir -p $H; rm -rf $H/* $M/l[0-9]/*
T="--threads 1 -k ${K:-5} --hp 32 --hm 32 --batch 1024 --effort ${EFF:-0.02}"; C="-n 80000 -eps 1500 -secs 6 -sig 0.7 -push 7 -noise 0.7"
NOAUD=1 ROWS="200000 100000 40000 10000" ./climb.sh $L $M 0 $((N-1)) "-sig 1 -vmix 0.7 -secs 6 -push 9" "--steps 800 --seed $S $T"

./live.sh $L $M $N $((S*100+1)) $((S*100+R)) "$C" "--steps 500 --psteps 900 $T"
