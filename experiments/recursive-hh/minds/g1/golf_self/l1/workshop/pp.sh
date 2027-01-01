#!/bin/bash
# pp.sh tag mins dyn init : one dreamt education; env = settings
cd /tmp/l1/py; export OMP_NUM_THREADS=1 DD=/tmp/l1/d2; exec nice /home/user/venv/bin/python ppo.py /tmp/l1/$1.pt $2 /tmp/l1/dA_$3.pt /tmp/l1/dB_$3.pt $4 '/tmp/l1/d2/a_*' > /tmp/l1/$1.log 2>&1
