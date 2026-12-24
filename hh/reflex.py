"""Run the mind-written `propose(state)` outside the harness process.

The body is untrusted code, so it gets its own `bwrap` jail: no network, no home,
no credentials, and a read-only view of itself. A fresh process per revision also
means helper modules are never stale, and a crash or hang cannot take `hh` down.
"""
from __future__ import annotations

import json
import os
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from .sandbox import reflex_sandbox

PKG_DIR = Path(__file__).resolve().parent


NOTHING_YET = {"last": None, "sent": None, "open": None, "scores": {}}


class ReflexError(Exception):
    """`propose(state)` crashed, hung, or returned something that is not a set of bets."""


def validate_proposals(proposals: Any) -> None:
    if proposals is None:
        return
    if not isinstance(proposals, dict):
        raise ValueError(f"propose(state) must return dict or None, got {type(proposals).__name__}")
    for key, p in proposals.items():
        if not isinstance(p, dict):
            raise ValueError(f"{key}: proposal must be a dict")
        if not isinstance(p.get("expect"), dict) or not p["expect"] or "act" not in p:
            raise ValueError(f"{key}: need `act` and non-empty dict `expect`")
        within = p.get("within", 1)
        want = p.get("want", 1)
        if type(within) is not int or within < 1:
            raise ValueError(f"{key}: invalid within={within!r}")
        if not isinstance(want, (int, float)) or not 0 <= want <= 1:
            raise ValueError(f"{key}: invalid want={want!r}")
        odds = p.get("odds")
        if odds is not None and not (isinstance(odds, float) and 0 < odds < 1):
            raise ValueError(f"{key}: invalid odds={odds!r}")
        for cond in ("until", "void"):
            if p.get(cond) is not None and not isinstance(p[cond], dict):
                raise ValueError(f"{key}: `{cond}` must be a dict")
        for cond in ("expect", "until", "void"):
            for k, v in (p.get(cond) or {}).items():
                if isinstance(v, dict) and v and v.keys() <= {"min", "max"}:
                    if not all(type(x) in (int, float) for x in v.values()):
                        raise ValueError(f"{key}: `{cond}` range for {k!r} needs numbers, got {v!r}")


class Reflex:
    """A long-lived child process answering `propose(state)` for one body directory.

    Starts on first use and restarts after a crash or timeout.
    """

    def __init__(self, body_dir: Path, *, use_bwrap: bool, timeout_s: float, stderr_path: Path | None = None):
        self.body_dir = body_dir
        self.use_bwrap = use_bwrap
        self.timeout_s = timeout_s
        self.stderr_path = stderr_path
        self.me = NOTHING_YET  # what `propose(state, me)` is told about its own past
        self.wants_me = True  # until the body says it does not take `me`
        self._proc: subprocess.Popen | None = None
        self._buf = b""

    def __enter__(self) -> "Reflex":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _start(self) -> subprocess.Popen:
        env = None
        if self.use_bwrap:
            cmd, _ = reflex_sandbox(self.body_dir, PKG_DIR)
        else:
            cmd = [sys.executable, "-u", str(PKG_DIR / "reflex_worker.py"), str(self.body_dir)]
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        stderr = self.stderr_path.open("wb") if self.stderr_path else None
        try:
            return subprocess.Popen(
                cmd,
                cwd=self.body_dir,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=stderr or subprocess.DEVNULL,
                start_new_session=True,  # so a kill also reaches anything the reflex spawned
            )
        finally:
            if stderr:
                stderr.close()

    @staticmethod
    def _kill(proc: subprocess.Popen) -> None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    def retire(self, body_dir: Path) -> None:
        """Close and delete the old body without making the caller wait."""

        def work() -> None:
            self.close()
            shutil.rmtree(body_dir, ignore_errors=True)

        threading.Thread(target=work, daemon=True).start()

    def close(self) -> int | None:
        proc, self._proc, self._buf = self._proc, None, b""
        if proc is None:
            return None
        self._kill(proc)
        rc = proc.wait()
        for stream in (proc.stdin, proc.stdout):
            try:
                stream.close()
            except OSError:
                pass
        return rc

    def _ask(self, data: bytes) -> bytes | None:
        """Send one request and return the reply line, b"" if the process died, None if it took too long."""
        fin, fout = self._proc.stdin.fileno(), self._proc.stdout.fileno()
        deadline = time.monotonic() + self.timeout_s
        while b"\n" not in self._buf:
            left = deadline - time.monotonic()
            readable, writable, _ = select.select([fout], [fin] if data else [], [], max(0.0, left))
            if not readable and not writable:
                return None
            try:
                if writable:
                    data = data[os.write(fin, data) :]
                if readable:
                    chunk = os.read(fout, 1 << 16)
                    if not chunk:
                        return b""
                    self._buf += chunk
            except OSError:
                return b""
        line, _, self._buf = self._buf.partition(b"\n")
        return line + b"\n"

    def warm(self) -> "Reflex":
        """Start the process and import the body now, so that the first propose() is not slow."""
        self._call("null")
        return self

    def propose(self, state: dict, text: str | None = None) -> dict | None:
        """`text` is the state as JSON, if the caller has it: that saves encoding it again."""
        return self._call(f"[{text or json.dumps(state)}, {json.dumps(self.me) if self.wants_me else 'null'}]")

    def _call(self, request: str) -> dict | None:
        if self._proc is None:
            self._proc = self._start()
            os.set_blocking(self._proc.stdin.fileno(), False)
        proc = self._proc
        line = self._ask((request + "\n").encode("utf-8"))
        if line is None:
            self.close()
            raise ReflexError(f"propose(state) took longer than {self.timeout_s:g}s")
        if not line.endswith(b"\n"):
            # EOF: reap it for a real exit status instead of our own SIGKILL
            try:
                rc = proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                rc = None
            self.close()
            raise ReflexError(f"reflex process died (exit status {rc})")
        try:
            reply = json.loads(line)
            if "error" in reply:
                raise ReflexError(reply["error"].strip())
            self.wants_me = reply["wants_me"]
            validate_proposals(reply["ok"])
        except (ValueError, KeyError, TypeError) as exc:
            raise ReflexError(f"invalid proposals: {exc}") from exc
        return reply["ok"]
