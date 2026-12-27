"""Process & sandbox launch helpers for world and mind subprocesses."""
from __future__ import annotations

import codecs
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import IO, Any

from .sandbox import mind_sandbox, world_sandbox


def spawn_process(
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


def kill_group(proc: subprocess.Popen) -> None:
    """Kill a mind started in its own session, along with anything it spawned."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def absolute_file_args(cmd: list[str]) -> list[str]:
    """Make relative file paths absolute, since an unsandboxed mind starts in `try/`."""
    out = []
    for idx, arg in enumerate(cmd):
        is_path = os.path.sep in arg if idx == 0 else not arg.startswith("-")
        out.append(str(Path(arg).absolute()) if is_path and Path(arg).is_file() else arg)
    return out


def drain_stderr(stream: IO[bytes], quiet: bool) -> None:
    """Forward world stderr as it arrives; an unread pipe would block the world."""
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    while chunk := stream.read1(65536):
        if not quiet:
            sys.stderr.write(decoder.decode(chunk))
            sys.stderr.flush()


def spawn_world(cfg, world_path: Path, pkg_root: Path, *, use_bwrap: bool) -> subprocess.Popen:
    if use_bwrap and not cfg.trusted_world:
        w_cmd, w_fds = world_sandbox(
            world_path,
            pkg_root,
            python_exe=cfg.world_python,
            share_net=cfg.world_net,
            gpu=cfg.world_gpu,
            extra_ro=cfg.world_ro,
            extra_overlays=cfg.world_overlays,
            extra_env=dict(cfg.world_env),
        )
        return spawn_process(w_cmd, w_fds)
    w_env = dict(os.environ)
    for k, v in cfg.world_env:
        w_env[k] = v
    w_env["PYTHONPATH"] = f"{pkg_root}:{world_path.parent}" + (
        f":{w_env['PYTHONPATH']}" if w_env.get("PYTHONPATH") else ""
    )
    return spawn_process(
        [cfg.world_python, "-u", str(world_path)],
        [],
        cwd=world_path.parent,
        env=w_env,
    )


def run_mind(
    cfg,
    paths: dict[str, Path],
    world_path: Path,
    pkg_root: Path,
    *,
    wake_id: int,
    wake_rel: str,
    prompt: str,
    constraint_env: dict[str, str],
    append_logs: bool,
    use_bwrap: bool,
) -> dict[str, Any]:
    """Run the mind command once on `try/` and return exit code, duration, and last stderr line."""
    mode = "ab" if append_logs else "wb"
    out = (paths["history"] / f"wake_{wake_id:04d}.out").open(mode)
    err = (paths["history"] / f"wake_{wake_id:04d}.err").open(mode)
    t0 = time.monotonic()
    if use_bwrap:
        m_cmd, m_fds = mind_sandbox(
            cfg.mind_cmd,
            work_dir=paths["try"],
            state_dir=paths["state"],
            history_dir=paths["history"],
            hh_pkg_root=pkg_root,
            wake_file_rel=wake_rel,
            world_dir=world_path.parent if cfg.expose_world else None,
            extra_env=constraint_env,
        )
        m_proc = spawn_process(m_cmd, m_fds, stdout=out, stderr=err, new_session=True)
    else:
        m_env = dict(os.environ)
        m_env.update(
            {
                "SELF_HOME": str(paths["state"]),
                "HH_WORK": str(paths["try"]),
                "HH_STATE": str(paths["state"]),
                "HH_HISTORY": str(paths["history"]),
                "HH_WAKE_FILE": str(paths["history"] / wake_rel),
                "PYTHONPATH": f"{pkg_root}:{paths['try']}"
                + (f":{m_env['PYTHONPATH']}" if m_env.get("PYTHONPATH") else ""),
                **constraint_env,
            }
        )
        m_proc = spawn_process(
            absolute_file_args(cfg.mind_cmd),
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
        kill_group(m_proc)
        m_proc.wait()
        out.close()
        err.close()

    err_tail = Path(err.name).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:]
    return {"rc": m_rc, "dur_s": round(time.monotonic() - t0, 2), "err": " ".join(err_tail)}
