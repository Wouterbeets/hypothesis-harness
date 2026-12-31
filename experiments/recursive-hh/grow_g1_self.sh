#!/bin/bash
# The full G1 from nothing: no stander, no walker, no minds. grow_g1_self.sh LADDER LEVELS ROUNDS MODELS
cd "$(dirname "$0")"; export OMP_NUM_THREADS=${OMP_NUM_THREADS:-4}; L=${1:-ladders/g1_self.cfg}; N=${2:-3}; R=${3:-20}; M=${4:-models/g1_self}
export KEEP=${KEEP:-3} P="${P:--j 0,10,20 -n 40}" U="${U:--j 10 -n 60 -teams 4}"; H=${DATA:-/tmp/hhdata}/$(basename $L .cfg); mkdir -p $H; rm -rf $H/* $M/l[0-9]/*
T="--threads 1 -k 5 --hp 96 --hm 128 --batch 1024 --effort 0.02 --seed ${SEED:-0}"
NOAUD=1 ROWS="200000 60000 15000 4000" ./climb.sh $L $M 0 $((N-1)) "-sig 0.7 -vmix 0.7 -secs 6 -push 10" "--steps 800 $T"
./live.sh $L $M $N $((${SEED:-0}*100+1)) $((${SEED:-0}*100+R)) "-n 80000 -eps 2000 -secs 6 -sig 0.5 -push ${PU:-10} -noise 0.7" "--steps 500 --psteps 700 $T"
