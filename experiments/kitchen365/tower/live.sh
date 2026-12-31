#!/bin/sh
# live.sh LIFE LEVELS JOBS Task:seed ...   one life through many kitchens, JOBS bodies at a time. Its log is kept in lives/LIFE
cd "$(dirname "$0")"; L=$1; N=$2; J=$3; shift 3; H=/tmp/tower/$L; mkdir -p $H/out; touch $H/alive
printf '%s\n' "$@" | xargs -P $J -I{} sh -c "HH_NOTE=$L HH_LEVELS=$N HH_KITCHEN={} PYTHONHASHSEED=0 ${PY:-/home/user/rc/venv/bin/python} -W ignore tower.py > $H/out/{}.txt 2>&1"
rm -f $H/alive
