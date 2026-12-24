"""Minimal line-delimited JSON world protocol helper.

Any executable that prints one JSON state dict per line to stdout and reads one
JSON action value per line from stdin is already a valid `hh` world.
Subclassing `World` is optional convenience for Python worlds.
"""
from __future__ import annotations

import json
import sys
from typing import Any


class World:
    """Base class for Python worlds speaking the `hh` / `embody` stdio protocol."""

    def reset(self) -> dict[str, Any]:
        raise NotImplementedError

    def step(self, action: Any) -> dict[str, Any] | None:
        """Apply `action` (or None when no bet fired) and return the next state dict.

        Return None to end the world cleanly.
        """
        raise NotImplementedError

    def run(self) -> int:
        return serve_world(self)


def serve_world(world: World) -> int:
    """Serve a `World` over stdin/stdout line-delimited JSON."""
    state = world.reset()
    if state is None:
        return 0
    try:
        print(json.dumps(state), flush=True)
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            action = json.loads(line)
            state = world.step(action)
            if state is None:
                break
            print(json.dumps(state), flush=True)
    except BrokenPipeError:
        return 0
    return 0
