"""Core Hypothesis Harness runner: world <-> embody.Loop <-> bwrap mind -> atomic gate."""
from __future__ import annotations

import codecs
import fcntl
import hashlib
import json
import os
import select
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from .embody import Loop, Progress, look
from .reflex import NOTHING_YET, Reflex, ReflexError
from .sandbox import bwrap_available, mind_sandbox, world_sandbox
from .store import open_self

HH_PKG_ROOT = Path(__file__).resolve().parent.parent
EMBODY_SRC = Path(__file__).resolve().parent / "embody.py"
SELF_SRC = Path(__file__).resolve().parent / "self.py"
RUNNER_SRC = Path(__file__).resolve()

RETRIES = 2  # extra tries a mind gets within one wake after the gate rejects its edit
TRACE_CHARS = 8000  # of recent steps in a wake prompt: 12 steps of a 29-joint robot are 38 KB, and slow to read

STARTER_PROPOSE = '''"""Starter reflex: returns no bets, so the first observation wakes the mind.

Edit this file (and add helper modules or compiled C libs alongside it) so
`propose(state)` returns a dict of falsifiable hypotheses:

    {
        "hypothesis_id": {
            "act": <JSON-serializable action sent to world.py; None to bet on doing nothing>,
            "expect": {<state keys and exact values expected to hold>},
                             # a key can reach inside: {"imu.rpy.1": ...}. A nested value only has to be
                             # contained: {"receipts": [{"job": 7}]} is kept by a longer list
                             # a number can be a range: {"temp": {"min": 19, "max": 21}},
                             # one side is enough; also works in until and void
            "within": 1,     # optional int >= 1 (steps before falsification)
            "async": True,   # optional: go on betting on this subject while this bet is open. It is
                             # checked on every state, whatever its subject, and `within` counts them all.
                             # For results that come later: name the job in `expect`
            "steer": True,   # optional: while this bet is open, call propose(state) every step
                             # and send the `act` it gives under the same id. Leave the id out
                             # and the bet is missed at once, so keep one id for one bet
                             # (without it, `act` is sent once and then null until the bet closes)
            "want": 1.0,     # optional float in [0, 1] (priority weight)
            "hold": True,    # optional: bet that `expect` holds at every one of the `within` steps
                             # (without it, one step is enough, and a bet that already holds is skipped)
            "odds": 0.95,    # optional: how often you expect this bet to be kept. Every miss wakes you,
                             # but with `odds` only when there are far too many of them. Use it for noise
                             # that costs little: a real change is then noticed a few misses later
            "until": {...},  # optional early-termination condition
            "void": {...},   # optional withdraw-unscored condition
        }
    }

Return `None` when the job is complete and no action or wake is needed.

Take a second argument named `me` to see your own past. Entries are None until there is one:
    me["last"]    {"id", "expect", "kept"} of the last bet settled
    me["sent"]    the action sent on the step before, or None if there was none
    me["open"]    the bet still open, if any; its "within" counts the steps left
    me["scores"]  {id: [kept, missed]}, each starting at 1
Module globals last until the next promotion. Files in /tmp are not a safe memory.
"""


def propose(state: dict, me: dict) -> dict | None:
    return {}
'''


@dataclass
class RunConfig:
    world: Path
    mind_cmd: list[str]
    run_dir: Path
    max_steps: int = 0
    max_wakes: int = 0
    mind_timeout_s: float = 300.0
    reflex_timeout_s: float = 10.0
    use_bwrap: bool = True
    world_net: bool = False
    world_gpu: bool = False
    world_python: str = sys.executable
    world_ro: tuple[tuple[Path, str], ...] = ()
    world_overlays: tuple[tuple[Path, str], ...] = ()
    world_env: tuple[tuple[str, str], ...] = ()
    expose_world: bool = False
    trusted_world: bool = False
    live: bool = False
    quiet: bool = False


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _init_run_dir(run_dir: Path) -> dict[str, Path]:
    paths = {
        "root": run_dir,
        "body": run_dir / "body",
        "try": run_dir / "try",
        "state": run_dir / "state",
        "history": run_dir / "history",
    }
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    # Current immutable kernels, and a starter propose.py on the first run
    for src, name in ((EMBODY_SRC, "embody.py"), (SELF_SRC, "self.py")):
        shutil.copy2(src, paths["body"] / name)  # always: an older copy would fail every gate
    propose_py = paths["body"] / "propose.py"
    if not propose_py.exists():
        propose_py.write_text(STARTER_PROPOSE, encoding="utf-8")
    return paths


def _body_files(root: Path) -> dict[str, bytes]:
    """Contents of a body tree, minus bytecode. Assumes regular files only."""
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }


def _find_special_file(root: Path) -> str | None:
    """Name the first symlink, FIFO, device, etc. under `root`.

    The gate runs on the host, where a symlink made in the jail would resolve to host files.
    """
    for base, dirs, files in os.walk(root):
        for name in dirs + files:
            p = Path(base) / name
            mode = p.lstat().st_mode
            if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                return str(p.relative_to(root))
    return None


def _recorded_steps(wake_packet: dict) -> list[tuple[dict, dict, bool, str | None]]:
    """State, reflex context, outcome and fresh prerequisite evidence per recorded stake."""
    steps = [e["payload"] for e in wake_packet["recent"] if e["name"] in ("embody.step", "embody.wake")]
    waking = {"state": wake_packet["state"], "result": wake_packet["result"], "bet": None}
    past, out = {}, []
    for i, step in enumerate(steps):
        subject = step["state"].get("subject", "")
        me = past.setdefault(subject, dict(NOTHING_YET))
        me["last"] = step["result"] or me["last"]
        if step["bet"]:
            later = (s["result"] for s in [*steps[i + 1 :], waking] if s["state"].get("subject", "") == subject)
            settled = next((r for r in later if r), None)
            kept = bool(settled and settled["kept"] and settled["id"] == step["bet"]["id"])
            out.append((step["state"], dict(me), kept, step.get('settled')))
        me["sent"] = step["bet"]["act"] if step["bet"] else step["steer"]
    return out


def _gate(
    try_dir: Path,
    body_dir: Path,
    wake_packet: dict,
    *,
    use_bwrap: bool,
    timeout_s: float,
) -> tuple[bool, str]:
    """Verify immutability, syntax, and dry-run output of the mind's edit in try/."""
    special = _find_special_file(try_dir)
    if special:
        return False, f"REJECTED: {special} is not a regular file (symlinks are not allowed)"

    for fname, expected_sha in (("embody.py", _sha256(EMBODY_SRC)), ("self.py", _sha256(SELF_SRC))):
        p = try_dir / fname
        if not p.is_file() or _sha256(p) != expected_sha:
            return False, f"REJECTED: {fname} was modified or removed (immutable kernel)"

    if not (try_dir / "propose.py").is_file():
        return False, "REJECTED: propose.py is missing"

    files = _body_files(try_dir)
    if files == _body_files(body_dir):
        return False, "REJECTED: the mind left the body unchanged"

    for name, source in files.items():
        if name.endswith(".py"):
            try:
                compile(source, name, "exec")
            except Exception as exc:
                return False, f"REJECTED syntax error in {name}: {exc}"

    selector = Loop()
    selector.contract = wake_packet.get('contract', {})
    selector.score.update(wake_packet.get("scores", {}))
    state, deadline = None, time.monotonic() + timeout_s
    try:
        with Reflex(try_dir, use_bwrap=use_bwrap, timeout_s=timeout_s) as candidate:
            for old, me, kept, settled in _recorded_steps(wake_packet):
                if time.monotonic() > deadline:
                    return False, "REJECTED: replay exceeded its deadline"
                state, candidate.me = old, me
                proposals = candidate.propose(old)
                if kept and not selector.choose(old, proposals or {}, settled):
                    return False, f"REJECTED replay: no bet for {json.dumps(old)}, where the live body kept one; blocked={selector.blocked}"
        with Reflex(try_dir, use_bwrap=use_bwrap, timeout_s=timeout_s) as candidate:
            state = wake_packet["state"]
            candidate.me = dict(wake_packet["me"], open=None)
            winner = selector.choose(state, candidate.propose(state) or {}, wake_packet.get('settled'))
            progress = wake_packet.get("contract", {}).get("progress")
            complete = progress and look(state, progress["key"]) >= progress["goal"]
            if not winner and not complete:
                return False, f"REJECTED: no bet selectable on cold start (check expect, hold and want); blocked={selector.blocked}"
    except ReflexError as exc:
        return False, f"REJECTED dry-run on {json.dumps(state)}: {exc}"

    return True, "ok"


def _promote(paths, wake, make_reflex=None):
    """Archive the previous body; roll back even if the live worker fails to load."""
    try_dir, body_dir = paths['try'], paths['body']
    stage = body_dir.parent / f".body_stage_{time.time_ns()}"
    backup = paths['history'] / 'bodies' / f'before_wake_{wake:04d}'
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


def _trace(recent: list[dict], wake_path: str) -> tuple[str, str]:
    """The last 12 events, or as many of the newest as fit in TRACE_CHARS, and a note on where the rest is."""
    lines = [json.dumps(e, separators=(",", ":")) for e in recent[-12:]]
    fit, room = [], TRACE_CHARS
    for line in reversed(lines):
        room -= len(line)
        if fit and room < 0:
            break
        fit.insert(0, line)
    left_out = len(lines) - len(fit)
    note = f"The newest {len(fit)}. {left_out} earlier ones are left out for length: see `recent` in `{wake_path}`.\n" if left_out else ""
    return "\n".join(fit), note


def _substrate_source_block() -> str:
    """Verbatim source of the three files governing this wake: self.py, embody.py, and runner.py."""
    parts = []
    for label, path in (("self.py", SELF_SRC), ("embody.py", EMBODY_SRC), ("hh/runner.py", RUNNER_SRC)):
        parts.append(f"### `{label}`\n```python\n{path.read_text(encoding='utf-8').rstrip()}\n```")
    return "\n\n".join(parts)


def _build_wake_prompt(wake_id: int, wake_packet: dict, work_path: str, wake_path: str) -> str:
    reason = wake_packet["reason"]
    state = json.dumps(wake_packet["state"])
    result = json.dumps(wake_packet.get("result"))
    dropped = (
        " (`dropped`: it was open with `steer`, but `propose(state)` stopped offering this id, so nothing steered it)"
        if (wake_packet.get("result") or {}).get("dropped")
        else ""
    )
    error = wake_packet.get("error")
    error_block = f"## Reflex error\n```text\n{error}\n```\n\n" if error else ""
    if wake_packet.get("rejected"):
        error_block += (
            f"## Your last edit was not promoted\n```text\n{wake_packet['rejected']}\n```\n"
            "It is still in the workspace. Fix it.\n\n"
        )
    constraints = wake_packet.get("constraints")
    constraints_block = (
        f"## Constraints (inspectable — no hidden timer)\n```json\n{json.dumps(constraints, indent=2)}\n```\n"
        "Check `HH_DEADLINE_AT - time.time()` against your remaining budget. If you cannot finish and verify a patch "
        "before `deadline_at`, record what you learned in a view in the log so the next wake starts there.\n\n"
        if constraints
        else ""
    )
    trace, note = _trace(wake_packet.get("recent", []), wake_path)
    return (
        f"# Hypothesis Harness Wake #{wake_id}\n\n"
        f"- **Wake reason:** `{reason}` (`empty` = no reflex proposed a bet; `miss` = a staked hypothesis was falsified; a bet that states its `odds` wakes you only when it misses far more often than it said; `error` = `propose(state)` crashed, hung, or returned invalid bets)\n"
        f"- **Trigger state:** `{state}` (see `current_state` in packet if delayed)\n"
        f"- **World contract:** `{json.dumps(wake_packet.get('contract', {}))}`. `stalled` means no new high score within the progress budget. World-frame arm_to needs measured reach, not just ok.\n"
        f"- **Progress failure:** `{json.dumps(wake_packet.get('stall'))}`\n"
        f"- **Blocked actions:** `{json.dumps(wake_packet.get('blocked'))}`. Retry or retreat instead. `after` requires a just-kept synchronous bet; `needs` must hold now.\n"
        f"- **Falsified bet result:** `{result}`{dropped}\n"
        f"- **Workspace (editable):** `{work_path}` (`propose.py` + any helper modules you add; `embody.py` and `self.py` are immutable)\n"
        f"- **Full wake packet:** `{wake_path}`\n\n"
        f"{constraints_block}"
        f"{error_block}"
        f"## Recent trace\n{note}```jsonl\n{trace}\n```\n\n"
        "## Task\n"
        "Inspect the failure or missing coverage, then update `propose.py` in your workspace so `propose(state)` "
        "returns falsifiable hypotheses `{id: {act, expect, within?, want?, until?, void?}}` that handle this state "
        "that are selectable on cold start. Use stable IDs per skill, not per attempt. Verify physical effects, not acknowledgements. "
        "Finish and exit successfully before the deadline; partial turns are rejected.\n"
        "Under bwrap the reflex runs in its own jail: no network, `/work` read-only, scratch space in `/tmp` only.\n\n"
        "## Harness & kernel source (verbatim)\n"
        "Everything governing your wake, gate, bets, and event log is right here:\n\n"
        f"{_substrate_source_block()}\n"
    )


def _spawn_process(
    cmd: list[str],
    pass_fds: list[int],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    new_session: bool = False,
) -> subprocess.Popen:
    try:
        return subprocess.Popen(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=env,
            stdin=stdin,
            stdout=stdout,
            stderr=stderr,
            pass_fds=tuple(pass_fds),
            start_new_session=new_session,
            text=False,
        )
    finally:
        for fd in pass_fds:
            try:
                os.close(fd)
            except OSError:
                pass


def _kill_group(proc: subprocess.Popen) -> None:
    """Kill a mind started in its own session, along with anything it spawned."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _absolute_file_args(cmd: list[str]) -> list[str]:
    """Make relative file paths absolute, since an unsandboxed mind starts in `try/`."""
    out = []
    for idx, arg in enumerate(cmd):
        # A bare program name is looked up on PATH, not in the current directory
        is_path = os.path.sep in arg if idx == 0 else not arg.startswith("-")
        out.append(str(Path(arg).absolute()) if is_path and Path(arg).is_file() else arg)
    return out


def _drain_stderr(stream: IO[bytes], quiet: bool) -> None:
    """Forward world stderr as it arrives; an unread pipe would block the world."""
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    while chunk := stream.read1(65536):
        if not quiet:
            sys.stderr.write(decoder.decode(chunk))
            sys.stderr.flush()


def _ask_mind(
    cfg: RunConfig, paths: dict[str, Path], world_path: Path, wake_packet: dict, *, use_bwrap: bool
) -> dict[str, Any]:
    """Run the mind command once on try/ and return its exit code, duration, and last error line."""
    wake_id = wake_packet["wake"]
    wake_rel = f"wake_{wake_id:04d}.json"
    work_in_mind = "/work" if use_bwrap else str(paths["try"])
    wake_in_mind = f"/history/{wake_rel}" if use_bwrap else str(paths["history"] / wake_rel)
    now_wall = time.time()
    attempt = int(wake_packet.get("attempt", 1))
    max_attempts = 1 + RETRIES
    constraints = {
        "started_at": round(now_wall, 1),
        "deadline_at": round(now_wall + cfg.mind_timeout_s, 1),
        "timeout_s": cfg.mind_timeout_s,
        "attempt": attempt,
        "max_attempts": max_attempts,
        "reflex_timeout_s": cfg.reflex_timeout_s,
        "max_wakes": cfg.max_wakes or None,
        "max_steps": cfg.max_steps or None,
        "live": cfg.live,
        "sandboxed": use_bwrap,
    }
    wake_packet = {**wake_packet, "constraints": constraints}
    (paths["history"] / wake_rel).write_text(json.dumps(wake_packet, indent=2) + "\n", encoding="utf-8")
    prompt = _build_wake_prompt(wake_id, wake_packet, work_in_mind, wake_in_mind)

    constraint_env = {
        "HH_STARTED_AT": str(constraints["started_at"]),
        "HH_DEADLINE_AT": str(constraints["deadline_at"]),
        "HH_TIMEOUT_S": str(constraints["timeout_s"]),
        "HH_ATTEMPT": str(attempt),
        "HH_MAX_ATTEMPTS": str(max_attempts),
    }

    # Files, not pipes: a child the mind leaves behind can hold a pipe open for ever
    mode = "ab" if wake_packet.get("rejected") else "wb"
    out = (paths["history"] / f"wake_{wake_id:04d}.out").open(mode)
    err = (paths["history"] / f"wake_{wake_id:04d}.err").open(mode)
    t0 = time.monotonic()
    if use_bwrap:
        m_cmd, m_fds = mind_sandbox(
            cfg.mind_cmd,
            work_dir=paths["try"],
            state_dir=paths["state"],
            history_dir=paths["history"],
            hh_pkg_root=HH_PKG_ROOT,
            wake_file_rel=wake_rel,
            world_dir=world_path.parent if cfg.expose_world else None,
            extra_env=constraint_env,
        )
        m_proc = _spawn_process(m_cmd, m_fds, stdout=out, stderr=err, new_session=True)
    else:
        m_env = dict(os.environ)
        m_env.update(
            {
                "SELF_HOME": str(paths["state"]),
                "HH_WORK": str(paths["try"]),
                "HH_STATE": str(paths["state"]),
                "HH_HISTORY": str(paths["history"]),
                "HH_WAKE_FILE": str(paths["history"] / wake_rel),
                "PYTHONPATH": f"{HH_PKG_ROOT}:{paths['try']}"
                + (f":{m_env['PYTHONPATH']}" if m_env.get("PYTHONPATH") else ""),
                **constraint_env,
            }
        )
        m_proc = _spawn_process(
            _absolute_file_args(cfg.mind_cmd),
            [],
            cwd=paths["try"],
            env=m_env,
            stdout=out,
            stderr=err,
            new_session=True,
        )

    try:
        m_proc.communicate(prompt.encode("utf-8"), timeout=cfg.mind_timeout_s)
        m_rc = m_proc.returncode
    except subprocess.TimeoutExpired:
        m_rc = 124
    finally:
        _kill_group(m_proc)  # a leftover child must not edit try/ behind the gate's back
        m_proc.wait()
        out.close()
        err.close()

    err_tail = Path(err.name).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:]
    return {"rc": m_rc, "dur_s": round(time.monotonic() - t0, 2), "err": " ".join(err_tail)}


def _consult(
    cfg: RunConfig, paths: dict[str, Path], world_path: Path, wake_packet: dict, *, use_bwrap: bool
) -> dict[str, Any]:
    """Give the mind a fresh try/ copy of body/, then gate what it leaves there."""
    if paths["try"].exists():
        shutil.rmtree(paths["try"])
    shutil.copytree(paths["body"], paths["try"], ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    rejected, spent = None, 0.0
    for attempt in range(1 + RETRIES):
        done = _ask_mind(
            cfg, paths, world_path, {**wake_packet, "rejected": rejected, "attempt": attempt + 1}, use_bwrap=use_bwrap
        )
        spent += done["dur_s"]
        if done["rc"]:
            ok, msg = False, f"REJECTED: incomplete mind turn (rc={done['rc']}); live body unchanged"
            if rejected:
                msg += f"; previous gate: {rejected}"
            break
        ok, msg = _gate(
            paths["try"],
            paths["body"],
            wake_packet,
            use_bwrap=use_bwrap,
            timeout_s=cfg.reflex_timeout_s,
        )
        if ok:
            break
        rejected = msg
    return {**done, "ok": ok, "msg": msg, "dur_s": round(spent, 2)}


def _latest(stream: IO[bytes]):
    """Yield the newest unread line per subject; older ones that came while we were busy are dropped."""
    fd, rest, waiting = stream.fileno(), b"", {}
    try:  # room for the lines that arrive during one slow step, so that the world is not held up
        fcntl.fcntl(fd, fcntl.F_SETPIPE_SZ, 1 << 20)
    except (AttributeError, OSError):
        pass
    open_ = True
    while open_ or waiting:
        # Read all there is, and wait for more only when no line is waiting
        while open_ and select.select([fd], [], [], 0 if waiting else None)[0]:
            chunk = os.read(fd, 1 << 20)
            open_ = bool(chunk)
            *lines, rest = (rest + chunk).split(b"\n") if chunk else (rest, b"")
            for line in lines:
                subject = None if line.lstrip().startswith(b"{") else object()  # a banner must not replace a state
                if b'"subject"' in line:
                    try:
                        subject = json.loads(line).get("subject")
                    except (ValueError, AttributeError):
                        pass
                if line.strip():
                    waiting[subject] = line
        if waiting:
            yield waiting.pop(next(iter(waiting)))


class _Background:
    """Keep the launching thread alive for bwrap --die-with-parent across promotions."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='hh-live')
        self.turn = None

    @property
    def busy(self):
        return self.turn is not None

    def start(self, cfg, paths, world_path, wake_packet, *, use_bwrap, make_reflex) -> None:
        def work():
            done = {"ok": False, "msg": "REJECTED: the wake crashed", "rc": None, "dur_s": 0.0, "err": ""}
            try:
                done = _consult(cfg, paths, world_path, wake_packet, use_bwrap=use_bwrap)
                if done["ok"]:
                    done["reflex"] = _promote(paths, wake_packet['wake'], make_reflex)
            except Exception as exc:
                done.update(ok=False, msg=f"REJECTED: {type(exc).__name__}: {exc}")
            return done

        self.turn = self.pool.submit(work)

    def take(self, *, wait=False) -> dict[str, Any] | None:
        if self.turn is None or not (wait or self.turn.done()):
            return None
        turn, self.turn = self.turn, None
        return turn.result()

    def close(self):
        self.pool.shutdown()
        unused = self.take()
        if unused and unused.get('reflex'):
            unused['reflex'].close()


def run_harness(cfg: RunConfig) -> dict[str, Any]:
    """Run the full hypothesis harness loop and return a summary dict."""
    world_path = cfg.world.resolve()
    if not world_path.is_file():
        raise FileNotFoundError(f"world not found: {world_path}")

    use_bwrap = cfg.use_bwrap and bwrap_available()
    if cfg.trusted_world and not use_bwrap:
        raise RuntimeError('--trusted-world requires bwrap for mind and reflex isolation')
    if cfg.use_bwrap and not use_bwrap and not cfg.quiet:
        print("[hh] note: bwrap not available on this host; running unsandboxed", file=sys.stderr)

    paths = _init_run_dir(cfg.run_dir.resolve())
    me, hist = open_self(paths["state"], by="hh", checkpoint=paths["history"] / "checkpoint.jsonl")
    loop = Loop()
    with hist.path.open("r", encoding="utf-8") as fh:
        loop.replay(fh)
    me.hear({"name": "run.started", "payload": {}}, via="hh")
    loop.drop()  # nobody saw how a bet left open by the last run ended: void, not missed
    loop.contract = {}
    progress = None
    hist._recent.clear()

    def make_reflex() -> Reflex:
        return Reflex(
            paths["body"],
            use_bwrap=use_bwrap,
            timeout_s=cfg.reflex_timeout_s,
            stderr_path=paths["history"] / "reflex.err",
        )

    reflex = make_reflex().warm() if cfg.live else make_reflex()
    background = _Background()
    reflex_error: str | None = None
    line = ""  # the state as the world wrote it
    sent: dict[str, Any] = {}  # last action per subject

    def propose(state: dict) -> dict | None:
        """A broken reflex says nothing, so an open bet stays open; the runner turns `reflex_error` into a wake."""
        nonlocal reflex_error
        subject = state.get("subject", "")
        reflex.me = {
            "last": loop.last.get(subject),
            "sent": sent.get(subject),
            "open": loop.pending.get(subject),
            "scores": loop.score,
        }
        reflex_error = None
        try:
            return reflex.propose(state, line)
        except ReflexError as exc:
            reflex_error = str(exc)
            log(f"reflex error: {reflex_error.splitlines()[-1]}")
            return None

    # Launch world process (isolated via bwrap with --unshare-net by default)
    if use_bwrap and not cfg.trusted_world:
        w_cmd, w_fds = world_sandbox(
            world_path,
            HH_PKG_ROOT,
            python_exe=cfg.world_python,
            share_net=cfg.world_net,
            gpu=cfg.world_gpu,
            extra_ro=cfg.world_ro,
            extra_overlays=cfg.world_overlays,
            extra_env=dict(cfg.world_env),
        )
        world_proc = _spawn_process(w_cmd, w_fds)
    else:
        w_env = dict(os.environ)
        for k, v in cfg.world_env:
            w_env[k] = v
        w_env["PYTHONPATH"] = f"{HH_PKG_ROOT}:{world_path.parent}" + (
            f":{w_env['PYTHONPATH']}" if w_env.get("PYTHONPATH") else ""
        )
        world_proc = _spawn_process(
            [cfg.world_python, "-u", str(world_path)],
            [],
            cwd=world_path.parent,
            env=w_env,
        )

    assert world_proc.stderr is not None
    stderr_thread = threading.Thread(target=_drain_stderr, args=(world_proc.stderr, cfg.quiet), daemon=True)
    stderr_thread.start()

    steps = 0
    first_wake = max((int(p.stem[5:]) for p in paths['history'].glob('wake_*.json')
                      if p.stem[5:].isdigit()), default=0)
    wakes = first_wake
    promotions = 0
    rejections = 0
    kept_total = 0
    missed_total = 0
    revision = sum(1 for e in hist if e.get("name") == "body.promoted")

    def log(msg: str) -> None:
        if not cfg.quiet:
            print(f"[hh] {msg}", file=sys.stderr, flush=True)

    log(
        f"started world={world_path.name} dir={paths['root']} "
        f"sandbox={'bwrap' if use_bwrap else 'off'} trusted_world={cfg.trusted_world} rev=r{revision:03d}"
    )

    def adopt(done: dict[str, Any]) -> bool:
        """Switch to the body a wake produced, or record why it was turned down."""
        nonlocal reflex, revision, promotions, rejections
        ok, m_rc, dur_s = done["ok"], done["rc"], done["dur_s"]
        if m_rc:
            log(f"mind exited rc={m_rc}: {done['err']}")
        if ok:
            revision += 1
            promotions += 1
            old, reflex = reflex, done.get("reflex") or make_reflex()
            if cfg.live:
                threading.Thread(target=old.close, daemon=True).start()
            else:
                old.close()
            payload = {"wake": wakes, "revision": f"r{revision:03d}", "rc": m_rc, "dur_s": dur_s}
            me.hear({"name": "body.promoted", "payload": payload}, via="gate")
            log(f"promoted r{revision:03d} (mind rc={m_rc} in {dur_s}s)")
        else:
            rejections += 1
            payload = {"wake": wakes, "reason": done["msg"], "rc": m_rc, "dur_s": dur_s}
            me.hear({"name": "body.rejected", "payload": payload}, via="gate")
            log(f"gate {done['msg']} (mind rc={m_rc} in {dur_s}s)")
        return ok

    def capture(step):
        return json.loads(json.dumps({
            "step": steps, "revision": f"r{revision:03d}", "reason": step["wake"],
            "state": step["state"], "result": step["result"], "results": step.get("results"),
            "error": step.get("error"), "scores": loop.score, "me": reflex.me,
            "contract": loop.contract, "stall": step.get("stall"), "recent": hist.tail(50),
            "origin": loop.failure, "settled": step.get('settled'), "blocked": step.get('blocked'),
            "body_files": sorted(p.name for p in paths["body"].iterdir() if p.is_file()),
        }))

    owed: dict | None = None
    try:
        assert world_proc.stdout is not None and world_proc.stdin is not None
        for raw_line in _latest(world_proc.stdout) if cfg.live else world_proc.stdout:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                state = json.loads(line)
            except ValueError:
                # Forward non-JSON library banners/warnings without crashing the loop
                log(f"[world] {line}")
                continue
            if not isinstance(state, dict):
                log(f"[world] non-object line ignored: {line[:120]}")
                continue
            steps += 1
            if steps == 1 and state.get("hh_contract"):
                loop.contract = state["hh_contract"]
                if "progress" in loop.contract:
                    progress = Progress(loop.contract["progress"])
                me.hear({"name": "world.contract", "payload": loop.contract}, via="hh")

            reflex_error = None  # propose() is skipped while a bet is pending
            stall = progress.observe(state) if progress else None
            complete = progress and progress.best >= progress.goal
            step = loop.tick(state, (lambda _: None) if complete else propose)
            if complete:
                step.update(wake=None, complete=True)
                owed = None
            if stall:
                step["stall"] = stall
                if step["wake"] in (None, "empty"):
                    step["wake"] = "stalled"
            if reflex_error:
                step["wake"] = "error"
                step["error"] = reflex_error
            for result in step.get("results") or [step["result"]]:
                if result and result["kept"]:
                    kept_total += 1
                elif result:
                    missed_total += 1
                    if result.get("dropped"):
                        log(f"step {steps}: bet {result['id']!r} missed: it was open with `steer`, but propose(state) stopped offering it")

            ev_name = "embody.wake" if step["wake"] else "embody.step"

            done = background.take()
            if background.busy or done:
                if not owed and step["wake"] in ("miss", "error", "stalled", "blocked"):
                    owed = capture(step)
            elif (step["wake"] or owed) and cfg.mind_cmd:
                if cfg.max_wakes and wakes - first_wake >= cfg.max_wakes:
                    log(f"max wakes ({cfg.max_wakes}) reached; continuing without waking mind")
                else:
                    wakes += 1
                    wake_rel = f"wake_{wakes:04d}.json"
                    wake_packet = owed or capture(step)
                    if owed:
                        wake_packet.update(current_state=state, current_step=steps)
                        owed = None
                    wake_packet["wake"] = wakes
                    (paths["history"] / wake_rel).write_text(
                        json.dumps(wake_packet, indent=2) + "\n", encoding="utf-8"
                    )
                    log(
                        f"wake #{wakes} at step {steps} reason={wake_packet['reason']} "
                        f"state={json.dumps(state)} -> invoking {' '.join(cfg.mind_cmd)}"
                    )

                    if cfg.live:
                        background.start(
                            cfg,
                            paths,
                            world_path,
                            wake_packet,
                            use_bwrap=use_bwrap,
                            make_reflex=make_reflex,
                        )
                    else:
                        done = _consult(cfg, paths, world_path, wake_packet, use_bwrap=use_bwrap)
                        if done["ok"]:
                            _promote(paths, wakes)
            if done:
                if adopt(done):
                    # Open bets belonged to the old body; ask the new one about this state
                    loop.drop()
                    owed = None
                    step.update(bet=None, steer=None, promoted=True)
                    new_props = None if complete else propose(state)
                    if new_props is not None:
                        step["bet"] = loop.choose(state, new_props, step.get('settled'))
                        if loop.blocked:
                            step['blocked'] = loop.blocked
                            if not step['bet']:
                                step['wake'] = 'blocked'
                                ev_name = 'embody.wake'
                                owed = capture(step)
                        if step["bet"]:
                            loop.stake(state.get("subject", ""), step["bet"], state)

            # Every step lands here, so skip the checks and the deep copy that `me.hear` makes of its events
            record = {"by": "hh", "via": "embody", "name": ev_name, "payload": step}
            if not cfg.live:  # write it down first, so that a crash can't leave an action that is not in the log
                hist.append([record])
            act = step["bet"]["act"] if step["bet"] else step["steer"]
            try:
                world_proc.stdin.write((json.dumps(act) + "\n").encode("utf-8"))
                world_proc.stdin.flush()
            except BrokenPipeError:
                break
            finally:
                if cfg.live:  # the world is running, the log can wait
                    hist.append([record])

            sent[state.get("subject", "")] = act
            if cfg.max_steps and steps >= cfg.max_steps:
                break
        if background.busy:  # the world ended first: keep what the mind learned for the next run
            adopt(background.take(wait=True))
    finally:
        reflex.close()
        hist.close()
        background.close()
        for stream in (world_proc.stdin, world_proc.stdout):
            try:
                if stream and not stream.closed:
                    stream.close()
            except OSError:
                pass
        try:
            world_proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            world_proc.kill()
            world_proc.wait()

    stderr_thread.join(timeout=2)
    if not stderr_thread.is_alive():
        world_proc.stderr.close()

    world_rc = world_proc.returncode
    summary = {
        "steps": steps,
        "wakes": wakes - first_wake,
        "promotions": promotions,
        "rejections": rejections,
        "kept": kept_total,
        "missed": missed_total,
        "revision": f"r{revision:03d}",
        "scores": {k: list(v) for k, v in loop.score.items()},
        "world_rc": world_rc,
        "run_dir": str(paths["root"]),
    }
    log(
        f"done steps={steps} kept={kept_total} missed={missed_total} "
        f"wakes={wakes - first_wake} promoted={promotions} rev=r{revision:03d}"
    )
    return summary
