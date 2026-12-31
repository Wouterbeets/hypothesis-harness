#!/bin/bash
# launch.sh [setup|body|smolvla|all] : RoboCasa365 on a fresh Linux machine, from nothing to a score. Needs git, uv, and about 45 GB of disk.
#   setup    the official simulator at the commits our scores were made with, its assets, and LeRobot
#   body     the planned body on the 50 target tasks, KITCHENS (default 4-6: never used so far) kitchens per task. CPU only, 3 GB of memory per job (JOBS, default 4)
#   smolvla  the published SmolVLA policy on the 18 single-step tasks, on DEVICE (default cuda), SEEDS (default 0,1,2)
# Status: the body and the pinned commits are what runs on our CPU machine. This script itself and SmolVLA on a GPU have not been run yet.
set -e; H=$(cd "$(dirname "$0")" && pwd); R=${RC:-$HOME/robocasa365}; PY=$R/venv/bin/python; W=${1:-all}
if [ $W = setup ] || { [ $W = all ] && [ ! -e $R/.ready ]; }; then
  mkdir -p $R; cd $R; [ -e venv ] || uv venv -p 3.11 venv
  [ -e robosuite ] || git clone https://github.com/ARISE-Initiative/robosuite; git -C robosuite checkout -q 5ce6643f3092639d08f7b0f90ed1c6a84f50552c
  [ -e robocasa ] || git clone https://github.com/robocasa/robocasa; git -C robocasa checkout -q 8471065f52d088a0070d310c0d6ed599d099089e
  uv pip install -p $PY "lerobot[smolvla]==0.6.1" mujoco==3.3.1 numpy==2.2.5 pyyaml imageio imageio-ffmpeg "huggingface_hub[cli]"
  uv pip install -p $PY -e robosuite -e robocasa; uv pip install -p $PY mujoco==3.3.1 numpy==2.2.5
  $PY -m robocasa.scripts.setup_macros; yes | $PY -m robocasa.scripts.download_kitchen_assets; touch $R/.ready
fi
cd $H
if [ $W = body ] || [ $W = all ]; then N=${NOTE:-body-$(date +%m%d-%H%M)}; $PY run.py --tasks target50 --sweep --seeds ${KITCHENS:-4-6} --jobs ${JOBS:-4} --limit 1200 --note $N; $PY tally.py $N; fi
if [ $W = smolvla ] || [ $W = all ]; then
  export SMOLVLA=$R/smolvla DEVICE=${DEVICE:-cuda}; [ -e $SMOLVLA/model.safetensors ] || $R/venv/bin/hf download lerobot/smolvla_robocasa --revision f7af588d11e30b0069f200792fb285904b74c80b --local-dir $SMOLVLA
  $PY baselines/smolvla.py --contestant smolvla --seeds ${SEEDS:-0,1,2}
fi
