#!/bin/bash
set -euo pipefail
FLEET="${FLEET_DIR:-/tmp/kitchen_fleet}"
ENV_JSON="$FLEET/fleet_env.json"
SSH_KEY="$(python3 -c "import json; print(json.load(open('$ENV_JSON'))['ssh_key'])")"
SSH_USER="$(python3 -c "import json; print(json.load(open('$ENV_JSON'))['ssh_user'])")"
GEN="$(cat "$FLEET/master/current_gen.txt" 2>/dev/null || echo 0)"

launch_one() {
  local WID="$1" IP="$2" JOBS="$3"
  scp -i "$SSH_KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -q \
    "$FLEET/shards/${WID}.json" "${SSH_USER}@${IP}:/tmp/shard_${WID}.json"
  ssh -i "$SSH_KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "${SSH_USER}@${IP}" \
    "test -f ~/robocasa365/.ready || { echo NOT_READY_${WID}; exit 1; }
     if [ -f /tmp/worker_${WID}.pid ] && kill -0 \$(cat /tmp/worker_${WID}.pid) 2>/dev/null; then echo ALREADY_RUNNING_${WID}; exit 0; fi
     nohup python3 ~/hh-science/experiments/kitchen365/tower/fleet/worker_runner.py \
       --worker ${WID} --jobs ${JOBS} --tasks-file /tmp/shard_${WID}.json \
       --home /tmp/tower/fleet_g${GEN} --ledger /tmp/tower/fleet_ledger.jsonl \
       --gen ${GEN} --limit 2400 </dev/null >/tmp/worker_${WID}.log 2>&1 &
     echo \$! > /tmp/worker_${WID}.pid
     sleep 1
     echo LAUNCHED_${WID}_PID_\$(cat /tmp/worker_${WID}.pid)_JOBS_${JOBS}"
}

while read -r WID IP JOBS; do
  launch_one "$WID" "$IP" "$JOBS" &
done < <(python3 -c "import json; d=json.load(open('$ENV_JSON'))['workers']; [print(k, v['ip'], v['jobs']) for k,v in d.items()]")
wait
