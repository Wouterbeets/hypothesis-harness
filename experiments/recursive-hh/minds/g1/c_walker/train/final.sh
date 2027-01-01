cd /tmp/mind0/rh; export OMP_NUM_THREADS=3 HH_G1=assets/g1_legs.xml; L=${L:-ladders/g1_c.cfg}; S=${S:-60606}
run() { echo "## $*"; env ${1% *} ${1#* } ./hh $L push -goal 0.7 -seed $S "${@:2}" 2>&1 | grep "^push\|late [1-9]"; }
run HH_NOISE=0 -depth 3 -j 0,20,30,40,50 -n 200
run HH_NOISE=1 -depth 3 -j 0,20,30,40,50 -n 200
run HH_NOISE=1 -depth 1 -j 0,30,50 -n 100
for h in l_hip_pitch=-1,r_hip_pitch=-1 l_knee=-1,r_knee=-1 l_ankle_pitch=-1,r_hip_yaw=-1,waist_pitch=-1 l_knee=0.5; do run HH_NOISE=0 -depth 3 -j 30 -n 60 -hurtat 3 -hurt $h; run HH_NOISE=1 -depth 3 -j 30 -n 60 -hurtat 3 -hurt $h; done
run HH_NOISE=1 -depth 3 -j 30 -n 60 -hurtat 1.05 -hurt l_hip_pitch=-1,r_hip_pitch=-1
run HH_NOISE=2 -depth 3 -j 0,40 -n 60
run HH_NOISE=0.3 -depth 3 -j 0,40 -n 60
run "HH_PUSH_SECS=0.4 HH_NOISE=1" -depth 3 -j 40 -n 60
