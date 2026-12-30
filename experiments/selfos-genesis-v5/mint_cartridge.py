#!/usr/bin/env python3
"""Mint a minimal, self-contained, cold-bootable SLF2 reflex cartridge from a Genesis V5 journal.

Extracts only the live executable organism:
  - One compact provenance/ABI metis frame (`cartridge/manifest`)
  - All active L1 slot binaries (`kind=7`, latest non-faulted frame per slot 0..19)
  - The active native KEXEC kernel binary (`kind=8`, latest non-faulted kernel)

Re-sequences seq=1..N with canonical IEEE CRC32s so the resulting ~21 KB `.slf2`
cartridge passes `verify_v5.py --require-kexec` and cold-boots straight into the
organism's native kernel with zero evolution history bloat.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import time
import zlib
from pathlib import Path

SLF2_MAGIC = 0x32464C53
HDR_FMT = "<4IQ32s64s2I"
HDR_SIZE = struct.calcsize(HDR_FMT)


def pack_frame(seq: int, kind: int, via: str, name: str, body: bytes, reserved: int = 0, ts_us: int = 0) -> bytes:
    via_b = via.encode("utf-8")[:31].ljust(32, b"\x00")
    name_b = name.encode("utf-8")[:63].ljust(64, b"\x00")
    hdr_zero = struct.pack(HDR_FMT, SLF2_MAGIC, seq, kind, len(body), ts_us, via_b, name_b, 0, reserved)
    crc = zlib.crc32(hdr_zero + body) & 0xFFFFFFFF
    hdr = struct.pack(HDR_FMT, SLF2_MAGIC, seq, kind, len(body), ts_us, via_b, name_b, crc, reserved)
    pad = ((len(body) + 7) & ~7) - len(body)
    return hdr + body + (b"\x00" * pad)


def parse_journal(raw: bytes):
    off = 0
    failed = set()
    slots = {}
    kernels = []
    frames = 0
    while off + HDR_SIZE <= len(raw):
        magic, seq, kind, blen, ts_us, via_b, name_b, crc, res = struct.unpack_from(HDR_FMT, raw, off)
        if magic != SLF2_MAGIC:
            raise ValueError(f"bad magic at 0x{off:x}")
        aligned = (blen + 7) & ~7
        body = raw[off + HDR_SIZE : off + HDR_SIZE + blen]
        via = via_b.split(b"\x00", 1)[0].decode("utf-8", "replace")
        name = name_b.split(b"\x00", 1)[0].decode("utf-8", "replace")
        if kind == 13 and res > 0:
            failed.add(res)
        elif kind == 7:
            slots[res] = (seq, via, name, body, ts_us)
        elif kind == 8:
            kernels.append((seq, via, name, body, ts_us, res))
        frames += 1
        off += HDR_SIZE + aligned

    live_slots = {s: v for s, v in sorted(slots.items()) if v[0] not in failed}
    live_kernels = [k for k in kernels if k[0] not in failed]
    if not live_kernels:
        raise RuntimeError("no live KEXEC kernel found in source journal")
    return frames, live_slots, live_kernels[-1]


def main() -> int:
    ap = argparse.ArgumentParser(description="Mint a minimal SLF2 reflex cartridge")
    ap.add_argument("source", type=Path, help="Source life.slf2 journal")
    ap.add_argument("output", type=Path, help="Output minimal cartridge .slf2")
    ap.add_argument("--name", default="standup-v1", help="Cartridge identifier")
    ap.add_argument("--role", default="Unitree G1 500Hz supine-to-stand reflex (Stage 1 Nom+V1..V4, 0-LLM hh+embody)", help="Short role description")
    args = ap.parse_args()

    raw = args.source.read_bytes()
    src_sha = hashlib.sha256(raw).hexdigest()
    src_frames, live_slots, kernel = parse_journal(raw)
    k_seq, k_via, k_name, k_body, k_ts, k_res = kernel

    manifest = {
        "cartridge": args.name,
        "role": args.role,
        "minted_at": int(time.time()),
        "source_bytes": len(raw),
        "source_events": src_frames,
        "source_sha256": src_sha,
        "kernel": {"name": k_name, "orig_seq": k_seq, "bytes": len(k_body)},
        "slots": {
            str(s): {"name": v[2], "orig_seq": v[0], "bytes": len(v[3])}
            for s, v in live_slots.items()
        },
        "abi": {
            "restore_table": "call 10 1",
            "run_stage1_all5_zero_wake": "call 10 0x1000000",
            "status": "call 10 0",
            "direct_s2_nominal_1500t": "call 1 0x5dc002",
        },
    }
    manifest_bytes = json.dumps(manifest, separators=(",", ":")).encode("utf-8")

    out = bytearray()
    seq = 1
    out += pack_frame(seq, 1, "mint", "cartridge/manifest", manifest_bytes, reserved=0, ts_us=int(time.time() * 1e6))
    seq += 1

    for slot_idx, (orig_seq, via, name, body, ts_us) in live_slots.items():
        out += pack_frame(seq, 7, via, name, body, reserved=slot_idx, ts_us=ts_us)
        seq += 1

    out += pack_frame(seq, 8, k_via, k_name, k_body, reserved=k_res, ts_us=k_ts)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(bytes(out))

    meta_path = args.output.with_suffix(".json")
    manifest["cartridge_bytes"] = len(out)
    manifest["cartridge_events"] = seq
    manifest["cartridge_sha256"] = hashlib.sha256(out).hexdigest()
    meta_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(
        f"Minted {args.output} ({len(out):,} B, {seq} frames; "
        f"{len(raw)/len(out):.1f}x smaller than {len(raw):,} B source)"
    )
    print(f"Manifest: {meta_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
