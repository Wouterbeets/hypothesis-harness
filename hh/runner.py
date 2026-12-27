"""Hypothesis Harness runner: world <-> embody.Loop <-> self -> gate -> promote."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .body import EMBODY_SRC, SELF_SRC, STARTER_PROPOSE, body_files, gate, init_run_dir, promote, replay_log
from .embody import Loop
from .herdr import consult_herdr, make_herdr_session, sync_dir
from .live import Background, latest_lines
from .reflex import Reflex, ReflexError
from .runtime import drain_stderr, run_mind, spawn_world
from .sandbox import bwrap_available
from .store import open_self

HH_PKG_ROOT = Path(__file__).resolve().parent.parent
WORLD_SRC = Path(__file__).resolve().parent / "world.py"
BODY_SRC = Path(__file__).resolve().parent / "body.py"

RETRIES = 2
TRACE_CHARS = 8000

# Backwards-compatible internal aliases used by tests
_init_run_dir = init_run_dir
_promote = promote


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
    herdr: bool = False
    herdr_name: str = ""
    replay: bool = True
    quiet: bool = False


def _trace(recent: list[dict], wake_path: str) -> tuple[str, str]:
    lines = [json.dumps(e, separators=(",", ":")) for e in recent[-12:]]
    fit, room = [], TRACE_CHARS
    for line in reversed(lines):
        room -= len(line)
        if fit and room < 0:
            break
        fit.insert(0, line)
    left_out = len(lines) - len(fit)
    note = (
        f"The newest {len(fit)}. {left_out} earlier ones are left out for length: see `recent` in `{wake_path}`.\n"
        if left_out
        else ""
    )
    return "\n".join(fit), note


def _substrate_source_block() -> str:
    """Verbatim source of the minimal substrate: self (state), embody (bets), hh (world & body)."""
    files = (
        ("self.py", SELF_SRC),
        ("embody.py", EMBODY_SRC),
        ("hh/world.py", WORLD_SRC),
        ("hh/body.py", BODY_SRC),
    )
    return "\n\n".join(
        f"### `{label}`\n```python\n{path.read_text(encoding='utf-8').rstrip()}\n```" for label, path in files
    )


def _build_wake_prompt(wake_id: int, wake_packet: dict, work_path: str, wake_path: str) -> str:
    error = wake_packet.get("error")
    error_block = f"## Reflex error\n```text\n{error}\n```\n\n" if error else ""
    if wake_packet.get("rejected"):
        error_block += (
            f"## Your last edit was not promoted\n```text\n{wake_packet['rejected']}\n```\n"
            "It is still in the workspace. Fix it.\n\n"
        )
    constraints = wake_packet.get("constraints")
    constraints_block = (
        f"## Constraints\n```json\n{json.dumps(constraints, indent=2)}\n```\n\n" if constraints else ""
    )
    trace, note = _trace(wake_packet.get("recent", []), wake_path)
    return (
        f"# Hypothesis Harness Wake #{wake_id}\n\n"
        f"- **Wake reason:** `{wake_packet['reason']}` (`empty` = no bet proposed; `miss` = bet falsified; `error` = `propose(state)` failed)\n"
        f"- **Trigger state:** `{json.dumps(wake_packet['state'])}`\n"
        f"- **Falsified bet result:** `{json.dumps(wake_packet.get('result'))}`\n"
        f"- **Workspace (editable):** `{work_path}` (`propose.py` + helper modules; `embody.py` and `self.py` are immutable)\n"
        f"- **Full wake packet:** `{wake_path}`\n\n"
        f"{constraints_block}"
        f"{error_block}"
        f"## Recent trace\n{note}```jsonl\n{trace}\n```\n\n"
        "## Task\n"
        "Update `propose.py` in your workspace so `propose(state)` returns falsifiable bets "
        "`{id: {act, expect, within?, want?, until?, void?}}` (or `None` when done).\n\n"
        "## Embodiment source (verbatim)\n"
        "Everything governing your state (`self.py`), bets (`embody.py`), and world interface (`hh`) is right here:\n\n"
        f"{_substrate_source_block()}\n"
    )


def _consult(
    cfg: RunConfig,
    paths: dict[str, Path],
    world_path: Path,
    wake_packet: dict,
    *,
    use_bwrap: bool,
    herdr_session=None,
) -> dict[str, Any]:
    """Copy `body/` to `try/`, invoke the mind, and gate its edit."""
    sync_dir(paths["body"], paths["try"])
    gate_fn = lambda: gate(
        paths["try"],
        paths["body"],
        wake_packet,
        open_reflex=lambda d: Reflex(d, use_bwrap=use_bwrap, timeout_s=cfg.reflex_timeout_s),
        timeout_s=cfg.reflex_timeout_s,
        replay=cfg.replay,
    )
    if cfg.herdr and herdr_session is not None:
        return consult_herdr(
            cfg,
            paths,
            wake_packet,
            session=herdr_session,
            max_attempts=1 + RETRIES,
            build_prompt=_build_wake_prompt,
            body_files=body_files,
            gate_fn=gate_fn,
        )

    wake_id = wake_packet["wake"]
    wake_rel = f"wake_{wake_id:04d}.json"
    work_in_mind = "/work" if use_bwrap else str(paths["try"])
    wake_in_mind = f"/history/{wake_rel}" if use_bwrap else str(paths["history"] / wake_rel)
    rejected, spent = None, 0.0
    for attempt in range(1, 2 + RETRIES):
        now = time.time()
        constraints = {
            "started_at": round(now, 1),
            "deadline_at": round(now + cfg.mind_timeout_s, 1),
            "timeout_s": cfg.mind_timeout_s,
            "attempt": attempt,
            "max_attempts": 1 + RETRIES,
            "reflex_timeout_s": cfg.reflex_timeout_s,
            "max_wakes": cfg.max_wakes or None,
            "max_steps": cfg.max_steps or None,
        }
        packet = {**wake_packet, "rejected": rejected, "attempt": attempt, "constraints": constraints}
        (paths["history"] / wake_rel).write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
        prompt = _build_wake_prompt(wake_id, packet, work_in_mind, wake_in_mind)
        c_env = {
            "HH_STARTED_AT": str(constraints["started_at"]),
            "HH_DEADLINE_AT": str(constraints["deadline_at"]),
            "HH_TIMEOUT_S": str(constraints["timeout_s"]),
            "HH_ATTEMPT": str(attempt),
            "HH_MAX_ATTEMPTS": str(1 + RETRIES),
        }
        done = run_mind(
            cfg,
            paths,
            world_path,
            HH_PKG_ROOT,
            wake_id=wake_id,
            wake_rel=wake_rel,
            prompt=prompt,
            constraint_env=c_env,
            append_logs=bool(rejected),
            use_bwrap=use_bwrap,
        )
        spent += done["dur_s"]
        if done["rc"]:
            ok, msg = False, f"REJECTED: incomplete mind turn (rc={done['rc']}); live body unchanged"
            if rejected:
                msg += f"; previous gate: {rejected}"
            break
        ok, msg = gate_fn()
        if ok:
            break
        rejected = msg
    return {**done, "ok": ok, "msg": msg, "dur_s": round(spent, 2)}


def run_harness(cfg: RunConfig) -> dict[str, Any]:
    """Run the hypothesis harness loop and return a summary dict."""
    world_path = cfg.world.resolve()
    if not world_path.is_file():
        raise FileNotFoundError(f"world not found: {world_path}")

    use_bwrap = cfg.use_bwrap and bwrap_available()
    if cfg.trusted_world and not use_bwrap:
        raise RuntimeError("--trusted-world requires bwrap for mind and reflex isolation")
    if cfg.use_bwrap and not use_bwrap and not cfg.quiet:
        print("[hh] note: bwrap not available on this host; running unsandboxed", file=sys.stderr)

    paths = init_run_dir(cfg.run_dir.resolve())
    me, hist = open_self(paths["state"], by="hh")
    loop = Loop()
    with hist.path.open("r", encoding="utf-8") as fh:
        replay_log(loop, fh)
    prior_events = list(hist)
    first_wake = max(
        (e["payload"].get("wake", 0) for e in prior_events if e.get("name") in ("body.promoted", "body.rejected")),
        default=0,
    )
    revision = sum(1 for e in prior_events if e.get("name") == "body.promoted")
    me.hear({"name": "run.started", "payload": {}}, via="hh")
    loop.pending.clear()
    hist._recent.clear()

    def make_reflex() -> Reflex:
        return Reflex(
            paths["body"],
            use_bwrap=use_bwrap,
            timeout_s=cfg.reflex_timeout_s,
            stderr_path=paths["history"] / "reflex.err",
        )

    reflex = make_reflex().warm() if cfg.live else make_reflex()
    background = Background()
    herdr_session = make_herdr_session(cfg, paths, HH_PKG_ROOT)
    reflex_error: str | None = None
    line = ""

    def log(msg: str) -> None:
        if not cfg.quiet:
            print(f"[hh] {msg}", file=sys.stderr, flush=True)

    def propose(state: dict) -> dict | None:
        nonlocal reflex_error
        reflex_error = None
        try:
            return reflex.propose(state, line)
        except ReflexError as exc:
            reflex_error = str(exc)
            log(f"reflex error: {reflex_error.splitlines()[-1]}")
            return None

    world_proc = spawn_world(cfg, world_path, HH_PKG_ROOT, use_bwrap=use_bwrap)
    assert world_proc.stderr is not None
    stderr_thread = threading.Thread(target=drain_stderr, args=(world_proc.stderr, cfg.quiet), daemon=True)
    stderr_thread.start()

    steps = promotions = rejections = kept_total = missed_total = 0
    wakes = first_wake
    owed: dict | None = None
    log(f"started world={world_path.name} dir={paths['root']} rev=r{revision:03d}")

    def adopt(done: dict[str, Any]) -> bool:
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
            me.hear({"name": "body.promoted", "payload": {"wake": wakes, "revision": f"r{revision:03d}", "rc": m_rc, "dur_s": dur_s}}, via="gate")
            log(f"promoted r{revision:03d} (mind rc={m_rc} in {dur_s}s)")
        else:
            rejections += 1
            me.hear({"name": "body.rejected", "payload": {"wake": wakes, "reason": done["msg"], "rc": m_rc, "dur_s": dur_s}}, via="gate")
            log(f"gate {done['msg']} (mind rc={m_rc} in {dur_s}s)")
        return ok

    def capture(step: dict) -> dict:
        return json.loads(json.dumps({
            "step": steps,
            "revision": f"r{revision:03d}",
            "reason": step["wake"],
            "state": step["state"],
            "result": step["result"],
            "error": step.get("error"),
            "scores": loop.score,
            "recent": hist.tail(50),
            "body_files": sorted(p.name for p in paths["body"].iterdir() if p.is_file()),
        }))

    try:
        assert world_proc.stdout is not None and world_proc.stdin is not None
        for raw_line in latest_lines(world_proc.stdout) if cfg.live else world_proc.stdout:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                state = json.loads(line)
            except ValueError:
                log(f"[world] {line}")
                continue
            if not isinstance(state, dict):
                continue

            steps += 1
            reflex_error = None
            step = loop.tick(state, propose)
            if reflex_error:
                step["wake"] = "error"
                step["error"] = reflex_error
            if step["result"]:
                if step["result"]["kept"]:
                    kept_total += 1
                else:
                    missed_total += 1
            ev_name = "embody.wake" if step["wake"] else "embody.step"

            done = background.take()
            if background.busy or done:
                if not owed and step["wake"] in ("miss", "error"):
                    owed = capture(step)
            elif (step["wake"] or owed) and cfg.mind_cmd:
                if cfg.max_wakes and wakes - first_wake >= cfg.max_wakes:
                    log(f"max wakes ({cfg.max_wakes}) reached; continuing without waking mind")
                else:
                    wakes += 1
                    wake_packet = owed or capture(step)
                    if owed:
                        wake_packet.update(current_state=state, current_step=steps)
                        owed = None
                    wake_packet["wake"] = wakes
                    (paths["history"] / f"wake_{wakes:04d}.json").write_text(
                        json.dumps(wake_packet, indent=2) + "\n", encoding="utf-8"
                    )
                    log(f"wake #{wakes} at step {steps} reason={wake_packet['reason']}")
                    if cfg.live:
                        def _bg_turn(wp=wake_packet, wid=wakes):
                            res = _consult(cfg, paths, world_path, wp, use_bwrap=use_bwrap, herdr_session=herdr_session)
                            if res["ok"]:
                                res["reflex"] = promote(paths, wid, make_reflex)
                            return res

                        background.start(_bg_turn)
                    else:
                        done = _consult(cfg, paths, world_path, wake_packet, use_bwrap=use_bwrap, herdr_session=herdr_session)
                        if done["ok"]:
                            promote(paths, wakes)

            if done and adopt(done):
                loop.pending.clear()
                owed = None
                step.update(bet=None, promoted=True)
                new_props = propose(state)
                if new_props is not None:
                    step["bet"] = loop.choose(state, new_props)
                    if step["bet"]:
                        loop.pending[state.get("subject", "")] = step["bet"].copy()

            record = {"by": "hh", "via": "embody", "name": ev_name, "payload": step}
            if not cfg.live:
                hist.append([record])
            act = step["bet"]["act"] if step["bet"] else None
            try:
                world_proc.stdin.write((json.dumps(act) + "\n").encode("utf-8"))
                world_proc.stdin.flush()
            except BrokenPipeError:
                break
            finally:
                if cfg.live:
                    hist.append([record])

            if cfg.max_steps and steps >= cfg.max_steps:
                break
        if background.busy:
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

    return {
        "steps": steps,
        "wakes": wakes - first_wake,
        "promotions": promotions,
        "rejections": rejections,
        "kept": kept_total,
        "missed": missed_total,
        "revision": f"r{revision:03d}",
        "scores": {k: list(v) for k, v in loop.score.items()},
        "world_rc": world_proc.returncode,
        "run_dir": str(paths["root"]),
    }
