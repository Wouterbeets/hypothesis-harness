"""Real-time (`--live`) helpers: drop stale world lines and run wakes off the tick loop."""
from __future__ import annotations

import fcntl
import json
import os
import select
from concurrent.futures import ThreadPoolExecutor
from typing import IO, Any, Callable


def latest_lines(stream: IO[bytes]):
    """Yield the newest unread line per subject; older ones that arrived while busy are dropped."""
    fd, rest, waiting = stream.fileno(), b"", {}
    try:
        fcntl.fcntl(fd, fcntl.F_SETPIPE_SZ, 1 << 20)
    except (AttributeError, OSError):
        pass
    open_ = True
    while open_ or waiting:
        while open_ and select.select([fd], [], [], 0 if waiting else None)[0]:
            chunk = os.read(fd, 1 << 20)
            open_ = bool(chunk)
            *lines, rest = (rest + chunk).split(b"\n") if chunk else (rest, b"")
            for line in lines:
                subject = None if line.lstrip().startswith(b"{") else object()
                if b'"subject"' in line:
                    try:
                        subject = json.loads(line).get("subject")
                    except (ValueError, AttributeError):
                        pass
                if line.strip():
                    waiting[subject] = line
        if waiting:
            yield waiting.pop(next(iter(waiting)))


class Background:
    """Keep the launching thread alive for bwrap `--die-with-parent` across promotions."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hh-live")
        self.turn = None

    @property
    def busy(self) -> bool:
        return self.turn is not None

    def start(self, fn: Callable[[], dict[str, Any]]) -> None:
        def work() -> dict[str, Any]:
            try:
                return fn()
            except Exception as exc:
                return {
                    "ok": False,
                    "msg": f"REJECTED: {type(exc).__name__}: {exc}",
                    "rc": None,
                    "dur_s": 0.0,
                    "err": "",
                }

        self.turn = self.pool.submit(work)

    def take(self, *, wait: bool = False) -> dict[str, Any] | None:
        if self.turn is None or not (wait or self.turn.done()):
            return None
        turn, self.turn = self.turn, None
        return turn.result()

    def close(self) -> None:
        self.pool.shutdown()
        unused = self.take()
        if unused and unused.get("reflex"):
            unused["reflex"].close()
