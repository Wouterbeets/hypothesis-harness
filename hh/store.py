"""Append-only JSONL history store backing `self.py`."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Iterable

from .self import Self


class FileHistory:
    """Append-only JSONL log compatible with `self.Self`."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()

    def __iter__(self):
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield json.loads(line)

    def append(self, events: Iterable[dict]) -> list[dict]:
        committed: list[dict] = []
        now = time.time()
        with self.path.open("a", encoding="utf-8") as fh:
            for ev in events:
                rec = {**ev, "at": round(now, 6)}
                fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
                committed.append(rec)
            fh.flush()
        return committed

    def tail(self, n: int = 20) -> list[dict]:
        items = list(self)
        return items[-n:] if n > 0 else items


def open_self(state_dir: str | Path, by: str = "hh") -> tuple[Self, FileHistory]:
    """Open or initialize a persistent `Self` instance in `state_dir/events.jsonl`."""
    hist = FileHistory(Path(state_dir) / "events.jsonl")
    return Self(hist, by=by), hist
