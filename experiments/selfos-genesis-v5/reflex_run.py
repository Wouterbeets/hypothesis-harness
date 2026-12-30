#!/usr/bin/env python3
"""Zero-LLM reflex cartridge runner for Genesis V5 `.slf2` cartridges.

Cold-boots a minted `.slf2` reflex cartridge (e.g. `cartridges/standup-v1.slf2`, ~23 KB)
inside bare-metal KVM against an attached RoboCasa `world.sock` (or disposable isolated G1),
triggers a single reflex call via `PORT_INFER` with ZERO LLM involvement, executes the
episode(s) natively under `hh + embody`, and returns structured JSON pass/fail telemetry.

Designed to be called directly by a larger parent Self/Embody creature as an atomic reflex.
"""
from __future__ import annotations

import argparse
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SLF2_MAGIC = 0x32464C53
HDR_FMT = "<4IQ32s64s2I"
HDR_SIZE = struct.calcsize(HDR_FMT)


def parse_tail_events(journal: Path, after_seq: int) -> list[dict]:
    raw = journal.read_bytes()
    out = []
    off = 0
    while off + HDR_SIZE <= len(raw):
        magic, seq, kind, blen, ts_us, via_b, name_b, crc, res = struct.unpack_from(HDR_FMT, raw, off)
        if magic != SLF2_MAGIC:
            break
        aligned = (blen + 7) & ~7
        body = raw[off + HDR_SIZE : off + HDR_SIZE + blen]
        off += HDR_SIZE + aligned
        if seq > after_seq:
            out.append({
                "seq": seq,
                "kind": kind,
                "via": via_b.split(b"\x00", 1)[0].decode("utf-8", "replace"),
                "name": name_b.split(b"\x00", 1)[0].decode("utf-8", "replace"),
                "body": body.decode("utf-8", "replace").strip(),
            })
    return out


def count_events(journal: Path) -> int:
    raw = journal.read_bytes()
    off = 0
    n = 0
    while off + HDR_SIZE <= len(raw):
        magic, seq, kind, blen, ts_us, via_b, name_b, crc, res = struct.unpack_from(HDR_FMT, raw, off)
        if magic != SLF2_MAGIC:
            break
        off += HDR_SIZE + ((blen + 7) & ~7)
        n = seq
    return n


def run_reflex(cartridge: Path, world_sock: Path, cmd: str, timeout_s: int = 180) -> dict:
    base_seq = count_events(cartridge)
    with tempfile.TemporaryDirectory(prefix="selfos-reflex-") as td:
        td_p = Path(td)
        journal = td_p / "reflex.slf2"
        shutil.copy2(cartridge, journal)
        state = td_p / "step.txt"
        trigger = td_p / "trigger.py"
        trigger.write_text(
            f"#!/usr/bin/env python3\n"
            f"import sys\nfrom pathlib import Path\n"
            f"sys.stdin.read()\n"
            f"p = Path({str(state)!r})\n"
            f"n = int(p.read_text()) if p.exists() else 0\n"
            f"p.write_text(str(n + 1))\n"
            f"if n == 0:\n"
            f"    print({cmd!r})\n"
            f"    print('sleep reflex-run')\n"
            f"else:\n"
            f"    print('call 10 0')\n"
            f"    print('sleep reflex-done')\n",
            encoding="utf-8",
        )
        trigger.chmod(0o755)

        t0 = time.monotonic()
        proc = subprocess.run(
            [
                str(ROOT / "board"),
                "--infer-cmd", str(trigger),
                "--cycles", "2",
                "--max-wakes", "2",
                "--world-sock", str(world_sock),
                str(ROOT / "seed.bin"),
                str(journal),
            ],
            input="",
            text=True,
            capture_output=True,
            timeout=timeout_s,
        )
        dt = time.monotonic() - t0
        events = parse_tail_events(journal, base_seq)

    status_hex = None
    bet_kept = False
    bet_missed = False
    for ev in events:
        if ev["name"] == "embody.wake" and "o=00000001" in ev["body"]:
            bet_kept = True
        if ev["name"] == "embody.wake" and "o=00000002" in ev["body"]:
            bet_missed = True
        if ev["kind"] == 14 and "slot=10 " in ev["body"] and "arg=0x0 " in ev["body"]:
            for tok in ev["body"].split():
                if tok.startswith("ret="):
                    status_hex = tok.split("=", 1)[1]

    return {
        "cartridge": str(cartridge),
        "cartridge_bytes": cartridge.stat().st_size,
        "cmd": cmd,
        "board_rc": proc.returncode,
        "elapsed_s": round(dt, 2),
        "status": status_hex,
        "bet_kept": bet_kept,
        "bet_missed": bet_missed,
        "pass": bool(bet_kept and not bet_missed and proc.returncode == 0),
        "llm_wakes": 0,
        "events": events,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Run a minted Genesis V5 reflex cartridge with 0 LLM")
    ap.add_argument("cartridge", type=Path, help="Path to minted .slf2 cartridge")
    ap.add_argument("--world-sock", type=Path, required=True, help="Path to live RoboCasa world.sock")
    ap.add_argument("--cmd", default="call 10 0x1000000", help="Reflex invocation command (default: Stage 1 all-5 under hh+embody)")
    ap.add_argument("--timeout", type=int, default=180)
    args = ap.parse_args()

    res = run_reflex(args.cartridge, args.world_sock, args.cmd, args.timeout)
    print(json.dumps(res, indent=2))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
