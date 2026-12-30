#!/usr/bin/env python3
"""Independent held-out generalization exam for a minted Genesis V5 stand-up cartridge.

Cold-boots a scratch copy of `cartridge` with ZERO LLM (deterministic trigger only)
against real 500 Hz RoboCasa Unitree G1 (`bridge_rc365.py`), restores the cartridge's
persisted motor table (`call 10 1`), and evaluates:
  - Seen training variants:  Nominal (reset=2), V1..V4 (reset=11..14)
  - Held-out unseen variants: V5..V9 (reset=15..19)

Writes full per-variant metrics (fit, end_up, end_z, up_ticks, max_z_up, peak_fn, pass)
and bridge variant-perturbation logs to JSON for independent audit.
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
VENV_PY = Path.home() / "embody/bench/robocasa/.venv/bin/python"
SLF2_MAGIC = 0x32464C53
HDR_FMT = "<4IQ32s64s2I"
HDR_SIZE = struct.calcsize(HDR_FMT)

VARIANTS = [
    ("Nominal", 2, False),
    ("V1", 11, False),
    ("V2", 12, False),
    ("V3", 13, False),
    ("V4", 14, False),
    ("V5", 15, True),
    ("V6", 16, True),
    ("V7", 17, True),
    ("V8", 18, True),
    ("V9", 19, True),
]


def f32_hex(h: str) -> float:
    return struct.unpack("<f", struct.pack("<I", int(h, 16)))[0]


def parse_g1_up2_stats(journal: Path, after_seq: int) -> list[dict]:
    raw = journal.read_bytes()
    off = 0
    out = []
    while off + HDR_SIZE <= len(raw):
        magic, seq, kind, blen, ts_us, via_b, name_b, crc, res = struct.unpack_from(HDR_FMT, raw, off)
        if magic != SLF2_MAGIC:
            break
        aligned = (blen + 7) & ~7
        body = raw[off + HDR_SIZE : off + HDR_SIZE + blen]
        off += HDR_SIZE + aligned
        if seq <= after_seq or kind != 14:
            continue
        txt = body.decode("utf-8", "replace").strip()
        if "slot=19 " not in txt or "out=" not in txt:
            continue
        arg_hex = None
        for tok in txt.split():
            if tok.startswith("arg="):
                arg_hex = tok.split("=", 1)[1]
                break
        dwords = txt.split("out=", 1)[1].split()
        if len(dwords) < 16 or arg_hex is None:
            continue
        # results[16] layout from g1/slot19-up-mem:
        # 0:best_fit, 1:last_fit, 2:accepts, 3:trials, 4:last_end_up, 5:last_end_z,
        # 6:last_up_ticks, 7:last_max_up, 8:last_max_z_up, ..., 12:poll_timeouts, ..., 15:last_max_fn
        fit = f32_hex(dwords[1])
        end_up = f32_hex(dwords[4])
        end_z = f32_hex(dwords[5])
        up_ticks = int(dwords[6], 16)
        max_up = f32_hex(dwords[7])
        max_z_up = f32_hex(dwords[8])
        timeouts = int(dwords[12], 16)
        peak_fn = f32_hex(dwords[15])
        passed = (end_up >= 0.90 and end_z >= 0.65 and up_ticks >= 250 and timeouts == 0)
        out.append({
            "seq": seq,
            "reset_arg": int(arg_hex, 16),
            "fit": round(fit, 2),
            "end_up": round(end_up, 4),
            "end_z": round(end_z, 4),
            "up_ticks": up_ticks,
            "max_up": round(max_up, 4),
            "max_z_up": round(max_z_up, 4),
            "poll_timeouts": timeouts,
            "peak_fn_N": round(peak_fn, 1),
            "pass": passed,
        })
    return out


def count_events(journal: Path) -> int:
    raw = journal.read_bytes()
    off = 0
    last = 0
    while off + HDR_SIZE <= len(raw):
        magic, seq, kind, blen, *_ = struct.unpack_from(HDR_FMT, raw, off)
        if magic != SLF2_MAGIC:
            break
        off += HDR_SIZE + ((blen + 7) & ~7)
        last = seq
    return last


def main() -> int:
    ap = argparse.ArgumentParser(description="Held-out V5..V9 exam for standup-v1.slf2 (0 LLM)")
    ap.add_argument("cartridge", type=Path, default=ROOT / "cartridges/standup-v1.slf2", nargs="?")
    ap.add_argument("--out", type=Path, default=ROOT / "cartridges/standup-v1.heldout.json")
    args = ap.parse_args()

    base_seq = count_events(args.cartridge)
    with tempfile.TemporaryDirectory(prefix="eval-heldout-") as td:
        td_p = Path(td)
        sock = td_p / "world.sock"
        journal = td_p / "exam.slf2"
        bridge_log = td_p / "bridge.log"
        shutil.copy2(args.cartridge, journal)

        # Deterministic 0-LLM trigger across 2 wakes (5 episodes/wake so we stay well inside kern.cmd limits):
        #   Wake 0: call 10 1 (restore unified table + 4 constants), then Nominal + V1..V4
        #   Wake 1: V5..V9 (100% held-out unseen variants)
        wake0 = ["call 10 1"] + [f"call 19 {r}" for _, r, _ in VARIANTS[:5]] + ["sleep exam-seen"]
        wake1 = [f"call 19 {r}" for _, r, _ in VARIANTS[5:]] + ["sleep exam-heldout"]
        step_file = td_p / "wake_step.txt"
        trigger = td_p / "trigger.py"
        trigger.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\nfrom pathlib import Path\n"
            "sys.stdin.read()\n"
            f"p = Path({str(step_file)!r})\n"
            "n = int(p.read_text()) if p.exists() else 0\n"
            "p.write_text(str(n + 1))\n"
            f"cmds = {wake0!r} if n == 0 else {wake1!r}\n"
            "for c in cmds: print(c)\n",
            encoding="utf-8",
        )
        trigger.chmod(0o755)

        bf = open(bridge_log, "w")
        bridge = subprocess.Popen(
            [
                str(VENV_PY), "-B", str(ROOT / "bridge_rc365.py"),
                "--sock", str(sock), "--isolated-g1",
                "--layout", "11", "--style", "11", "--seed", "42", "--task", "OpenDrawer",
            ],
            stdout=bf, stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(200):
                if sock.exists():
                    break
                time.sleep(0.2)
            assert sock.exists(), "bridge socket did not appear"
            t0 = time.monotonic()
            proc = subprocess.run(
                [
                    str(ROOT / "board"),
                    "--infer-cmd", str(trigger),
                    "--cycles", "2",
                    "--max-wakes", "2",
                    "--world-sock", str(sock),
                    str(ROOT / "seed.bin"),
                    str(journal),
                ],
                input="",
                text=True,
                capture_output=True,
                timeout=300,
            )
            dt = time.monotonic() - t0
        finally:
            bridge.terminate()
            bridge.wait(timeout=5)
            bf.close()

        stats = parse_g1_up2_stats(journal, base_seq)
        assert len(stats) == len(VARIANTS), f"expected {len(VARIANTS)} results, got {len(stats)}"
        blog_lines = [
            ln for ln in bridge_log.read_text(errors="replace").splitlines()
            if "[bridge]" in ln
        ]

    # Map stats by reset_arg in execution order
    results = []
    for (vname, reset_id, held_out), st in zip(VARIANTS, stats):
        assert st["reset_arg"] == reset_id, f"mismatch {st['reset_arg']} vs {reset_id}"
        entry = {"variant": vname, "held_out": held_out, **st}
        results.append(entry)

    seen = [r for r in results if not r["held_out"]]
    unseen = [r for r in results if r["held_out"]]
    seen_pass = sum(1 for r in seen if r["pass"])
    unseen_pass = sum(1 for r in unseen if r["pass"])

    report = {
        "cartridge": str(args.cartridge.name),
        "cartridge_bytes": args.cartridge.stat().st_size,
        "llm_wakes": 0,
        "board_rc": proc.returncode,
        "elapsed_s": round(dt, 2),
        "pass_criteria": {"end_up_min": 0.90, "end_z_min": 0.65, "up_ticks_min": 250, "poll_timeouts": 0},
        "summary": {
            "seen_pass": f"{seen_pass}/{len(seen)}",
            "held_out_v5_v9_pass": f"{unseen_pass}/{len(unseen)}",
            "total_pass": f"{seen_pass + unseen_pass}/{len(results)}",
        },
        "results": results,
        "bridge_variants": blog_lines,
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"Exam complete in {dt:.1f}s (board rc={proc.returncode}, 0 LLM wakes)")
    print(f"Seen (Nom + V1..V4): {seen_pass}/{len(seen)} | Held-out (V5..V9): {unseen_pass}/{len(unseen)}")
    for r in results:
        tag = "HELD-OUT" if r["held_out"] else "seen    "
        mark = "PASS" if r["pass"] else "FAIL"
        print(
            f"  [{tag}] {r['variant']:7s} (reset={r['reset_arg']:2d}): "
            f"fit={r['fit']:7.2f}  up={r['end_up']:.4f}  z={r['end_z']:.4f}m  "
            f"ticks={r['up_ticks']:3d}  max_z={r['max_z_up']:.3f}m  fn={r['peak_fn_N']:6.1f}N  -> {mark}"
        )
    print(f"Saved: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
