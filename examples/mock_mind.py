#!/usr/bin/env python3
"""Offline deterministic mind for `examples/thermostat.py` (zero API keys needed).

Demonstrates the exact contract any coding agent (`claude -p`, `codex`, `opencode`)
follows when woken by `hh`:
  1. Read `$HH_WAKE_FILE` (or the prompt on stdin).
  2. Edit `propose.py` inside `$HH_WORK`.
  3. Exit 0 — `hh` gates and atomically promotes the new body.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

NORMAL_REFLEX = '''"""Thermostat reflex (normal polarity)."""


def propose(state: dict) -> dict | None:
    t, target = state["temp"], state["target"]
    if t < target:
        return {"warm": {"act": "heat", "expect": {"temp": t + 1}, "within": 1}}
    if t > target:
        return {"cool": {"act": "cool", "expect": {"temp": t - 1}, "within": 1}}
    return None
'''

INVERTED_REFLEX = '''"""Thermostat reflex (inverted polarity after wiring flip)."""


def propose(state: dict) -> dict | None:
    t, target = state["temp"], state["target"]
    if t < target:
        return {"warm_inv": {"act": "cool", "expect": {"temp": t + 1}, "within": 1}}
    if t > target:
        return {"cool_inv": {"act": "heat", "expect": {"temp": t - 1}, "within": 1}}
    return None
'''


def main() -> int:
    wake = json.loads(Path(os.environ["HH_WAKE_FILE"]).read_text(encoding="utf-8"))
    work = Path(os.environ["HH_WORK"])
    reason = wake["reason"]

    if reason == "empty":
        (work / "propose.py").write_text(NORMAL_REFLEX, encoding="utf-8")
        print("mock_mind: installed normal-polarity reflex")
    elif reason == "miss":
        (work / "propose.py").write_text(INVERTED_REFLEX, encoding="utf-8")
        print("mock_mind: bet falsified -> installed inverted-polarity reflex")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
