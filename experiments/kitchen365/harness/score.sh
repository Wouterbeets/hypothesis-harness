#!/bin/bash
# score.sh OUT DEPTH K [with ...] : the C harness in the official environment, one start per kitchen, the 10 one-part tasks, the same kitchens as the sweep (seed 2000 + 100 * place + K)
cd "$(dirname "$0")/../../recursive-hh"; O=$1 D=$2 K=$3; shift 3; export OMP_NUM_THREADS=1 HH_SCORE=$O
for t in ${TASKS:-CloseFridge CloseToasterOvenDoor OpenCabinet OpenDrawer OpenStandMixerHead SlideDishwasherRack TurnOffStove TurnOnElectricKettle TurnOnMicrowave TurnOnSinkFaucet}; do
  i=$(python3 -c "import json;print(2000+100*json.load(open('../kitchen365/target50.json')).index('$t')+$K)")
  echo $t:$i
done | xargs -P ${P:-2} -I{} env HH_KITCHEN={} timeout 400 ./hh ${LADDER:-ladders/kitchen.cfg} push -depth $D -j 0 -n 1 -noise 0 -secs 24 "$@" > /dev/null 2>&1
python3 -c "
import json; r=[json.loads(l) for l in open('$O')]; print(sum(x['success'] for x in r),'of',len(r)); [print(x['task'],x['seed'],x['success'],x['left']) for x in r]"
