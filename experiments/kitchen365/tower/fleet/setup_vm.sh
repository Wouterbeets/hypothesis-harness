#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
sudo apt-get update -qq
sudo apt-get install -y -qq git curl build-essential libegl1 libgl1 libosmesa6 libglfw3 libglew-dev patchelf rsync unzip python3-dev >/dev/null
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"
R="$HOME/robocasa365"
mkdir -p "$R"
cd "$R"
[ -e venv ] || uv venv -p 3.11 venv
PY="$R/venv/bin/python"
[ -e robosuite ] || git clone -q https://github.com/ARISE-Initiative/robosuite
git -C robosuite checkout -q 5ce6643f3092639d08f7b0f90ed1c6a84f50552c
[ -e robocasa ] || git clone -q https://github.com/robocasa/robocasa
git -C robocasa checkout -q 8471065f52d088a0070d310c0d6ed599d099089e
uv pip install -q -p "$PY" mujoco==3.3.1 numpy==2.2.5 pyyaml imageio imageio-ffmpeg scipy h5py termcolor tqdm numba
uv pip install -q -p "$PY" -e robosuite -e robocasa
uv pip install -q -p "$PY" mujoco==3.3.1 numpy==2.2.5
cd /tmp
"$PY" -m robocasa.scripts.setup_macros
yes | "$PY" -m robocasa.scripts.download_kitchen_assets
"$PY" -c "import robocasa, robosuite, mujoco; from robocasa.utils.dataset_registry import TASK_SET_REGISTRY as T; print('SETUP_OK', mujoco.__version__, 'target50=', len(T['target50']))"
touch "$R/.ready"
