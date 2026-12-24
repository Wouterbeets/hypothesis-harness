"""Append-only JSONL history store backing `self.py`."""
from __future__ import annotations

import json
import time
from collections import deque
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
        self._recent = deque(self, maxlen=200)  # so that a wake need not re-read a long log
        self._out = self.path.open("a", encoding="utf-8")

    def __iter__(self):
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield json.loads(line)

    def append(self, events: Iterable[dict]) -> list[dict]:
        committed: list[dict] = []
        now = time.time()
        for ev in events:
            rec = {**ev, "at": round(now, 6)}
            self._out.write(json.dumps(rec, separators=(",", ":")) + "\n")
            committed.append(rec)
        self._out.flush()
        self._recent.extend(committed)
        return committed

    def close(self) -> None:
        self._out.close()

    def tail(self, n: int = 20) -> list[dict]:
        return list(self._recent)[-n:] if 0 < n <= self._recent.maxlen else list(self)


def open_self(state_dir: str | Path, by: str = "hh") -> tuple[Self, FileHistory]:
    """Open or initialize a persistent `Self` instance in `state_dir/events.jsonl`."""
    hist = FileHistory(Path(state_dir) / "events.jsonl")
    return Self(hist, by=by), hist
