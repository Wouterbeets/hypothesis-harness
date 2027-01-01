cd /tmp/mind0/rh; export OMP_NUM_THREADS=3
HH_G1=assets/g1_legs.xml HH_NOISE=1 HH_BOX=/tmp/w/box/gL ./hh /tmp/w/g1.cfg push -j 0 -secs 325 -n 60 -seed 3000 > /tmp/w/noisylong.log 2>&1
cd /tmp/w; exec /home/user/venv/bin/python ppo3.py --n 4096 --init g_end.pt --K /tmp/w/K2.npy --J 60 --Jcap 65 --std .06 --minstd .04 --ent .001 --lr 1e-4 --hours 3 --out h --seed 23 > h.out 2>&1
