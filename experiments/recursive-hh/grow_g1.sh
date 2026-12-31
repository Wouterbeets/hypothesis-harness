#!/bin/bash
# Grow the G1 ladder from the two injected reflexes. LEVELS and ROUNDS are the only knobs; every level gets the same recipe.
cd "$(dirname "$0")"; export OMP_NUM_THREADS=${OMP_NUM_THREADS:-4}; L=${1:-ladders/g1.cfg}; TOP=${2:-2}; R=${3:-20}; M=${4:-models/g1}
T="-k 5 --hp 96 --hm 128 --batch 1024 --effort 0.1"; PY=${PY:-/home/user/venv/bin/python}; H=${DATA:-/tmp/hhdata}/$(basename $L .cfg)
export P="${P:--j 0,20,30,40 -n 60}" U="${U:--goal 0.7 -j 40 -n 100}" PY; mkdir -p $H $M/l0; rm -rf $H/* $M/l[0-9]/*
cp inject/embody_stand.rule $M/l0/; cp inject/walker/walker.f32 $M/l0/walker.walker
[ -z "$NOMINDS" ] && for l in 1 2; do mkdir -p $M/l$l; for m in 2 3 5; do (echo "onto rest"; cat minds/g1/l$l/m$m.rule) > $M/l$l/m$m.mind; done; done   # what the minds wrote
./hh $L collect -depth 1 -n 300000 -o $H/l0.bin -seed 5 -sig 0.7 -coach 0.8 -goal 1.5 -push 40 -secs 8 | head -1
$PY -W ignore train.py $H/l0.bin -o $M/l0 --steps 1000 $T; ./hh $L audition -depth 1 $U; ./hh $L push -depth 1 $P
ROWS="0 80000 20000 6000 2000" U="$U -teams 0" ./climb.sh $L $M 1 $TOP "-sig 1 -vmix 0.7 -secs 12 -goal 1.5 -push 40" "--steps 800 $T"
./live.sh $L $M $((TOP+1)) 1 $R "-n 80000 -eps 1500 -secs 12 -sig 0.5 -goal 1.5 -push 40" "--steps 700 --psteps 400 $T"
