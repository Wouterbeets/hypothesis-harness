#!/usr/bin/env python3
"""Drifting room thermostat with a mid-run wiring flip.

Steps 0..11: `"heat"` raises temperature by +1, `"cool"` lowers it by -1.
Steps 12..25: wiring polarity inverts (`"heat"` lowers by -1, `"cool"` raises by +1).

A hypothesis harness agent should:
  1. Wake once on step 0 (`empty`), write a reflex staking bets toward temp=20.
  2. Stay asleep (0 wakes) while bets hold until a bet meets the flipped wiring.
  3. Get falsified at step 14 (`miss`): the room sits at target when the wiring
     flips at step 12, so the bet staked at step 13 is the first to test it.
  4. Wake once, invert its reflex, and stay asleep through step 25.
"""
from __future__ import annotations

from hh import World


class ThermostatWorld(World):
    def __init__(self, steps: int = 26, flip_at: int = 12):
        self.temp = 17
        self.target = 20
        self.t = 0
        self.steps = steps
        self.flip_at = flip_at

    def _state(self) -> dict:
        if self.temp < self.target:
            zone = "cold"
        elif self.temp > self.target:
            zone = "hot"
        else:
            zone = "ok"
        return {
            "step": self.t,
            "temp": self.temp,
            "target": self.target,
            "zone": zone,
        }

    def reset(self) -> dict:
        return self._state()

    def step(self, action) -> dict | None:
        polarity = -1 if self.t >= self.flip_at else 1
        # Ambient drift pulls temperature 1 degree away from target every 3 steps
        if self.t % 3 == 0 and self.temp == self.target:
            self.temp -= 1
        elif action == "heat":
            self.temp += polarity
        elif action == "cool":
            self.temp -= polarity
        self.t += 1
        if self.t >= self.steps:
            return None
        return self._state()


if __name__ == "__main__":
    raise SystemExit(ThermostatWorld().run())
