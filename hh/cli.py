"""`hh` CLI — The Hypothesis Harness.

Usage:
    hh run world.py -- claude -p
    hh run world.py -- codex exec
    hh run examples/thermostat.py -- python3 examples/mock_mind.py
    hh init my-world
    hh status [run_dir]
    hh log [run_dir] [-n 20]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .embody import Loop
from .runner import RunConfig, replay_log, run_harness
from .sandbox import bwrap_available
from .store import FileHistory

INIT_WORLD_TEMPLATE = '''#!/usr/bin/env python3
"""Minimal `hh` world: prints one JSON state per line, reads one JSON action back."""
from hh import World


class CounterWorld(World):
    def __init__(self, target: int = 5, max_steps: int = 25):
        self.x = 0
        self.target = target
        self.max_steps = max_steps
        self.t = 0

    def reset(self):
        return {"x": self.x, "goal": self.x == self.target, "step": self.t}

    def step(self, action):
        self.t += 1
        if action == "inc":
            self.x += 1
        elif action == "dec":
            self.x -= 1
        if self.t >= self.max_steps:
            return None
        return {"x": self.x, "goal": self.x == self.target, "step": self.t}


if __name__ == "__main__":
    raise SystemExit(CounterWorld().run())
'''


def _split_mind_argv(argv: list[str]) -> tuple[list[str], list[str]]:
    if "--" in argv:
        idx = argv.index("--")
        return argv[:idx], argv[idx + 1 :]
    return argv, []


def _parse_mount(spec: str) -> tuple[Path, str]:
    if ":" in spec:
        host, guest = spec.split(":", 1)
        return Path(host).expanduser().resolve(), guest
    p = Path(spec).expanduser().resolve()
    return p, str(p)


def _parse_env(spec: str) -> tuple[str, str]:
    if "=" not in spec:
        raise argparse.ArgumentTypeError(f"expected KEY=VAL, got {spec!r}")
    k, v = spec.split("=", 1)
    return k, v


def _cmd_run(argv: list[str]) -> int:
    hh_args, mind_cmd = _split_mind_argv(argv)
    p = argparse.ArgumentParser(
        prog="hh run",
        description="Run a world in the hypothesis harness and wake a coding agent on surprise.",
        epilog="Example: hh run world.py -- claude -p",
    )
    p.add_argument("world", help="Path to world.py speaking line-delimited JSON on stdio")
    p.add_argument("--dir", dest="run_dir", help="Run state directory (default: .hh/<world>)")
    p.add_argument("--max-steps", type=int, default=0, help="Stop after N world steps (0 = until world exits)")
    p.add_argument("--max-wakes", type=int, default=0, help="Cap mind wakes (0 = unlimited)")
    p.add_argument("--timeout", type=float, default=300.0, help="Mind timeout in seconds, for each try within a wake")
    p.add_argument("--reflex-timeout", type=float, default=10.0, help="Per-call propose(state) timeout in seconds")
    p.add_argument("--no-sandbox", action="store_true", help="Disable bwrap isolation (for macOS or nested containers)")
    p.add_argument("--world-python", default=sys.executable, help="Python interpreter for world.py (supports virtualenvs)")
    p.add_argument("--trusted-world", action="store_true", help="Run only the trusted world on the host; require bwrap for the mind and reflex")
    p.add_argument("--world-net", action="store_true", help="Allow network inside the world bwrap sandbox")
    p.add_argument("--world-gpu", action="store_true", help="Bind GPU/EGL devices (/dev/nvidia*, /dev/dri, /sys) into world sandbox")
    p.add_argument("--world-ro", action="append", default=[], help="Extra read-only mount HOST[:GUEST] for world sandbox")
    p.add_argument("--world-overlay", action="append", default=[], help="Extra tmpfs-overlay mount HOST[:GUEST] for world sandbox")
    p.add_argument("--world-env", action="append", default=[], type=_parse_env, help="Extra KEY=VAL env var for world process")
    p.add_argument(
        "--live",
        action="store_true",
        help="For worlds that run in real time: the body keeps acting while the mind works, on the newest state only",
    )
    p.add_argument(
        "--herdr",
        action="store_true",
        help="Run waking minds interactively in live Herdr (`hc`) tabs so you can inspect tool calls and nudge them",
    )
    p.add_argument(
        "--herdr-name",
        default="",
        help="Optional tab name prefix when using --herdr (default: run dir name)",
    )
    p.add_argument(
        "--no-replay",
        action="store_true",
        help="Skip 50-step historical replay in _gate (useful when swapping one-shot interactive plans)",
    )
    p.add_argument("--expose-world", action="store_true", help="Mount world directory read-only at /world inside mind sandbox")
    p.add_argument("-q", "--quiet", action="store_true", help="Suppress stderr progress logs")
    p.add_argument("--json", dest="as_json", action="store_true", help="Print final summary as JSON on stdout")

    args = p.parse_args(hh_args)
    world = Path(args.world)
    run_dir = Path(args.run_dir) if args.run_dir else Path(".hh") / world.stem

    summary = run_harness(
        RunConfig(
            world=world,
            mind_cmd=mind_cmd,
            run_dir=run_dir,
            max_steps=args.max_steps,
            max_wakes=args.max_wakes,
            mind_timeout_s=args.timeout,
            reflex_timeout_s=args.reflex_timeout,
            use_bwrap=not args.no_sandbox,
            world_net=args.world_net,
            world_gpu=args.world_gpu,
            world_python=args.world_python,
            world_ro=tuple(_parse_mount(m) for m in args.world_ro),
            world_overlays=tuple(_parse_mount(m) for m in args.world_overlay),
            world_env=tuple(args.world_env),
            expose_world=args.expose_world,
            trusted_world=args.trusted_world,
            live=args.live,
            herdr=args.herdr,
            herdr_name=args.herdr_name,
            replay=not args.no_replay,
            quiet=args.quiet,
        )
    )
    if args.as_json:
        print(json.dumps(summary, indent=2))
    if summary.get("steps", 0) == 0 and summary.get("world_rc") not in (0, None):
        return int(summary["world_rc"])
    return 0


def _cmd_init(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="hh init", description="Scaffold a starter world.py")
    p.add_argument("target", nargs="?", default="my-world", help="Directory to create")
    args = p.parse_args(argv)
    dst = Path(args.target)
    dst.mkdir(parents=True, exist_ok=True)
    world_file = dst / "world.py"
    if not world_file.exists():
        world_file.write_text(INIT_WORLD_TEMPLATE, encoding="utf-8")
        world_file.chmod(0o755)
    print(f"Created {world_file}")
    print(f"Next: hh run {world_file} -- claude -p")
    return 0


def _resolve_events_path(run_dir: str | None) -> Path:
    if run_dir:
        base = Path(run_dir)
        cand = base / "state" / "events.jsonl"
        return cand if cand.exists() else base / "events.jsonl"
    hh_dir = Path(".hh")
    if hh_dir.is_dir():
        cands = sorted(hh_dir.glob("*/state/events.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
        if cands:
            return cands[0]
    raise FileNotFoundError("no events.jsonl found; pass a run_dir (e.g. .hh/thermostat)")


def _cmd_status(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="hh status", description="Inspect hypothesis scores and wakes")
    p.add_argument("run_dir", nargs="?", help="Run directory (default: most recent in .hh/)")
    args = p.parse_args(argv)
    ev_path = _resolve_events_path(args.run_dir)
    hist = FileHistory(ev_path)
    loop = Loop()
    with ev_path.open("r", encoding="utf-8") as fh:
        replay_log(loop, fh)
    events = list(hist)
    hist.close()
    wakes = sum(1 for e in events if e.get("name") == "embody.wake")
    steps = sum(1 for e in events if e.get("name") in ("embody.step", "embody.wake"))
    promos = sum(1 for e in events if e.get("name") == "body.promoted")
    rejects = sum(1 for e in events if e.get("name") == "body.rejected")
    print(f"Log:      {ev_path}")
    print(f"Sandbox:  {'bwrap available' if bwrap_available() else 'no bwrap'}")
    print(f"Steps:    {steps}  |  Surprises: {wakes}  |  Promoted: r{promos:03d}  |  Rejected: {rejects}")
    if loop.score:
        print("Hypotheses (recent kept / missed, Laplace prior [1, 1]):")
        for key, (k, m) in sorted(loop.score.items()):
            rate = k / (k + m)
            print(f"  - {key}: kept={k - 1:.1f} missed={m - 1:.1f} (p={rate:.2f})")
    return 0


def _cmd_log(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="hh log", description="Show recent events from the self log")
    p.add_argument("run_dir", nargs="?", help="Run directory (default: most recent in .hh/)")
    p.add_argument("-n", type=int, default=20, help="Number of recent events")
    args = p.parse_args(argv)
    ev_path = _resolve_events_path(args.run_dir)
    for ev in FileHistory(ev_path).tail(args.n):
        print(json.dumps(ev))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(
            "hh — the hypothesis harness (self + embody + bwrap world builder)\n\n"
            "Commands:\n"
            "  hh run <world.py> [opts] -- <mind cmd...>   Run world and wake mind on falsified bets\n"
            "  hh init [dir]                               Scaffold a minimal world.py\n"
            "  hh status [run_dir]                         Show bet hit rates, wakes, and revision\n"
            "  hh log [run_dir] [-n 20]                    Print recent events from state/events.jsonl\n\n"
            "Examples:\n"
            "  hh run examples/thermostat.py -- python3 examples/mock_mind.py\n"
            "  hh run world.py -- claude -p\n"
        )
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "run":
        return _cmd_run(rest)
    if cmd == "init":
        return _cmd_init(rest)
    if cmd == "status":
        return _cmd_status(rest)
    if cmd == "log":
        return _cmd_log(rest)
    print(f"hh: unknown command {cmd!r} (try `hh --help`)", file=sys.stderr)
    return 2
