"""Run waking minds interactively inside a persistent Herdr tab.

Instead of spawning a silent one-shot `claude -p` subprocess, `--herdr` opens a
live terminal tab so a human can watch tool calls in real time, converse with
the waking mind, and nudge it mid-thought.

When `herdr-app` is available (locally or via a connected `hc` machine such as
a laptop running Herdr.app), the tab is created directly inside the active
Herdr space (`herdr-app do tab.new`) so it appears immediately in the UI;
otherwise it falls back to `hc run --bg`.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ONE_SHOT_FLAGS = {"-p", "--print", "--prompt"}
KNOWN_AGENTS = {"agy", "claude", "codex", "pi", "gemini", "hax"}


def hc_available() -> bool:
    """Return True if the `hc` (herdr-core) CLI is on PATH."""
    return shutil.which("hc") is not None


def interactive_mind_cmd(mind_cmd: list[str]) -> list[str]:
    """Convert a print-mode mind command (e.g. `claude -p`) into an interactive one."""
    if not mind_cmd:
        return []
    prog = Path(mind_cmd[0]).name
    if prog not in KNOWN_AGENTS:
        return list(mind_cmd)
    out = [mind_cmd[0]]
    for arg in mind_cmd[1:]:
        if arg in ONE_SHOT_FLAGS:
            continue
        out.append(arg)
    return out


def _hc_run(args: list[str], *, timeout: float | None = 30.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["hc", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _tab_name(prefix: str, wake_id: int | None = None) -> str:
    clean = "".join(c if (c.isalnum() or c in "-_") else "-" for c in (prefix or "hh").lower()).strip("-_")
    base = (clean or "hh")[:24]
    if wake_id is None:
        return base
    return f"{base[:20]}-w{wake_id:03d}"


def build_herdr_launch_argv(
    *,
    tab_name: str,
    cwd: Path,
    env_vars: dict[str, str],
    mind_cmd: list[str],
    label_where: str,
) -> list[str]:
    """Build the `hc run` argv fallback that starts an interactive agent in a Herdr terminal."""
    cmd = interactive_mind_cmd(mind_cmd)
    env_argv = ["env", *(f"{k}={v}" for k, v in sorted(env_vars.items())), *cmd]
    return [
        "hc",
        "run",
        "--bg",
        "--no-parent",
        "--outlive-parent",
        "--no-notify",
        "--name",
        tab_name,
        "--cwd",
        str(cwd),
        "--label",
        "hh=mind",
        "--label",
        f"where={label_where}",
        "--",
        *env_argv,
    ]


def _herdr_app_exec(app_args: list[str], *, on_machine: str | None = None, timeout: float = 15.0) -> subprocess.CompletedProcess[str]:
    if on_machine:
        # Quote safely via shlex over `hc exec --on <machine>`
        import shlex
        cmd_str = " ".join(shlex.quote(a) for a in ["herdr-app", *app_args])
        return _hc_run(["exec", "--on", on_machine, cmd_str], timeout=timeout)
    return subprocess.run(["herdr-app", *app_args], capture_output=True, text=True, timeout=timeout, check=False)


def _find_herdr_app_target() -> tuple[str | None, str | None]:
    """Locate a running Herdr.app (local or on a connected `hc` machine) and its active/matching space id.

    Returns `(on_machine_or_None, space_id)` or `(None, None)` if no Herdr.app window is reachable.
    """
    candidates: list[str | None] = []
    explicit_machine = os.environ.get("HH_HERDR_APP_MACHINE")
    if explicit_machine is not None:
        candidates.append(explicit_machine or None)
    else:
        if shutil.which("herdr-app"):
            candidates.append(None)
        if hc_available():
            mres = _hc_run(["machine", "ls", "--json"], timeout=8.0)
            if mres.returncode == 0:
                try:
                    for m in json.loads(mres.stdout).get("machines") or []:
                        if m.get("state") == "connected" and m.get("name"):
                            candidates.append(str(m["name"]))
                except ValueError:
                    pass

    explicit_space = os.environ.get("HH_HERDR_SPACE") or ""
    for mach in candidates:
        res = _herdr_app_exec(["ls"], on_machine=mach, timeout=10.0)
        if res.returncode != 0:
            continue
        try:
            data = json.loads(res.stdout)
        except ValueError:
            continue
        spaces = data.get("spaces") or []
        if not spaces:
            continue
        if explicit_space:
            for sp in spaces:
                if sp.get("id") == explicit_space or sp.get("name") == explicit_space:
                    return mach, str(sp["id"])
        # Prefer the active space (or a remote space pointing at this host when running over a laptop).
        for sp in spaces:
            if sp.get("active") and (mach is None or sp.get("machine")):
                return mach, str(sp["id"])
        for sp in spaces:
            if mach is None or sp.get("machine"):
                return mach, str(sp["id"])
    return None, None


def _agent_state(info: dict[str, Any]) -> str:
    """Extract lifecycle state string from `hc get --json` (`status` may be a dict or string)."""
    st = info.get("status")
    if isinstance(st, dict):
        return str(st.get("state") or "")
    return str(st or "")


class HerdrWakeSession:
    """One persistent Herdr tab reused across wakes and gate retries."""

    def __init__(
        self,
        *,
        tab_name: str,
        cwd: Path,
        env_vars: dict[str, str],
        mind_cmd: list[str],
        label_where: str = "hh / mind",
        quiet: bool = False,
    ) -> None:
        self.tab_name = tab_name
        self.cwd = cwd
        self.env_vars = dict(env_vars)
        self.mind_cmd = list(mind_cmd)
        self.label_where = label_where
        self.quiet = quiet
        self.terminal_id: str | None = None
        self.started = False

    @property
    def target(self) -> str:
        return self.terminal_id or self.tab_name

    def _get(self) -> dict[str, Any]:
        res = _hc_run(["get", "--json", self.target], timeout=10.0)
        if res.returncode != 0:
            return {}
        try:
            return json.loads(res.stdout)
        except ValueError:
            return {}

    def alive(self) -> bool:
        if not self.started:
            return False
        info = self._get()
        return bool(info) and info.get("state") == "live"

    def turn_count(self) -> int:
        info = self._get()
        for key in ("turn", "turns"):
            val = info.get(key)
            if isinstance(val, int):
                return val
        agent = info.get("agent") or {}
        if isinstance(agent, dict) and isinstance(agent.get("turn"), int):
            return agent["turn"]
        return 0

    def _find_existing_herdr_app_tab(self, mach: str | None, space_id: str) -> str | None:
        ls = _herdr_app_exec(["ls"], on_machine=mach, timeout=10.0)
        if ls.returncode != 0:
            return None
        try:
            data = json.loads(ls.stdout)
        except ValueError:
            return None
        for sp in data.get("spaces") or []:
            if sp.get("id") != space_id:
                continue
            for tab in reversed(sp.get("tabs") or []):
                if tab.get("name") == self.tab_name and tab.get("terminals"):
                    raw_tid = str(tab["terminals"][0].get("terminal") or "")
                    tid = raw_tid.split("/")[-1] if "/" in raw_tid else raw_tid
                    if tid:
                        return tid
        return None

    def _launch_via_herdr_app(self) -> str | None:
        """Reuse or create a visible tab directly in Herdr.app's active space and return its local `hc` terminal ID."""
        mach, space_id = _find_herdr_app_target()
        if not space_id:
            return None
        existing = self._find_existing_herdr_app_tab(mach, space_id)
        if existing:
            return existing
        cmd = interactive_mind_cmd(self.mind_cmd)
        env_argv = ["env", *(f"{k}={v}" for k, v in sorted(self.env_vars.items())), *cmd]
        payload = json.dumps({
            "space": space_id,
            "name": self.tab_name,
            "folder": str(self.cwd),
            "argv": env_argv,
            "focus": True,
        })
        res = _herdr_app_exec(["do", "tab.new", payload], on_machine=mach, timeout=15.0)
        if res.returncode != 0:
            return None
        for _ in range(20):
            tid = self._find_existing_herdr_app_tab(mach, space_id)
            if tid:
                return tid
            time.sleep(0.25)
        return None

    def _wait_ready(self, *, timeout_s: float) -> tuple[bool, str]:
        """Wait until the interactive agent finishes booting and any startup dialog clears."""
        deadline = None if timeout_s <= 0 else (time.monotonic() + max(15.0, timeout_s))
        warned_blocked = False
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                return False, f"herdr tab {self.target} stayed blocked/unready past timeout"
            info = self._get()
            if info.get("state") == "finished":
                return False, f"herdr tab {self.target} exited during startup"
            status = _agent_state(info)
            if status in ("idle", "done"):
                return True, self.target
            if status == "blocked" and not warned_blocked:
                warned_blocked = True
                if not self.quiet:
                    print(
                        f"[hh] herdr tab {self.target} ({self.tab_name}) is waiting for confirmation in Herdr",
                        file=sys.stderr,
                        flush=True,
                    )
            time.sleep(0.5)

    def ensure_started(self, startup_timeout_s: float = 0.0) -> tuple[bool, str]:
        """Start the Herdr tab if not already alive, and wait until the agent is ready for input."""
        if self.alive():
            return self._wait_ready(timeout_s=startup_timeout_s)
        if not hc_available():
            return False, "hc (herdr-core) not found on PATH"

        # 1. Prefer creating a real visible tab inside Herdr.app's active space.
        tid = self._launch_via_herdr_app()
        if tid:
            self.started = True
            self.terminal_id = tid
            _hc_run(["label", tid, "hh=mind", f"where={self.label_where}"], timeout=10.0)
            return self._wait_ready(timeout_s=startup_timeout_s)

        # 2. Fallback: launch a standalone `hc` terminal.
        argv = build_herdr_launch_argv(
            tab_name=self.tab_name,
            cwd=self.cwd,
            env_vars=self.env_vars,
            mind_cmd=self.mind_cmd,
            label_where=self.label_where,
        )
        res = subprocess.run(argv, capture_output=True, text=True, timeout=30.0, check=False)
        if res.returncode != 0:
            return False, (res.stderr or res.stdout).strip() or f"hc run failed (rc={res.returncode})"
        self.started = True
        try:
            data = json.loads(res.stdout)
            self.terminal_id = data.get("id") or data.get("terminal", {}).get("id") or self.tab_name
        except ValueError:
            first = (res.stdout.strip().split() or [self.tab_name])[0]
            self.terminal_id = first if first.startswith("t") else self.tab_name
        return self._wait_ready(timeout_s=startup_timeout_s)

    def send_and_wait(self, message: str, *, timeout_s: float) -> dict[str, Any]:
        """Deliver a prompt into the live Herdr tab and wait until the turn settles."""
        t0 = time.monotonic()
        send_res = _hc_run(["send", self.target, message], timeout=30.0)
        if send_res.returncode != 0:
            err = (send_res.stderr or send_res.stdout).strip()
            return {"rc": 1, "dur_s": round(time.monotonic() - t0, 2), "err": err}
        time.sleep(0.5)
        return self._wait_settled(t0=t0, timeout_s=timeout_s)

    def wait_next_turn(self, prev_turn: int, *, timeout_s: float) -> dict[str, Any]:
        """Wait quietly for the human + agent to finish another turn in the live Herdr tab."""
        t0 = time.monotonic()
        deadline = None if timeout_s <= 0 else (t0 + timeout_s)
        saw_activity = False
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                return {"rc": 124, "dur_s": round(time.monotonic() - t0, 2), "err": "herdr wait timed out"}
            info = self._get()
            if not info or info.get("state") == "finished":
                return {"rc": 0, "dur_s": round(time.monotonic() - t0, 2), "err": ""}
            status = _agent_state(info)
            turn = self.turn_count()
            if status == "working":
                saw_activity = True
                return self._wait_settled(t0=t0, timeout_s=(0.0 if deadline is None else max(1.0, deadline - time.monotonic())))
            if turn > prev_turn and status in ("idle", "done"):
                return {"rc": 0, "dur_s": round(time.monotonic() - t0, 2), "err": ""}
            if saw_activity and status in ("idle", "done"):
                return {"rc": 0, "dur_s": round(time.monotonic() - t0, 2), "err": ""}
            time.sleep(0.5)

    def _wait_settled(self, *, t0: float, timeout_s: float) -> dict[str, Any]:
        deadline = None if timeout_s <= 0 else (t0 + max(5.0, timeout_s))
        last_status = ""
        while True:
            rem = 120.0 if deadline is None else (deadline - time.monotonic())
            if rem <= 0:
                return {"rc": 124, "dur_s": round(time.monotonic() - t0, 2), "err": f"herdr wake timed out ({last_status or 'working'})"}
            chunk = min(rem, 120.0)
            w = _hc_run(["wait", self.target, "--json", "--timeout", str(int(max(1, chunk)))], timeout=chunk + 15.0)
            if w.returncode == 0:
                try:
                    info = json.loads(w.stdout)
                except ValueError:
                    info = {}
                reason = info.get("reason") or ""
                status = _agent_state(info)
                last_status = f"{status}/{reason}".strip("/")
                if reason == "timeout":
                    continue
                return {"rc": 0, "dur_s": round(time.monotonic() - t0, 2), "err": ""}
            if w.returncode == 11:  # finished/exited
                return {"rc": 0, "dur_s": round(time.monotonic() - t0, 2), "err": ""}
            err = (w.stderr or w.stdout).strip()
            return {"rc": w.returncode, "dur_s": round(time.monotonic() - t0, 2), "err": err}

    def snapshot_output(self, dest: Path, lines: int = 200) -> None:
        res = _hc_run(["read", "--lines", str(lines), self.target], timeout=15.0)
        if res.returncode == 0 and res.stdout:
            with dest.open("ab") as fh:
                fh.write(res.stdout.encode("utf-8", errors="replace"))
                fh.write(b"\n")

    def mark(self, status: str) -> None:
        if self.started:
            _hc_run(["label", self.target, f"hh={status}"], timeout=10.0)


def sync_dir(src: Path, dst: Path) -> None:
    """Mirror `src` into `dst` in place so a persistent agent cwd inside `dst` never unlinks."""
    dst.mkdir(parents=True, exist_ok=True)
    wanted: set[Path] = set()
    for p in src.rglob("*"):
        if "__pycache__" in p.parts or p.suffix == ".pyc":
            continue
        rel = p.relative_to(src)
        wanted.add(rel)
        target = dst / rel
        if p.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif p.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, target)
    for p in sorted(dst.rglob("*"), reverse=True):
        rel = p.relative_to(dst)
        if rel not in wanted:
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)


def make_herdr_session(cfg, paths: dict[str, Path], pkg_root: Path) -> HerdrWakeSession | None:
    if not (cfg.herdr and cfg.mind_cmd):
        return None
    prefix = cfg.herdr_name or paths["root"].name
    return HerdrWakeSession(
        tab_name=_tab_name(prefix),
        cwd=paths["try"],
        env_vars={
            "SELF_HOME": str(paths["state"]),
            "HH_WORK": str(paths["try"]),
            "HH_STATE": str(paths["state"]),
            "HH_HISTORY": str(paths["history"]),
            "PYTHONPATH": f"{pkg_root}:{paths['try']}"
            + (f":{os.environ['PYTHONPATH']}" if os.environ.get("PYTHONPATH") else ""),
        },
        mind_cmd=cfg.mind_cmd,
        label_where=f"embody / {_tab_name(prefix)}",
        quiet=cfg.quiet,
    )


def consult_herdr(
    cfg,
    paths: dict[str, Path],
    wake_packet: dict,
    *,
    session: HerdrWakeSession,
    max_attempts: int,
    build_prompt,
    body_files,
    gate_fn,
) -> dict[str, Any]:
    """Run a wake (and any human conversation / gate retries) interactively in a persistent Herdr tab."""
    wake_id = wake_packet["wake"]
    wake_rel = f"wake_{wake_id:04d}.json"
    prompt_path = paths["history"] / f"wake_{wake_id:04d}.prompt.md"
    out_path = paths["history"] / f"wake_{wake_id:04d}.out"
    now_wall = time.time()
    constraints = {
        "started_at": round(now_wall, 1),
        "deadline_at": round(now_wall + cfg.mind_timeout_s, 1) if cfg.mind_timeout_s > 0 else None,
        "timeout_s": cfg.mind_timeout_s if cfg.mind_timeout_s > 0 else None,
        "attempt": 1,
        "max_attempts": max_attempts,
        "reflex_timeout_s": cfg.reflex_timeout_s,
        "max_wakes": cfg.max_wakes or None,
        "max_steps": cfg.max_steps or None,
    }
    full_packet = {**wake_packet, "constraints": constraints}
    (paths["history"] / wake_rel).write_text(json.dumps(full_packet, indent=2) + "\n", encoding="utf-8")
    prompt_text = build_prompt(wake_id, full_packet, str(paths["try"]), str(paths["history"] / wake_rel))
    prompt_path.write_text(prompt_text, encoding="utf-8")

    was_alive = session.alive()
    started, info = session.ensure_started()
    if not started:
        return {"rc": 1, "dur_s": 0.0, "err": info, "ok": False, "msg": f"REJECTED: {info}"}

    if not was_alive:
        initial_msg = (
            f"Hypothesis Harness Wake #{wake_id} (reason={wake_packet['reason']}). "
            f"Read the full wake brief at {prompt_path}. "
            f"Editable workspace: {paths['try']} (`propose.py`). Durable self log: SELF_HOME={paths['state']}. "
            f"When you edit `propose.py` and finish your turn, `hh` gates and promotes it automatically."
        )
    else:
        st_json = json.dumps(wake_packet["state"])
        res_json = json.dumps(wake_packet.get("result"))
        initial_msg = (
            f"Hypothesis Harness Wake #{wake_id} (reason={wake_packet['reason']}, result={res_json}). "
            f"State: {st_json[:1200]}. Full brief: {prompt_path}. "
            f"`{paths['try']}` is synced to the live body; edit `propose.py` when ready to promote."
        )

    session.mark(f"wake-{wake_id:03d}")
    spent = 0.0
    rejections = 0
    done = session.send_and_wait(initial_msg, timeout_s=cfg.mind_timeout_s)
    spent += done["dur_s"]
    session.snapshot_output(out_path)
    ok, msg = False, "REJECTED: no attempt ran"

    while True:
        if done["rc"]:
            ok, msg = False, f"REJECTED: incomplete mind turn (rc={done['rc']})"
            break

        if body_files(paths["try"]) == body_files(paths["body"]):
            if not session.alive():
                ok, msg = False, "REJECTED: the mind left the body unchanged"
                break
            session.mark("waiting")
            rem = 0.0 if cfg.mind_timeout_s <= 0 else max(1.0, cfg.mind_timeout_s - spent)
            if cfg.mind_timeout_s > 0 and spent >= cfg.mind_timeout_s:
                ok, msg = False, "REJECTED: timed out waiting for an edit"
                break
            done = session.wait_next_turn(session.turn_count(), timeout_s=rem)
            spent += done["dur_s"]
            session.snapshot_output(out_path)
            continue

        ok, msg = gate_fn()
        if ok:
            break
        rejections += 1
        if rejections >= max_attempts or not session.alive():
            break
        rem = 0.0 if cfg.mind_timeout_s <= 0 else max(1.0, cfg.mind_timeout_s - spent)
        done = session.send_and_wait(
            f"Gate rejected edit ({rejections}/{max_attempts}):\n{msg}\n"
            f"Your edits are still in {paths['try']}. Fix it and finish your turn.",
            timeout_s=rem,
        )
        spent += done["dur_s"]
        session.snapshot_output(out_path)

    session.mark("promoted" if ok else "rejected")
    return {**done, "ok": ok, "msg": msg, "dur_s": round(spent, 2), "herdr_tab": session.target}

