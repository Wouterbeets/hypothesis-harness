#!/bin/bash
# damage.sh [LADDER] [N]: 3 s into a life, one joint secretly starts doing the opposite of what it is told. Who is still up 12 s later, and how far from its spot?
cd "$(dirname "$0")/.."; L=${1:-ladders/g1.cfg} N=${2:-40}
r(){ ./hh $L push -depth ${DEPTH:-3} -goal 0.7 -j 0 -secs 15 -n $N -hurt $1 -hurtat 3 with quick 1 adapt $2 | grep '^push' | awk '{printf "%7s up %5s m", $6, $(NF-1)}'; }
printf "%-34s %-22s %s\n" "damage at 3 s" "not learning" "learning in the loop"
for h in ${HURTS:-l_hip_pitch=-1 l_hip_roll=-1 l_hip_yaw=-1 l_knee=-1 l_ankle_pitch=-1 l_ankle_roll=-1 waist_yaw=-1 waist_roll=-1 waist_pitch=-1 l_ankle_pitch=-1,r_ankle_pitch=-1 l_hip_roll=-1,r_knee=-1 l_hip_pitch=-1,r_hip_pitch=-1 l_knee=0.3,r_knee=0.3 l_hip_roll=0}; do printf "%-34s %-22s %s\n" $h "$(r $h 0)" "$(r $h 0.1)"; done
