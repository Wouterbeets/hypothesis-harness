#!/bin/bash
# trn.sh tag mins initTag : believers for the walker as it is now
cd /tmp/l1/py; export OMP_NUM_THREADS=1 DD=/tmp/l1/d2; py=/home/user/venv/bin/python
INIT=/tmp/l1/dA_$3.pt SEED=1 nice $py dyn2.py /tmp/l1/dA_$1.pt $2 1 '/tmp/l1/d2/a_*' > /tmp/l1/dA.log 2>&1 &
INIT=/tmp/l1/dB_$3.pt SEED=2 nice $py dyn2.py /tmp/l1/dB_$1.pt $2 1 '/tmp/l1/d2/a_*' > /tmp/l1/dB.log 2>&1
wait
