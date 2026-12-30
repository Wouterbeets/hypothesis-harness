#!/usr/bin/env python3
"""Minimal generic read-only SLF2 play-by-play viewer for Genesis V4 (zero domain logic)."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

SLF2_MAGIC = 0x32464C53
HDR_FMT = "<4IQ32s64s2I"
HDR_SIZE = struct.calcsize(HDR_FMT)


def cstr(b: bytes) -> str:
    return b.split(b"\x00", 1)[0].decode("utf-8", errors="replace")


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("runs/v4-relay/life.slf2")
    if not path.is_file():
        print(f"No journal at {path}")
        return 1
    raw = path.read_bytes()
    off = 0
    recs = []
    while off + HDR_SIZE <= len(raw):
        magic, seq, kind, body_len, ts_us, via, name, crc, res = struct.unpack_from(HDR_FMT, raw, off)
        if magic != SLF2_MAGIC:
            break
        aligned = (body_len + 7) & ~7
        if off + HDR_SIZE + aligned > len(raw):
            break
        body = raw[off + HDR_SIZE : off + HDR_SIZE + body_len]
        recs.append((seq, kind, ts_us, cstr(via), cstr(name), body, res))
        off += HDR_SIZE + aligned

    failed = {r for _, k, _, _, _, _, r in recs if k == 13 and r > 0}
    intents, metis, slots = {}, {}, {}
    kernels, stats, faults, sleeps, facts = [], [], [], [], []
    wakes = 0

    for seq, kind, ts_us, via, name, body, res in recs:
        txt = body.decode("utf-8", errors="replace").strip() if kind not in (7, 8, 9) else ""
        if kind == 1:
            metis[name] = (seq, txt)
        elif kind == 2:
            metis.pop(name, None)
        elif kind == 3:
            intents[name] = (seq, txt)
        elif kind == 4:
            intents.pop(name, None)
        elif kind == 5:
            facts.append((seq, via, name, txt))
        elif kind == 7 and seq not in failed:
            slots[res] = (seq, name, len(body))
        elif kind == 8 and seq not in failed:
            kernels.append((seq, name, len(body)))
        elif kind == 10:
            wakes += 1
        elif kind == 12:
            sleeps.append((seq, via, name, txt))
        elif kind == 13:
            faults.append((seq, res, name, txt))
        elif kind == 14:
            stats.append((seq, via, name, txt))

    l1 = sum(ln for _, _, ln in slots.values())
    print(f"=== Genesis V4 PBP · {path} ===")
    print(f"events={len(recs)}  bytes={len(raw):,}  L1={l1}/32768B ({len(slots)} slots)  kernels={len(kernels)}  metis={len(metis)}  wakes={wakes}  faults={len(faults)}")

    print("\n-- Open Intents --")
    for nm, (s, txt) in intents.items():
        print(f"  [#{s}] {nm}: {txt}")

    print("\n-- Active L1 Slots --")
    for idx in sorted(slots):
        s, nm, ln = slots[idx]
        addr = 0x400000 + idx * 0x800 if idx < 16 else (0x408000 + (idx - 16) * 0x2000 if idx < 18 else 0x40C000 + (idx - 18) * 0x1000)
        print(f"  slot {idx:2d} @ 0x{addr:06x} : {nm} [#{s}, {ln} B]")

    if kernels:
        print("\n-- Kernels (0x00100000) --")
        for s, nm, ln in kernels[-5:]:
            print(f"  [#{s}] {nm} ({ln} B)")

    print("\n-- Active Metis --")
    for nm, (s, txt) in metis.items():
        print(f"  [#{s}] {nm}: {txt[:160]}")

    if stats:
        print("\n-- Recent Stats / Calls --")
        for s, via, nm, txt in stats[-10:]:
            print(f"  [#{s}] ({via}/{nm}) {txt[:180]}")

    if faults:
        print("\n-- Hardware Fault Rollbacks (Exact IDT RIP) --")
        for s, fseq, nm, txt in faults[-6:]:
            print(f"  [#{s}] failed=#{fseq} {txt[:180]}")

    if sleeps:
        print("\n-- Recent Handoffs --")
        for s, via, nm, txt in sleeps[-6:]:
            print(f"  [#{s}] {txt[:180]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
