"""Body lifecycle: starter reflex, log replay, promotion gate, and atomic swap."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import time
from pathlib import Path

from .embody import Loop
from .reflex import ReflexError

SELF_SRC = Path(__file__).resolve().parent / "self.py"
EMBODY_SRC = Path(__file__).resolve().parent / "embody.py"

STARTER_PROPOSE = '''"""Starter reflex: returns no bets, so the first observation wakes the mind.

Edit this file so `propose(state)` returns a dict of falsifiable bets:

    {
        "hypothesis_id": {
            "act": <JSON-serializable non-null action sent to world>,
            "expect": {<state keys and exact values expected to hold>},
            "within": 1,     # optional int >= 1 (steps before falsification)
            "want": 1.0,     # optional float in [0, 1] (priority weight)
            "until": {...},  # optional early-termination condition
            "void": {...},   # optional withdraw-unscored condition
        }
    }

Return `None` when the job is complete and no action or wake is needed.
"""


def propose(state: dict) -> dict | None:
    return {}
'''


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replay_log(loop: Loop, lines) -> None:
    """Replay `state/events.jsonl` into `loop`, clearing stale bets on restarts and promotions."""
    for line in lines:
        line = line.strip()
        if not line:
            continue
        event = json.loads(line)
        name = event.get("name")
        if name == "run.started":
            loop.pending.clear()
        elif name in ("embody.step", "embody.wake"):
            step = event["payload"]
            subject = step["state"].get("subject", "")
            loop.observe(subject, step["state"])
            if step.get("promoted"):
                loop.pending.clear()
            if step.get("bet"):
                loop.pending[subject] = step["bet"].copy()


def init_run_dir(run_dir: Path) -> dict[str, Path]:
    paths = {k: run_dir / k for k in ("body", "try", "state", "history")}
    paths["root"] = run_dir
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    for src, name in ((EMBODY_SRC, "embody.py"), (SELF_SRC, "self.py")):
        shutil.copy2(src, paths["body"] / name)
    propose_py = paths["body"] / "propose.py"
    if not propose_py.exists():
        propose_py.write_text(STARTER_PROPOSE, encoding="utf-8")
    return paths


def body_files(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }


def _find_special_file(root: Path) -> str | None:
    for base, dirs, files in os.walk(root):
        for name in dirs + files:
            p = Path(base) / name
            mode = p.lstat().st_mode
            if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                return str(p.relative_to(root))
    return None


def _kept_states(wake_packet: dict) -> list[dict]:
    """Recorded states where the live body staked a bet that was later kept."""
    steps = [e["payload"] for e in wake_packet.get("recent", []) if e["name"] in ("embody.step", "embody.wake")]
    waking = {"state": wake_packet["state"], "result": wake_packet.get("result"), "bet": None}
    out = []
    for i, step in enumerate(steps):
        if step.get("bet"):
            subject = step["state"].get("subject", "")
            later = (s["result"] for s in [*steps[i + 1 :], waking] if s["state"].get("subject", "") == subject)
            settled = next((r for r in later if r), None)
            if settled and settled["kept"] and settled["id"] == step["bet"]["id"]:
                out.append(step["state"])
    return out


def gate(
    try_dir: Path,
    body_dir: Path,
    wake_packet: dict,
    *,
    open_reflex,
    timeout_s: float,
    replay: bool = True,
) -> tuple[bool, str]:
    """Verify immutability, syntax, replay coverage, and cold-start dry-run of `try/`."""
    special = _find_special_file(try_dir)
    if special:
        return False, f"REJECTED: {special} is not a regular file (symlinks are not allowed)"
    for fname, expected_sha in (("embody.py", _sha256(EMBODY_SRC)), ("self.py", _sha256(SELF_SRC))):
        p = try_dir / fname
        if not p.is_file() or _sha256(p) != expected_sha:
            return False, f"REJECTED: {fname} was modified or removed (immutable kernel)"
    if not (try_dir / "propose.py").is_file():
        return False, "REJECTED: propose.py is missing"
    files = body_files(try_dir)
    if files == body_files(body_dir):
        return False, "REJECTED: the mind left the body unchanged"
    for name, source in files.items():
        if name.endswith(".py"):
            try:
                compile(source, name, "exec")
            except Exception as exc:
                return False, f"REJECTED syntax error in {name}: {exc}"

    selector = Loop()
    selector.score.update(wake_packet.get("scores", {}))
    state, deadline = None, time.monotonic() + timeout_s
    try:
        if replay:
            with open_reflex(try_dir) as candidate:
                for old in _kept_states(wake_packet):
                    if time.monotonic() > deadline:
                        return False, "REJECTED: replay exceeded its deadline"
                    state = old
                    if not selector.choose(old, candidate.propose(old) or {}):
                        return False, f"REJECTED replay: no bet for {json.dumps(old)}, where the live body kept one"
        with open_reflex(try_dir) as candidate:
            state = wake_packet["state"]
            proposals = candidate.propose(state)
            if proposals is not None and not selector.choose(state, proposals):
                return False, "REJECTED: no bet selectable on cold start (check expect and want)"
    except ReflexError as exc:
        return False, f"REJECTED dry-run on {json.dumps(state)}: {exc}"
    return True, "ok"


def promote(paths: dict[str, Path], wake: int, make_reflex=None):
    """Archive previous body and atomically swap `try/` -> `body/`, rolling back on load failure."""
    try_dir, body_dir = paths["try"], paths["body"]
    stage = body_dir.parent / f".body_stage_{time.time_ns()}"
    backup = paths["history"] / "bodies" / f"before_wake_{wake:04d}"
    backup.parent.mkdir(exist_ok=True)
    shutil.copytree(try_dir, stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    os.replace(body_dir, backup)
    worker = None
    try:
        os.replace(stage, body_dir)
        if make_reflex:
            worker = make_reflex()
            worker.warm()
        return worker
    except Exception:
        if worker:
            worker.close()
        if body_dir.exists():
            os.replace(body_dir, stage)
        os.replace(backup, body_dir)
        shutil.rmtree(stage, ignore_errors=True)
        raise
