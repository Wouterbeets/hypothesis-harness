#!/usr/bin/env python3
"""Pure-Python inverted cart-pole world for testing `hh run examples/pendulum.py -- claude -p`.

No MuJoCo or NumPy required. Action is a float force in [-10.0, 10.0] (or "left"/"right").
State exposes quantized stability buckets (`upright`, `zone`, `step`) alongside raw kinematics.
"""
from __future__ import annotations

import math

from hh import World


class CartPoleWorld(World):
    def __init__(self, max_steps: int = 200):
        self.x = 0.0
        self.xd = 0.0
        self.theta = 0.08  # slight initial lean (rad)
        self.thetad = 0.0
        self.t = 0
        self.max_steps = max_steps

    def _state(self) -> dict:
        upright = abs(self.theta) < 0.25 and abs(self.x) < 2.4
        return {
            "step": self.t,
            "upright": upright,
            "x": round(self.x, 4),
            "xd": round(self.xd, 4),
            "theta": round(self.theta, 4),
            "thetad": round(self.thetad, 4),
        }

    def reset(self) -> dict:
        return self._state()

    def step(self, action) -> dict | None:
        if action == "left":
            force = -10.0
        elif action == "right":
            force = 10.0
        elif isinstance(action, (int, float)):
            force = max(-10.0, min(10.0, float(action)))
        else:
            force = 0.0

        g, mc, mp, length, dt = 9.8, 1.0, 0.1, 0.5, 0.02
        total_m = mc + mp
        cos_t, sin_t = math.cos(self.theta), math.sin(self.theta)
        temp = (force + mp * length * self.thetad * self.thetad * sin_t) / total_m
        theta_acc = (g * sin_t - cos_t * temp) / (length * (4.0 / 3.0 - mp * cos_t * cos_t / total_m))
        x_acc = temp - mp * length * theta_acc * cos_t / total_m

        self.x += dt * self.xd
        self.xd += dt * x_acc
        self.theta += dt * self.thetad
        self.thetad += dt * theta_acc
        self.t += 1

        # Reset episode if pole falls, so the agent can keep learning online
        if abs(self.theta) > 0.6 or abs(self.x) > 3.0:
            self.x, self.xd, self.theta, self.thetad = 0.0, 0.0, 0.08, 0.0
        if self.t >= self.max_steps:
            return None
        return self._state()


if __name__ == "__main__":
    raise SystemExit(CartPoleWorld().run())
