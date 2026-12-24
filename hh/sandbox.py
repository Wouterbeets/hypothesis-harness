"""Bubblewrap (`bwrap`) World Builder and Mind Jail.

Provides a composable builder for running untrusted/isolated worlds and
coding-agent minds inside Linux user-namespace sandboxes, with automatic
handling of distro filesystem layouts, Python virtualenvs, GPU/EGL devices,
tmpfs overlays, non-/usr toolchains, and safe memfd credential projection.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Iterable

NVIDIA_DEVS = (
    "/dev/nvidia0",
    "/dev/nvidiactl",
    "/dev/nvidia-uvm",
    "/dev/nvidia-uvm-tools",
    "/dev/nvidia-modeset",
    "/dev/nvidia-caps",
    "/dev/dri",
)


def bwrap_available() -> bool:
    """Return True if `bwrap` exists on PATH and this is Linux."""
    return sys.platform.startswith("linux") and shutil.which("bwrap") is not None


class BwrapBuilder:
    """Fluent builder for bubblewrap (`bwrap`) command lines."""

    def __init__(self, hostname: str = "hh-sandbox"):
        self._hostname = hostname
        self._share_net = False
        self._gpu = False
        self._ro_binds: list[tuple[str, str]] = []
        self._rw_binds: list[tuple[str, str]] = []
        self._overlays: list[tuple[str, str]] = []
        self._tmpfs: list[str] = ["/dev/shm", "/tmp"]
        self._dirs: list[str] = []
        self._memfds: list[tuple[str, bytes, int]] = []
        self._env: dict[str, str] = {
            "TERM": "dumb",
            "LANG": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        self._chdir: str = "/"
        self._seen_ro: set[tuple[str, str]] = set()
        self._seen_rw: set[tuple[str, str]] = set()
        self._seen_ov: set[tuple[str, str]] = set()

    def net(self, allow: bool) -> "BwrapBuilder":
        self._share_net = bool(allow)
        return self

    def gpu(self, allow: bool) -> "BwrapBuilder":
        self._gpu = bool(allow)
        return self

    def ro(self, src: str | Path, dst: str | Path | None = None) -> "BwrapBuilder":
        s = str(Path(src).resolve())
        d = str(dst) if dst is not None else s
        if Path(s).exists() and (s, d) not in self._seen_ro:
            self._seen_ro.add((s, d))
            self._ro_binds.append((s, d))
        return self

    def rw(self, src: str | Path, dst: str | Path | None = None) -> "BwrapBuilder":
        s = str(Path(src).resolve())
        d = str(dst) if dst is not None else s
        if (s, d) not in self._seen_rw:
            self._seen_rw.add((s, d))
            self._rw_binds.append((s, d))
        return self

    def overlay(self, src: str | Path, dst: str | Path | None = None) -> "BwrapBuilder":
        """Mount `src` read-only with an ephemeral writable tmpfs overlay at `dst`."""
        s = str(Path(src).resolve())
        d = str(dst) if dst is not None else s
        if Path(s).is_dir() and (s, d) not in self._seen_ov:
            self._seen_ov.add((s, d))
            self._overlays.append((s, d))
        return self

    def tmpfs(self, dst: str) -> "BwrapBuilder":
        if dst not in self._tmpfs:
            self._tmpfs.append(dst)
        return self

    def mkdir(self, dst: str) -> "BwrapBuilder":
        if dst not in self._dirs:
            self._dirs.append(dst)
        return self

    def memfd_file(self, dst: str, content: bytes, perms: int = 0o600) -> "BwrapBuilder":
        self._memfds.append((dst, content, perms))
        return self

    def env(self, key: str, value: str) -> "BwrapBuilder":
        self._env[key] = value
        return self

    def chdir(self, dst: str | Path) -> "BwrapBuilder":
        self._chdir = str(dst)
        return self

    def mount_toolchain(self, executable: str | Path) -> "BwrapBuilder":
        """Read-only bind a host executable's toolchain root (and venv, if applicable)."""
        raw = str(executable)
        found = raw if os.path.sep in raw else (shutil.which(raw) or raw)
        p = Path(found)
        if not p.exists():
            return self
        # Detect virtualenv (e.g. .venv/bin/python -> pyvenv.cfg in parent.parent)
        venv_root = p.parent.parent
        if (venv_root / "pyvenv.cfg").is_file():
            self.ro(venv_root, venv_root)
        for candidate in (p, p.resolve()):
            parts = candidate.parts
            if len(parts) < 2 or parts[1] in ("usr", "bin", "sbin", "lib", "lib64"):
                continue
            root = _toolchain_root(candidate)
            self.ro(root, root)
        return self

    def _base_os_args(self) -> list[str]:
        args: list[str] = [
            "bwrap",
            "--die-with-parent",
            "--unshare-all",
            "--hostname",
            self._hostname,
        ]
        if self._share_net:
            args.append("--share-net")
        args += ["--ro-bind", "/usr", "/usr"]
        args += ["--ro-bind", "/etc", "/etc"]
        for top in ("/bin", "/sbin", "/lib", "/lib64"):
            p = Path(top)
            if p.is_symlink():
                args += ["--symlink", os.readlink(p), top]
            elif p.is_dir():
                args += ["--ro-bind", top, top]
        if self._gpu and Path("/sys").is_dir():
            args += ["--ro-bind", "/sys", "/sys"]
        args += ["--proc", "/proc", "--dev", "/dev"]
        if self._gpu:
            for dev in NVIDIA_DEVS:
                if os.path.exists(dev):
                    args += ["--dev-bind", dev, dev]
        if self._share_net and Path("/run/systemd/resolve").exists():
            args += ["--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve"]
        for t in self._tmpfs:
            args += ["--tmpfs", t]
        for d in self._dirs:
            args += ["--dir", d]
        return args

    def build(self, cmd: list[str]) -> tuple[list[str], list[int]]:
        """Compile to `(argv, pass_fds)`. Caller MUST close returned `pass_fds` after spawn."""
        argv = self._base_os_args()
        for src, dst in self._ro_binds:
            argv += ["--ro-bind", src, dst]
        for src, dst in self._overlays:
            argv += ["--overlay-src", src, "--tmp-overlay", dst]
        for src, dst in self._rw_binds:
            argv += ["--bind", src, dst]

        pass_fds: list[int] = []
        for idx, (dst, data, perms) in enumerate(self._memfds):
            fd = os.memfd_create(f"hh-memfd-{idx}")
            os.write(fd, data)
            os.lseek(fd, 0, 0)
            pass_fds.append(fd)
            parent = str(Path(dst).parent)
            argv += ["--dir", parent, "--perms", f"{perms:04o}", "--file", str(fd), dst]

        argv += ["--chdir", self._chdir, "--clearenv"]
        for k, v in self._env.items():
            argv += ["--setenv", k, v]
        argv.append("--")
        argv.extend(cmd)
        return argv, pass_fds


def _toolchain_root(p: Path) -> Path:
    """Pick the narrowest safe read-only root containing an executable outside /usr."""
    home = Path.home().resolve()
    try:
        rel = p.relative_to(home)
        parts = rel.parts
        if len(parts) >= 3 and parts[0] == ".local" and parts[1] in ("share", "opt", "bin", "lib"):
            return home / parts[0] / parts[1] / parts[2]
        if len(parts) >= 2 and parts[0] in (".venv", ".pyenv", ".nvm", ".cargo", ".npm-global"):
            return home / parts[0]
        if len(parts) >= 2:
            return home / parts[0] / parts[1]
    except ValueError:
        pass
    if len(p.parts) >= 3:
        return Path(p.parts[0]) / p.parts[1] / p.parts[2]
    return p.parent


def _host_path_with(executables: Iterable[str | Path]) -> str:
    dirs: list[str] = []
    for exe in executables:
        found = str(exe) if os.path.sep in str(exe) else (shutil.which(str(exe)) or "")
        if found:
            for d in (str(Path(found).parent), str(Path(found).resolve().parent)):
                if d not in dirs:
                    dirs.append(d)
    for std in ("/usr/local/bin", "/usr/bin", "/bin"):
        if std not in dirs:
            dirs.append(std)
    return ":".join(dirs)


def _resolve_python_cmd(python_exe: str | Path) -> str:
    """Keep virtualenv python path unresolved so `pyvenv.cfg` and site-packages work."""
    p = Path(python_exe)
    if (p.parent.parent / "pyvenv.cfg").is_file():
        return str(p.absolute())
    return str(p.resolve())


def _resolve_mind_executable(exe: str) -> str:
    """Resolve mind CLI binary, skipping thin account-dispatcher shell wrappers if present."""
    if os.path.sep in exe:
        return str(Path(exe).resolve())
    found = shutil.which(exe)
    if not found:
        return exe
    p = Path(found)
    try:
        head = p.read_bytes()[:256]
        if head.startswith(b"#!") and b"omarchy-agent-account-exec" in head:
            # Search PATH skipping this dispatcher directory
            skip_dir = str(p.parent)
            filtered = os.pathsep.join(
                d for d in os.environ.get("PATH", "").split(os.pathsep) if d and d != skip_dir
            )
            real = shutil.which(exe, path=filtered)
            if real:
                return str(Path(real).resolve())
    except OSError:
        pass
    return found


def world_sandbox(
    world_path: Path,
    hh_pkg_root: Path,
    *,
    python_exe: str = sys.executable,
    share_net: bool = False,
    gpu: bool = False,
    extra_ro: Iterable[tuple[Path, str]] = (),
    extra_overlays: Iterable[tuple[Path, str]] = (),
    extra_env: dict[str, str] | None = None,
) -> tuple[list[str], list[int]]:
    """Build an isolated `bwrap` command to run `world.py` (network OFF by default)."""
    world_path = world_path.resolve()
    py_cmd = _resolve_python_cmd(python_exe)
    b = (
        BwrapBuilder(hostname="hh-world")
        .net(share_net)
        .gpu(gpu)
        .tmpfs("/home")
        .mount_toolchain(py_cmd)
        .ro(world_path.parent, "/world")
        .ro(hh_pkg_root, "/opt/hh")
        .chdir("/world")
        .env("HOME", "/tmp")
        .env("PYTHONPATH", "/opt/hh:/world")
        .env("PATH", _host_path_with([py_cmd]))
    )
    for src, dst in extra_ro:
        b.ro(src, dst)
    for src, dst in extra_overlays:
        b.overlay(src, dst)
    if extra_env:
        for k, v in extra_env.items():
            if k == "PYTHONPATH":
                b.env(k, f"/opt/hh:/world:{v}")
            else:
                b.env(k, v)
    cmd = [py_cmd, "-u", f"/world/{world_path.name}"]
    return b.build(cmd)


def reflex_sandbox(
    body_dir: Path, pkg_dir: Path, *, python_exe: str = sys.executable
) -> tuple[list[str], list[int]]:
    """Build the jail for mind-written `propose.py`: no network, read-only, no credentials.

    The body is mounted at `/work`, the same path the mind saw while writing it.
    """
    py_cmd = _resolve_python_cmd(python_exe)
    return (
        BwrapBuilder(hostname="hh-reflex")
        .tmpfs("/home")
        .mount_toolchain(py_cmd)
        .ro(pkg_dir, "/opt/hh/hh")
        .ro(body_dir, "/work")
        .chdir("/work")
        .env("HOME", "/tmp")
        .env("PYTHONPATH", "/work:/opt/hh")
        .env("PATH", _host_path_with([py_cmd]))
        .build([py_cmd, "-u", "/opt/hh/hh/reflex_worker.py", "/work"])
    )


_DEFAULT_PASSTHROUGH_ENV = (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "OPENROUTER_API_KEY",
    "DEEPSEEK_API_KEY",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "AWS_REGION",
    "CLAUDE_CODE_USE_BEDROCK",
)


def mind_sandbox(
    mind_cmd: list[str],
    *,
    work_dir: Path,
    state_dir: Path,
    history_dir: Path,
    hh_pkg_root: Path,
    wake_file_rel: str,
    world_dir: Path | None = None,
    python_exe: str = sys.executable,
    share_net: bool = True,
    extra_env: dict[str, str] | None = None,
) -> tuple[list[str], list[int]]:
    """Build an isolated `bwrap` jail for a coding-agent mind (`claude -p`, `codex`, etc.).

    - Writable `/work` (staging copy of the body)
    - Read-only `/state` (append-only `events.jsonl`) and `/history` (wake packets)
    - Optional read-only `/world` only if explicitly requested
    - Access-only Claude OAuth projection via memfd (strips refreshToken) if running `claude`
    """
    exe = mind_cmd[0]
    resolved_exe = _resolve_mind_executable(exe)
    py_cmd = _resolve_python_cmd(python_exe)
    b = (
        BwrapBuilder(hostname="hh-mind")
        .net(share_net)
        .tmpfs("/home")
        .mkdir("/home/agent")
        .mount_toolchain(py_cmd)
        .mount_toolchain(resolved_exe)
        .ro(hh_pkg_root, "/opt/hh")
        .ro(state_dir, "/state")
        .ro(history_dir, "/history")
        .rw(work_dir, "/work")
        .chdir("/work")
        .env("HOME", "/home/agent")
        .env("USER", "agent")
        .env("SELF_HOME", "/state")
        .env("HH_WORK", "/work")
        .env("HH_STATE", "/state")
        .env("HH_HISTORY", "/history")
        .env("HH_WAKE_FILE", f"/history/{wake_file_rel}")
        .env("PYTHONPATH", "/opt/hh:/work")
        .env("PATH", _host_path_with([resolved_exe, py_cmd]))
        .env("DISABLE_AUTOUPDATER", "1")
        .env("DISABLE_INSTALLATION_CHECKS", "1")
        .env("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1")
        .env("ENABLE_CLAUDEAI_MCP_SERVERS", "false")
    )
    if world_dir is not None:
        b.ro(world_dir, "/world")

    for key in _DEFAULT_PASSTHROUGH_ENV:
        val = os.environ.get(key)
        if val:
            b.env(key, val)
    if extra_env:
        for k, v in extra_env.items():
            b.env(k, v)

    # If invoking Claude Code and host has OAuth credentials, project an access-only token via memfd
    if Path(exe).name == "claude" and not os.environ.get("ANTHROPIC_API_KEY"):
        cfg_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))
        creds_path = cfg_dir / ".credentials.json"
        if creds_path.is_file():
            try:
                raw = json.loads(creds_path.read_text(encoding="utf-8"))
                oauth = raw.get("claudeAiOauth")
                if isinstance(oauth, dict):
                    stripped = {
                        k: v
                        for k, v in oauth.items()
                        if k not in ("refreshToken", "refreshTokenExpiresAt")
                    }
                    b.memfd_file(
                        "/home/agent/.claude/.credentials.json",
                        json.dumps({"claudeAiOauth": stripped}).encode("utf-8"),
                        perms=0o600,
                    )
            except (OSError, ValueError):
                pass

    rewritten_args: list[str] = []
    for idx, arg in enumerate(mind_cmd[1:]):
        if not arg.startswith("-"):
            cand = Path(arg)
            if cand.is_file():
                dst = f"/opt/mind_args/{idx}/{cand.name}"
                b.ro(cand, dst)
                rewritten_args.append(dst)
                continue
        rewritten_args.append(arg)

    cmd = [resolved_exe, *rewritten_args]
    return b.build(cmd)
