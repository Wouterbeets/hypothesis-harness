"""Append-only JSONL history store backing `self.py`."""
from __future__ import annotations

import json
import shutil
import time
from collections import deque
from pathlib import Path
from typing import Iterable

from .self import Self


class FileHistory:
    """Append-only JSONL log compatible with `self.Self`."""

    def __init__(self, path: str | Path, *, mirror: Path | None = None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()
        self._recent = deque(self, maxlen=200)  # so that a wake need not re-read a long log
        self._out = self.path.open("a", encoding="utf-8")
        self._mirror = mirror.open('a', encoding='utf-8') if mirror else None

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
            line = json.dumps(rec, separators=(",", ":")) + "\n"
            self._out.write(line)
            if self._mirror:
                self._mirror.write(line)
            committed.append(rec)
        self._out.flush()
        if self._mirror:
            self._mirror.flush()
        self._recent.extend(committed)
        return committed

    def close(self) -> None:
        self._out.close()
        if self._mirror:
            self._mirror.close()

    def tail(self, n: int = 20) -> list[dict]:
        return list(self._recent)[-n:] if 0 < n <= self._recent.maxlen else list(self)


def open_self(state_dir: str | Path, by: str = "hh", *, checkpoint: Path | None = None) -> tuple[Self, FileHistory]:
    """Keep replay independent of external writers rotating or compacting the mind's log."""
    events = Path(state_dir) / "events.jsonl"
    if checkpoint and not checkpoint.exists() and events.exists():
        tmp = checkpoint.with_suffix('.tmp')
        shutil.copyfile(events, tmp)
        tmp.replace(checkpoint)
    hist = FileHistory(checkpoint or events, mirror=events if checkpoint else None)
    return Self(hist, by=by), hist
