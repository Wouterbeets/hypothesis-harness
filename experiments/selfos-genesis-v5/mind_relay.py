#!/usr/bin/env python3
"""Stateless 3-mind alternating relay peripheral for Genesis V3 (PORT_INFER).

Alternates wakes round-robin across:
  0: Claude Fable (claude-fable-5-2, first-party via `claude` CLI)
  1: Claude Opus  (claude-opus-5-6,  first-party via `claude` CLI)
  2: Gemini Neon  (gemini-4-neon-high via `agy` CLI stream-json stdin)

Reads the guest-rendered prompt from stdin (safe for >128 KiB), invokes the
selected model with host tools disabled and no SELF_HOME, and emits raw
Genesis V3 console commands on stdout.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RELAY = [
    ("fable", "claude", "claude-fable-5-2"),
    ("opus",  "claude", "claude-opus-5-6"),
    ("neon",  "agy",    "gemini-4-neon-high"),
]


def strip_fences(text: str) -> str:
    lines = text.splitlines()
    out = []
    for ln in lines:
        if re.match(r"^\s*```", ln):
            continue
        out.append(ln)
    return "\n".join(out).strip() + "\n"


def extract_agy_stream_response(stdout: str) -> str:
    final_resp = ""
    deltas = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        etype = ev.get("event")
        if etype == "result":
            res = ev.get("result") or {}
            if res.get("status") == "ERROR":
                err = res.get("error") or "unknown stream-json error"
                sys.stderr.write(f"[mind_relay] agy error: {err}\n")
                return ""
            resp = res.get("response")
            if isinstance(resp, str) and resp:
                final_resp = resp
        elif etype == "step_update":
            su = ev.get("step_update") or {}
            if su.get("step_type") == "agent_response" and isinstance(su.get("text_delta"), str):
                deltas.append(su["text_delta"])
    return final_resp if final_resp else "".join(deltas)


def next_turn(state_file: Path) -> int:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    turn = 0
    if state_file.is_file():
        try:
            turn = int(state_file.read_text().strip())
        except ValueError:
            turn = 0
    state_file.write_text(f"{turn + 1}\n")
    return turn


def main() -> int:
    prompt = sys.stdin.read()
    if not prompt.strip():
        return 2

    state_file = Path(
        os.environ.get(
            "GENESIS_RELAY_STATE",
            str(Path(__file__).resolve().parent / "runs/v3-relay/relay_turn.txt"),
        )
    )
    timeout_s = int(os.environ.get("GENESIS_INFER_TIMEOUT", "600"))
    turn = next_turn(state_file)
    label, backend, model = RELAY[turn % len(RELAY)]
    nxt_label = RELAY[(turn + 1) % len(RELAY)][0]

    header = (
        f"[RELAY TURN {turn + 1}: You are {label.upper()} ({model}) in an alternating "
        f"Fable -> Opus -> Neon relay sharing this bare-metal Self-OS. "
        f"Next wake goes to {nxt_label.upper()} — leave clean metis/intents for handoff.]\n\n"
    )
    inbox_block = ""
    inbox_file = state_file.parent / f"inbox_{label}.txt"
    if inbox_file.is_file():
        try:
            inbox_text = inbox_file.read_text(encoding="utf-8", errors="replace").strip()
            delivered = state_file.parent / f"inbox_{label}.delivered.turn{turn + 1}.txt"
            inbox_file.rename(delivered)
            if inbox_text:
                inbox_block = inbox_text + "\n\n"
                sys.stderr.write(
                    f"[mind_relay] turn={turn + 1} delivered {inbox_file.name} "
                    f"({len(inbox_text)}B) to {label} -> {delivered.name}\n"
                )
                sys.stderr.flush()
        except OSError as exc:
            sys.stderr.write(f"[mind_relay] inbox read error: {exc}\n")
    full_prompt = header + inbox_block + prompt

    env = os.environ.copy()
    env.pop("SELF_HOME", None)
    env.pop("CLAUDE_CODE_USE_BEDROCK", None)
    env["SELF_RECALL_SKIP"] = "1"

    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix=f"genesis-{label}-") as tmpdir:
        try:
            if backend == "claude":
                proc = subprocess.run(
                    [
                        "claude",
                        "--model", model,
                        "-p",
                        "--tools", "",
                        "--output-format", "text",
                    ],
                    cwd=tmpdir,
                    env=env,
                    input=full_prompt,
                    text=True,
                    capture_output=True,
                    timeout=timeout_s,
                )
                raw_reply = proc.stdout
            else:
                payload = json.dumps(
                    {"event": "user", "message": {"role": "user", "content": full_prompt}},
                    ensure_ascii=False,
                ) + "\n"
                proc = subprocess.run(
                    [
                        "agy",
                        "--model", model,
                        "--disable-slash-commands",
                        "--input-format", "stream-json",
                        "--output-format", "stream-json",
                        "-p", "",
                    ],
                    cwd=tmpdir,
                    env=env,
                    input=payload,
                    text=True,
                    capture_output=True,
                    timeout=timeout_s,
                )
                raw_reply = extract_agy_stream_response(proc.stdout)
        except subprocess.TimeoutExpired:
            sys.stderr.write(
                f"[mind_relay] turn={turn + 1} {label} ({model}) timed out after {timeout_s}s\n"
            )
            return 3

        dt = time.monotonic() - t0
        if proc.returncode != 0:
            sys.stderr.write(
                f"[mind_relay] turn={turn + 1} {label} ({model}) exited {proc.returncode} "
                f"in {dt:.1f}s: {proc.stderr[:400]}\n"
            )
            return 3

        reply = strip_fences(raw_reply)
        if not reply.strip():
            sys.stderr.write(
                f"[mind_relay] turn={turn + 1} {label} ({model}) empty reply in {dt:.1f}s; "
                f"stderr={proc.stderr[:300]}\n"
            )
            return 2

        sys.stderr.write(
            f"[mind_relay] turn={turn + 1} mind={label} ({model}) "
            f"prompt={len(full_prompt)}B -> reply={len(reply)}B in {dt:.1f}s\n"
        )
        sys.stderr.flush()
        sys.stdout.write(reply)
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
