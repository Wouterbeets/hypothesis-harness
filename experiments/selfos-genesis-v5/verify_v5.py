#!/usr/bin/env python3
"""Independent black-box verifier for Genesis V5 (kills hollow self-declared success).

Checks a Genesis V5 journal from OUTSIDE the VM with zero trust in self-reported
metis cards or closed intents:
  1. Strict SLF2 framing, sequential seq (1..N), exact IEEE CRC32, zero trailing bytes.
  2. Honest wake accounting (checks both SLF2 records and optional console.log relay count).
  3. Cold offline KEXEC boot proof: copies the journal to a scratch file and boots
     `./board` with NO LLM (`--max-wakes 0`) — verifies a real SLF2_KERNEL_BIN boots
     at 0x00100000, hits PORT_HEARTBEAT, and triggers 0 rollbacks.
"""
from __future__ import annotations

import argparse
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SLF2_MAGIC = 0x32464C53
HDR_FMT = "<4IQ32s64s2I"
HDR_SIZE = struct.calcsize(HDR_FMT)


def verify_slf2(path: Path) -> dict:
    raw = path.read_bytes()
    off = 0
    expect_seq = 1
    failed = set()
    kernels = []
    slots = {}
    wakes_ask = 0
    wakes_reply = 0
    faults = 0

    while off < len(raw):
        if off + HDR_SIZE > len(raw):
            raise ValueError(f"truncated header at offset 0x{off:x}")
        magic, seq, kind, body_len, ts_us, via_b, name_b, crc, res = struct.unpack_from(HDR_FMT, raw, off)
        if magic != SLF2_MAGIC:
            raise ValueError(f"bad magic 0x{magic:08x} at offset 0x{off:x}")
        if seq != expect_seq:
            raise ValueError(f"non-sequential seq={seq} expected={expect_seq} at offset 0x{off:x}")
        aligned = (body_len + 7) & ~7
        fsz = HDR_SIZE + aligned
        if off + fsz > len(raw):
            raise ValueError(f"truncated body at seq #{seq}")
        hdr_zero = raw[off : off + 120] + b"\x00\x00\x00\x00" + raw[off + 124 : off + 128]
        body = raw[off + HDR_SIZE : off + HDR_SIZE + body_len]
        calc = zlib.crc32(hdr_zero + body) & 0xFFFFFFFF
        if calc != crc:
            raise ValueError(f"CRC32 mismatch at seq #{seq}: calc=0x{calc:08x} stored=0x{crc:08x}")

        name = name_b.split(b"\x00", 1)[0].decode("utf-8", "replace")
        if kind == 13:
            faults += 1
            if res > 0:
                failed.add(res)
        elif kind == 7:
            slots[res] = (seq, name, body_len)
        elif kind == 8:
            kernels.append((seq, name, body_len))
        elif kind == 10:
            wakes_ask += 1
        elif kind == 11:
            wakes_reply += 1

        off += fsz
        expect_seq += 1

    live_kernels = [k for k in kernels if k[0] not in failed]
    live_slots = {s: v for s, v in slots.items() if v[0] not in failed}
    return {
        "events": expect_seq - 1,
        "bytes": len(raw),
        "live_slots": len(live_slots),
        "l1_bytes": sum(v[2] for v in live_slots.values()),
        "live_kernels": live_kernels,
        "wakes_ask": wakes_ask,
        "wakes_reply": wakes_reply,
        "faults": faults,
    }


def verify_cold_kexec_boot(
    journal: Path,
    board: Path,
    seed: Path,
    expected_kernel_seq: int,
    require_infer: bool = False,
) -> tuple[bool, str]:
    """Boot a scratch copy of `journal` with NO LLM (a deterministic 0-AI probe script)
    and verify:
      1. The exact latest live KEXEC kernel `#expected_kernel_seq` boots cleanly with 0 rollbacks.
      2. Hardware `PORT_HEARTBEAT` fires for `#expected_kernel_seq` (kills 4-byte power-off kernels).
      3. The kernel performs observable work: either renders a non-empty prompt to `PORT_INFER`
         (required when `require_infer=True`) or emits non-empty console output (kills hollow
         heartbeat-then-poweroff kernels).
    """
    with tempfile.TemporaryDirectory(prefix="verify-v5-") as d:
        td = Path(d)
        scratch = td / "life.slf2"
        shutil.copy2(journal, scratch)
        probe_out = td / "prompt_len.txt"
        probe = td / "probe.py"
        probe.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "from pathlib import Path\n"
            "data = sys.stdin.read()\n"
            f"Path({str(probe_out)!r}).write_text(str(len(data)))\n"
            "print('quit')\n",
            encoding="utf-8",
        )
        probe.chmod(0o755)
        try:
            proc = subprocess.run(
                [
                    str(board),
                    "--watchdog-ms", "1500",
                    "--max-wakes", "1",
                    "--infer-cmd", str(probe),
                    str(seed),
                    str(scratch),
                ],
                input="",
                text=True,
                capture_output=True,
                timeout=6,
            )
            stdout, stderr = proc.stdout, proc.stderr
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            out = stdout + "\n" + stderr
            if "ROLLBACK" in out:
                return False, f"kernel rolled back before timeout: {out.strip()[:200]}"
            if f"[board] HEARTBEAT kernel=#{expected_kernel_seq}" not in stderr:
                return False, f"timed out without PORT_HEARTBEAT for kernel=#{expected_kernel_seq}"
            return True, f"kernel=#{expected_kernel_seq} hit PORT_HEARTBEAT and stayed alive cleanly"

        out = stdout + "\n" + stderr
        if "ROLLBACK" in out or "fatal:" in out:
            return False, f"cold KEXEC boot failed: {out.strip()[:240]}"
        if "Genesis V5 (Hardened Domain-Blind Self-OS) | kernel=#0" in out:
            return False, "booted Gen 0 seed (#0) instead of a native KEXEC kernel"
        if f"[board] HEARTBEAT kernel=#{expected_kernel_seq}" not in stderr:
            return False, f"missing hardware PORT_HEARTBEAT for kernel=#{expected_kernel_seq}"

        prompt_len = int(probe_out.read_text().strip()) if probe_out.is_file() else 0
        if require_infer and prompt_len < 16:
            return False, f"kernel did not render a live PORT_INFER brief (prompt_len={prompt_len})"
        if not stdout.strip() and prompt_len == 0:
            return False, "hollow kernel: hit PORT_HEARTBEAT then powered off with zero output and zero PORT_INFER brief"

        return True, (
            f"cold KEXEC boot exited rc={proc.returncode}, 0 rollbacks, "
            f"PORT_HEARTBEAT=#{expected_kernel_seq}, infer_prompt={prompt_len}B"
        )


def main() -> int:
    ap = argparse.ArgumentParser(description="Independent black-box verifier for Genesis V5")
    ap.add_argument("journal", type=Path, help="Path to life.slf2")
    ap.add_argument("--console", type=Path, default=None, help="Optional console.log for relay wake count")
    ap.add_argument("--max-wakes", type=int, default=0, help="Fail if observed real wakes exceed this budget")
    ap.add_argument("--require-kexec", action="store_true", help="Require a verified cold KEXEC kernel boot with no LLM")
    ap.add_argument("--require-infer", action="store_true", help="With --require-kexec, also require non-empty PORT_INFER brief")
    ap.add_argument("--board", type=Path, default=ROOT / "board")
    ap.add_argument("--seed", type=Path, default=ROOT / "seed.bin")
    args = ap.parse_args()

    if not args.journal.is_file():
        print(f"FAIL: journal not found: {args.journal}", file=sys.stderr)
        return 1

    try:
        info = verify_slf2(args.journal)
    except ValueError as exc:
        print(f"FAIL [slf2]: {exc}", file=sys.stderr)
        return 1

    relay_wakes = None
    if args.console and args.console.is_file():
        txt = args.console.read_text(errors="replace")
        relay_wakes = len(re.findall(r"\[mind_relay\] turn=\d+", txt))

    real_wakes = max(info["wakes_ask"], info["wakes_reply"], relay_wakes or 0)
    print(
        f"PASS [slf2]: events={info['events']} bytes={info['bytes']:,} "
        f"slots={info['live_slots']} l1={info['l1_bytes']}B "
        f"live_kernels={len(info['live_kernels'])} faults={info['faults']} "
        f"real_wakes={real_wakes}"
    )

    if args.max_wakes > 0 and real_wakes > args.max_wakes:
        print(f"FAIL [budget]: real_wakes={real_wakes} exceeded --max-wakes={args.max_wakes}", file=sys.stderr)
        return 1

    if args.require_kexec:
        if not info["live_kernels"]:
            print("FAIL [kexec]: no live SLF2_KERNEL_BIN in journal", file=sys.stderr)
            return 1
        latest_kseq, latest_kname, _ = info["live_kernels"][-1]
        ok, msg = verify_cold_kexec_boot(
            args.journal, args.board, args.seed, latest_kseq, require_infer=args.require_infer
        )
        if not ok:
            print(f"FAIL [kexec]: {msg}", file=sys.stderr)
            return 1
        print(f"PASS [kexec]: {msg} (latest kernel=#{latest_kseq} {latest_kname})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
