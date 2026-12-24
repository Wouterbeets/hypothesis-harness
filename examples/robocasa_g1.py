#!/usr/bin/env python3
"""Real 500 Hz RoboCasa365 + Unitree G1 (43-DOF) world adapter for `hh`.

Runs inside `hh`'s networkless `bwrap` world jail using a RoboCasa virtualenv:

    hh run examples/robocasa_g1.py \\
      --world-python /path/to/robocasa/.venv/bin/python \\
      --world-gpu \\
      --world-ro /path/to/kit:/kit \\
      --world-ro /path/to/robocasa_world:/opt/sim/robocasa \\
      --world-overlay /path/to/robocasa/repos \\
      --world-env PYTHONPATH=/kit:/opt/sim/robocasa \\
      --world-env MUJOCO_GL=egl \\
      -- claude -p --permission-mode dontAsk --tools Read,Write,Edit,Grep,Glob,Bash \\
         --allowedTools Read,Write,Edit,Grep,Glob,Bash --no-session-persistence

Action schema (sent back from `propose(state)`):
  - None: relax (zero PD gains)
  - {"joints": {"<joint_name>": <rad>, ...}, "kp_scale": 1.0, "kd_scale": 1.0, "ticks": 250}
    Smoothly ramps named 43-DOF Unitree G1 PD targets at 500 Hz for `ticks` physics steps.
  - {"q": [43 floats], "kp": [43 floats], "kd": [43 floats], "ticks": 250}
    Raw 43-DOF PD command at 500 Hz.
"""
from __future__ import annotations

import contextlib
import io
import os
import sys

import numpy as np

from hh import World


class RoboCasaG1HHWorld(World):
    def __init__(self):
        self.task = os.environ.get("HH_RC_TASK", "OpenDrawer")
        self.layout = int(os.environ.get("HH_RC_LAYOUT", "1"))
        self.style = int(os.environ.get("HH_RC_STYLE", "1"))
        self.seed = int(os.environ.get("HH_RC_SEED", "42"))
        self.max_steps = int(os.environ.get("HH_RC_STEPS", "16"))
        self.ticks_per_step = int(os.environ.get("HH_RC_TICKS", "250"))  # 0.5 s @ 500 Hz
        self.render = os.environ.get("HH_RC_RENDER", "0") == "1"
        self.t = 0
        self.valid_ticks = 0
        self.invalid_ticks = 0
        self.hold_ticks = 0
        self.w = None
        self.joint_names: list[str] = []
        self.kp_base: np.ndarray = np.zeros(43, dtype=float)
        self.kd_base: np.ndarray = np.zeros(43, dtype=float)

    def _init_sim(self):
        # Keep noisy library imports off stdout so the JSONL stdio stream stays clean
        with contextlib.redirect_stdout(sys.stderr):
            import sim_env  # provided via --world-ro /kit
            import world as rc_world

            self.w = sim_env.make_sim_world(
                task=self.task,
                seed=self.seed,
                layout_id=self.layout,
                style_id=self.style,
                duration_s=120.0,
                settle_ticks=250,
                render=self.render,
            )
            self.joint_names = list(self.w.mmap["joint_names"])
            self.qpos_adr = np.asarray(self.w.mmap["qpos_adr"], dtype=int)
            self.base_qpos_adr = int(self.w.mmap["base_qpos_adr"])
            self.kp_base = np.asarray(rc_world.MOTOR_KP, dtype=float).copy()
            self.kd_base = np.asarray(rc_world.MOTOR_KD, dtype=float).copy()
            self._rc_world = rc_world

    def _observe(self, include_schema: bool = False) -> dict:
        data = self.w.env.sim.data._data
        b = self.base_qpos_adr
        pelvis_z = float(data.qpos[b + 2])
        qw, qx, qy, qz = [float(v) for v in data.qpos[b + 3 : b + 7]]
        # World-up component of pelvis +Z axis: 1 - 2*(qx^2 + qy^2)
        upright = 1.0 - 2.0 * (qx * qx + qy * qy)
        fallen = pelvis_z < 0.45 or upright < 0.6
        task_done = bool(self.w.env._check_success())
        state = {
            "step": self.t,
            "sim_s": round(self.w.ep_ticks / 500.0, 3),
            "task": self.task,
            "pelvis_z": round(pelvis_z, 4),
            "upright": round(upright, 4),
            "raised": pelvis_z >= 0.25,
            "standing": pelvis_z >= 0.65 and upright >= 0.85,
            "fallen": fallen,
            "task_done": task_done,
            "hold_ticks": self.hold_ticks,
            "invalid_ticks": self.invalid_ticks,
        }
        if include_schema:
            state["n_motors"] = len(self.joint_names)
            state["joint_names"] = self.joint_names
            state["action_schema"] = (
                '{"joints": {"<joint_name>": <rad>}, "kp_scale": 1.0, "kd_scale": 1.0, "ticks": 250}'
            )
        return state

    def reset(self) -> dict:
        self._init_sim()
        return self._observe(include_schema=True)

    def _apply_action(self, action) -> None:
        n = len(self.joint_names)
        data = self.w.env.sim.data._data
        q_cur = np.asarray(data.qpos[self.qpos_adr], dtype=float).copy()
        q_tgt = q_cur.copy()
        kp = np.zeros(n, dtype=float)
        kd = np.zeros(n, dtype=float)
        ticks = self.ticks_per_step

        if isinstance(action, dict):
            ticks = max(10, min(1000, int(action.get("ticks", self.ticks_per_step))))
            kp_scale = float(action.get("kp_scale", 1.0))
            kd_scale = float(action.get("kd_scale", 1.0))
            if "q" in action and len(action["q"]) == n:
                q_tgt = np.asarray(action["q"], dtype=float)
                kp = np.asarray(action.get("kp", self.kp_base * kp_scale), dtype=float)
                kd = np.asarray(action.get("kd", self.kd_base * kd_scale), dtype=float)
            elif "joints" in action and isinstance(action["joints"], dict):
                q_tgt = np.zeros(n, dtype=float)
                kp = self.kp_base * kp_scale
                kd = self.kd_base * kd_scale
                name_to_idx = {nm: i for i, nm in enumerate(self.joint_names)}
                for nm, val in action["joints"].items():
                    if nm in name_to_idx:
                        q_tgt[name_to_idx[nm]] = float(val)

        # Smooth linear ramp from q_cur -> q_tgt over 500 Hz physics ticks
        ramp_ticks = min(ticks, 150)
        zeros = np.zeros(n, dtype=float)
        with contextlib.redirect_stdout(io.StringIO()):
            for i in range(ticks):
                alpha = min(1.0, (i + 1) / float(ramp_ticks))
                q_cmd = q_cur * (1.0 - alpha) + q_tgt * alpha
                self.w.ctrl.set_motor_cmd(q=q_cmd, dq=zeros, kp=kp, kd=kd, tau=zeros)
                self.w.env.step(self.w._zero_act)
                self.w.ep_ticks += 1
                if not np.all(np.isfinite(self.w.env.sim.data._data.qpos)):
                    self.invalid_ticks += 1
                    self.w.reset_floor()
                    break
                self.valid_ticks += 1
                if self.w.env._check_success():
                    self.hold_ticks += 1
                else:
                    self.hold_ticks = 0

    def step(self, action) -> dict | None:
        self._apply_action(action)
        self.t += 1
        if self.t >= self.max_steps:
            return None
        return self._observe(include_schema=False)


if __name__ == "__main__":
    raise SystemExit(RoboCasaG1HHWorld().run())
