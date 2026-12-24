"""Core Hypothesis Harness runner: world <-> embody.Loop <-> bwrap mind -> atomic gate."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import py_compile
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .embody import Loop
from .sandbox import BwrapBuilder, bwrap_available, mind_sandbox, world_sandbox
from .store import open_self

HH_PKG_ROOT = Path(__file__).resolve().parent.parent
EMBODY_SRC = Path(__file__).resolve().parent / "embody.py"
SELF_SRC = Path(__file__).resolve().parent / "self.py"

STARTER_PROPOSE = '''"""Starter reflex: returns no bets, so the first observation wakes the mind.

Edit this file (and add helper modules or compiled C libs alongside it) so
`propose(state)` returns a dict of falsifiable hypotheses:

    {
        "hypothesis_id": {
            "act": <JSON-serializable action sent to world.py>,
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


@dataclass
class RunConfig:
    world: Path
    mind_cmd: list[str]
    run_dir: Path
    max_steps: int = 0
    max_wakes: int = 0
    mind_timeout_s: float = 300.0
    use_bwrap: bool = True
    world_net: bool = False
    world_gpu: bool = False
    world_python: str = sys.executable
    world_ro: tuple[tuple[Path, str], ...] = ()
    world_overlays: tuple[tuple[Path, str], ...] = ()
    world_env: tuple[tuple[str, str], ...] = ()
    expose_world: bool = False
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
    # Seed immutable kernels & starter propose.py on first run
    for src, name in ((EMBODY_SRC, "embody.py"), (SELF_SRC, "self.py")):
        dst = paths["body"] / name
        if not dst.exists():
            shutil.copy2(src, dst)
    propose_py = paths["body"] / "propose.py"
    if not propose_py.exists():
        propose_py.write_text(STARTER_PROPOSE, encoding="utf-8")
    return paths


def _load_propose_fn(body_dir: Path):
    """Load `propose(state)` from `body_dir/propose.py` cleanly."""
    propose_path = body_dir / "propose.py"
    if not propose_path.is_file():
        raise FileNotFoundError(f"missing {propose_path}")
    mod_name = f"_hh_body_propose_{int(time.time() * 1e6)}"
    spec = importlib.util.spec_from_file_location(mod_name, str(propose_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {propose_path}")
    mod = importlib.util.module_from_spec(spec)
    old_path = list(sys.path)
    sys.path.insert(0, str(body_dir))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = old_path
    fn = getattr(mod, "propose", None)
    if not callable(fn):
        raise AttributeError("body/propose.py must define a callable `propose(state)`")
    return fn


def _validate_proposals(proposals: Any) -> None:
    if proposals is None:
        return
    if not isinstance(proposals, dict):
        raise ValueError(f"propose(state) must return dict or None, got {type(proposals).__name__}")
    for key, p in proposals.items():
        if not isinstance(p, dict):
            raise ValueError(f"{key}: proposal must be a dict")
        if not isinstance(p.get("expect"), dict) or not p["expect"] or p.get("act") is None:
            raise ValueError(f"{key}: need non-null `act` and non-empty dict `expect`")
        within = p.get("within", 1)
        want = p.get("want", 1)
        if type(within) is not int or within < 1 or not (0 <= want <= 1):
            raise ValueError(f"{key}: invalid within={within!r} or want={want!r}")


def _gate_and_promote(
    try_dir: Path,
    body_dir: Path,
    sample_state: dict,
    *,
    embody_sha: str,
    self_sha: str,
    use_bwrap: bool = False,
) -> tuple[bool, str]:
    """Verify immutability, syntax, and dry-run output before atomically promoting try/ -> body/."""
    for fname, expected_sha in (("embody.py", embody_sha), ("self.py", self_sha)):
        p = try_dir / fname
        if not p.is_file() or _sha256(p) != expected_sha:
            return False, f"REJECTED: {fname} was modified or removed (immutable kernel)"

    if not (try_dir / "propose.py").is_file():
        return False, "REJECTED: propose.py is missing"

    for pyf in sorted(try_dir.rglob("*.py")):
        if "__pycache__" in pyf.parts:
            continue
        try:
            py_compile.compile(str(pyf), doraise=True)
        except py_compile.PyCompileError as exc:
            return False, f"REJECTED syntax error in {pyf.relative_to(try_dir)}: {exc}"

    # Dry-run propose(sample_state) in a fresh isolated subprocess (bwrap networkless when available)
    probe = (
        "import importlib.util, json, sys; "
        "sys.path.insert(0, sys.argv[1]); "
        "spec = importlib.util.spec_from_file_location('p', sys.argv[1] + '/propose.py'); "
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
        "out = m.propose(json.loads(sys.argv[2])); "
        "print(json.dumps(out))"
    )
    if use_bwrap:
        py_cmd = str(Path(sys.executable).absolute())
        g_cmd, g_fds = (
            BwrapBuilder(hostname="hh-gate")
            .net(False)
            .tmpfs("/home")
            .mount_toolchain(py_cmd)
            .ro(try_dir, "/try")
            .ro(HH_PKG_ROOT, "/opt/hh")
            .chdir("/try")
            .env("HOME", "/tmp")
            .env("PYTHONPATH", "/opt/hh:/try")
            .build([py_cmd, "-c", probe, "/try", json.dumps(sample_state)])
        )
        try:
            res = subprocess.run(
                g_cmd,
                pass_fds=tuple(g_fds),
                capture_output=True,
                text=True,
                timeout=10,
            )
        finally:
            for fd in g_fds:
                try:
                    os.close(fd)
                except OSError:
                    pass
    else:
        res = subprocess.run(
            [sys.executable, "-c", probe, str(try_dir), json.dumps(sample_state)],
            capture_output=True,
            text=True,
            timeout=10,
        )
    if res.returncode != 0:
        err = (res.stderr or res.stdout).strip().splitlines()[-1:]
        return False, f"REJECTED dry-run crash: {' '.join(err)}"
    try:
        proposals = json.loads(res.stdout)
        _validate_proposals(proposals)
    except Exception as exc:
        return False, f"REJECTED invalid proposals: {exc}"

    # Atomic directory swap: copy try_dir -> body_stage -> swap
    stage = body_dir.parent / f".body_stage_{int(time.time() * 1e6)}"
    backup = body_dir.parent / f".body_prev_{int(time.time() * 1e6)}"
    shutil.copytree(try_dir, stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    os.replace(body_dir, backup)
    try:
        os.replace(stage, body_dir)
    except Exception:
        os.replace(backup, body_dir)
        raise
    shutil.rmtree(backup, ignore_errors=True)
    return True, "ok"


def _build_wake_prompt(wake_id: int, wake_packet: dict, work_path: str, wake_path: str) -> str:
    reason = wake_packet["reason"]
    state = json.dumps(wake_packet["state"])
    result = json.dumps(wake_packet.get("result"))
    tail = "\n".join(json.dumps(e, separators=(",", ":")) for e in wake_packet.get("recent", [])[-12:])
    return (
        f"# Hypothesis Harness Wake #{wake_id}\n\n"
        f"- **Wake reason:** `{reason}` (`empty` = no reflex proposed a bet; `miss` = a staked hypothesis was falsified)\n"
        f"- **Current state:** `{state}`\n"
        f"- **Falsified bet result:** `{result}`\n"
        f"- **Workspace (editable):** `{work_path}` (`propose.py` + any helper modules you add; `embody.py` and `self.py` are immutable)\n"
        f"- **Full wake packet:** `{wake_path}`\n\n"
        f"## Recent trace\n```jsonl\n{tail}\n```\n\n"
        "## Task\n"
        "Inspect the failure or missing coverage, then update `propose.py` in your workspace so `propose(state)` "
        "returns falsifiable hypotheses `{id: {act, expect, within?, want?, until?, void?}}` that handle this state "
        "(or returns `None` if the goal is already satisfied). Your edits are validated and promoted atomically when you exit.\n"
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
            text=False,
        )
    finally:
        for fd in pass_fds:
            try:
                os.close(fd)
            except OSError:
                pass


def run_harness(cfg: RunConfig) -> dict[str, Any]:
    """Run the full hypothesis harness loop and return a summary dict."""
    world_path = cfg.world.resolve()
    if not world_path.is_file():
        raise FileNotFoundError(f"world not found: {world_path}")

    use_bwrap = cfg.use_bwrap and bwrap_available()
    if cfg.use_bwrap and not use_bwrap and not cfg.quiet:
        print("[hh] note: bwrap not available on this host; running unsandboxed", file=sys.stderr)

    paths = _init_run_dir(cfg.run_dir.resolve())
    embody_sha = _sha256(EMBODY_SRC)
    self_sha = _sha256(SELF_SRC)

    me, hist = open_self(paths["state"], by="hh")
    loop = Loop()
    with hist.path.open("r", encoding="utf-8") as fh:
        loop.replay(fh)

    propose_fn = _load_propose_fn(paths["body"])

    # Launch world process (isolated via bwrap with --unshare-net by default)
    if use_bwrap:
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

    steps = 0
    wakes = 0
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
        f"sandbox={'bwrap' if use_bwrap else 'off'} rev=r{revision:03d}"
    )

    try:
        assert world_proc.stdout is not None and world_proc.stdin is not None
        for raw_line in world_proc.stdout:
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

            step = loop.tick(state, propose_fn)
            if step["result"]:
                if step["result"]["kept"]:
                    kept_total += 1
                else:
                    missed_total += 1

            ev_name = "embody.wake" if step["wake"] else "embody.step"

            if step["wake"] and cfg.mind_cmd:
                if cfg.max_wakes and wakes >= cfg.max_wakes:
                    log(f"max wakes ({cfg.max_wakes}) reached; continuing without waking mind")
                else:
                    wakes += 1
                    wake_rel = f"wake_{wakes:04d}.json"
                    wake_packet = {
                        "wake": wakes,
                        "step": steps,
                        "revision": f"r{revision:03d}",
                        "reason": step["wake"],
                        "state": state,
                        "result": step["result"],
                        "scores": {k: list(v) for k, v in loop.score.items()},
                        "body_files": sorted(p.name for p in paths["body"].iterdir() if p.is_file()),
                        "recent": hist.tail(25),
                    }
                    (paths["history"] / wake_rel).write_text(
                        json.dumps(wake_packet, indent=2) + "\n", encoding="utf-8"
                    )
                    log(
                        f"wake #{wakes} at step {steps} reason={step['wake']} "
                        f"state={json.dumps(state)} -> invoking {' '.join(cfg.mind_cmd)}"
                    )

                    # Prepare fresh writable try/ copy of body/
                    if paths["try"].exists():
                        shutil.rmtree(paths["try"])
                    shutil.copytree(
                        paths["body"],
                        paths["try"],
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                    )

                    work_in_mind = "/work" if use_bwrap else str(paths["try"])
                    wake_in_mind = f"/history/{wake_rel}" if use_bwrap else str(paths["history"] / wake_rel)
                    prompt = _build_wake_prompt(wakes, wake_packet, work_in_mind, wake_in_mind)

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
                        )
                        m_proc = _spawn_process(m_cmd, m_fds)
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
                            }
                        )
                        m_proc = _spawn_process(cfg.mind_cmd, [], cwd=paths["try"], env=m_env)

                    try:
                        m_out, m_err = m_proc.communicate(prompt.encode("utf-8"), timeout=cfg.mind_timeout_s)
                        m_rc = m_proc.returncode
                    except subprocess.TimeoutExpired:
                        m_proc.kill()
                        m_out, m_err = m_proc.communicate()
                        m_rc = 124
                    dur_s = round(time.monotonic() - t0, 2)

                    (paths["history"] / f"wake_{wakes:04d}.out").write_bytes(m_out or b"")
                    (paths["history"] / f"wake_{wakes:04d}.err").write_bytes(m_err or b"")

                    ok, msg = _gate_and_promote(
                        paths["try"],
                        paths["body"],
                        state,
                        embody_sha=embody_sha,
                        self_sha=self_sha,
                        use_bwrap=use_bwrap,
                    )
                    if ok:
                        revision += 1
                        promotions += 1
                        propose_fn = _load_propose_fn(paths["body"])
                        me.hear(
                            {
                                "name": "body.promoted",
                                "payload": {
                                    "wake": wakes,
                                    "revision": f"r{revision:03d}",
                                    "rc": m_rc,
                                    "dur_s": dur_s,
                                },
                            },
                            via="gate",
                        )
                        log(f"promoted r{revision:03d} (mind rc={m_rc} in {dur_s}s)")
                        # Replace any stale bet proposed by the old reflex on this waking tick
                        subject = state.get("subject", "")
                        if step["bet"] is not None:
                            loop.pending.pop(subject, None)
                            step["bet"] = None
                        if subject not in loop.pending:
                            new_props = propose_fn(state)
                            if new_props is not None:
                                new_bet = loop.choose(state, new_props)
                                if new_bet:
                                    loop.pending[subject] = new_bet.copy()
                                    step["bet"] = new_bet
                    else:
                        rejections += 1
                        me.hear(
                            {
                                "name": "body.rejected",
                                "payload": {"wake": wakes, "reason": msg, "rc": m_rc, "dur_s": dur_s},
                            },
                            via="gate",
                        )
                        log(f"gate {msg} (mind rc={m_rc} in {dur_s}s)")

            me.hear({"name": ev_name, "payload": step}, via="embody")

            act = step["bet"]["act"] if step["bet"] else None
            try:
                world_proc.stdin.write((json.dumps(act) + "\n").encode("utf-8"))
                world_proc.stdin.flush()
            except BrokenPipeError:
                break

            if cfg.max_steps and steps >= cfg.max_steps:
                break
    finally:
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

    w_err = b""
    if world_proc.stderr:
        try:
            w_err = world_proc.stderr.read()
        except OSError:
            pass
        finally:
            try:
                world_proc.stderr.close()
            except OSError:
                pass
    if w_err and not cfg.quiet:
        sys.stderr.write(w_err.decode("utf-8", errors="replace"))

    world_rc = world_proc.returncode
    summary = {
        "steps": steps,
        "wakes": wakes,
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
        f"wakes={wakes} promoted={promotions} rev=r{revision:03d}"
    )
    return summary
