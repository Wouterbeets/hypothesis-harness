#!/usr/bin/env python3
"""Black-box /dev/kvm verification suite for Genesis V4 (domain-blind Gen0 + exact-RIP IDT)."""
from __future__ import annotations

import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BOARD = ROOT / "board"
SEED = ROOT / "seed.bin"


def run_vm(hist: Path, stdin_text: str, extra_args=()):
    return subprocess.run(
        [str(BOARD), *extra_args, str(SEED), str(hist)],
        input=stdin_text,
        text=True,
        capture_output=True,
        timeout=15,
    )


class GenesisV4Tests(unittest.TestCase):
    def test_1_chisel_and_call_slot_with_ret_and_out(self):
        # fn(rdi=arg, rsi=out_buf, edx=cap): write "OK\0" to [rsi], return rdi + 0x10
        hex_code = (
            "c7 06 4f 4b 00 00\n"    # mov dword [rsi], 0x00004b4f ("OK\0")
            "48 8d 47 10\n"          # lea rax, [rdi + 0x10]
            "c3\n"                   # ret
        )
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r = run_vm(h, f"chisel slot 0 adder\n{hex_code}END_HEX\ncall 0 0x2a\nquit\n")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("ret=0x3a", r.stdout)
            self.assertIn("out=OK", r.stdout)

    def test_2_idt_exact_rip_rollback_on_slot_ud2(self):
        # 2 NOPs (0x90 0x90) then UD2 (0x0f 0x0b) -> exact RIP = slot0+0x2, vec=6 (#UD)!
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r = run_vm(h, "chisel slot 0 good\n31 c0 c3\nEND_HEX\nchisel slot 0 bad\n90 90 0f 0b\nEND_HEX\ncall 0\nquit\n")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("#UD (invalid opcode)", r.stderr)
            self.assertIn("vec=6", r.stderr)
            self.assertIn("slot0+0x2", r.stderr)
            self.assertIn("slot 0 @ 0x400000 good", r.stdout)

    def test_3_idt_exact_rip_rollback_on_kexec_kernel_pf(self):
        # Kernel @ 0x00100000: 3 NOPs then mov rax, [0x70000000] (unmapped -> #PF vec=14, cr2=0x70000000, rip=kernel+0x3!)
        # 90 90 90 | 48 a1 00 00 00 70 00 00 00 00 (or mov eax, [0x70000000]: 8b 04 25 00 00 00 70)
        khex = "90 90 90\n8b 04 25 00 00 00 70\n"
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r = run_vm(h, f"chisel kernel pf_kern\n{khex}END_HEX\nupgrade\nquit\n")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("#PF (page fault)", r.stderr)
            self.assertIn("vec=14", r.stderr)
            self.assertIn("kernel+0x3", r.stderr)
            self.assertIn("cr2=0x70000000", r.stderr)
            self.assertIn("[rollback]", r.stdout)

    def test_4_successful_kexec_kernel_with_heartbeat(self):
        # Clean kernel @ 0x00100000:
        #   mov eax, [0x00080008] (fi->kernel_seq); out 0xe6, eax (PORT_HEARTBEAT);
        #   mov al, 'K'; out 0xe9, al; mov al, '\n'; out 0xe9, al;
        #   xor eax, eax; out 0xf4, eax (PORT_POWER halt); hlt
        khex = (
            "8b 04 25 08 00 08 00\n"  # mov eax, [0x80008]
            "e7 e6\n"                 # out 0xe6, eax (PORT_HEARTBEAT)
            "b0 4b e6 e9\n"           # mov al, 'K'; out 0xe9, al
            "b0 0a e6 e9\n"           # mov al, '\n'; out 0xe9, al
            "31 c0 e7 f4 f4\n"        # xor eax, eax; out 0xf4, eax; hlt
        )
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r = run_vm(h, f"chisel kernel ok_kern\n{khex}END_HEX\nupgrade\n")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("\nK\n", r.stdout)
            self.assertNotIn("ROLLBACK", r.stderr)

    def test_5_guest_port_disk_append_syncs_with_gen0(self):
        body = b"guest_ok"
        via = b"selfos".ljust(32, b"\x00")
        name = b"guest.append".ljust(64, b"\x00")
        hdr0 = struct.pack("<4IQ32s64s2I", 0x32464C53, 4, 5, len(body), 1234, via, name, 0, 0)
        crc = zlib.crc32(hdr0 + body) & 0xFFFFFFFF
        frame = struct.pack("<4IQ32s64s2I", 0x32464C53, 4, 5, len(body), 1234, via, name, crc, 0) + body
        asset_hex = " ".join(f"{b:02x}" for b in frame)
        writer_hex = (
            "ba e1 00 00 00 ed 89 c0\n"
            "48 8d b8 00 00 00 08\n"
            "be 00 00 a0 00 b9 88 00 00 00 fc f3 a4\n"
            "b8 88 00 00 00 ef 31 c0 c3\n"
        )
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r1 = run_vm(
                h,
                f"chisel asset gf\n{asset_hex}\nEND_HEX\n"
                f"chisel slot 0 wr\n{writer_hex}END_HEX\n"
                "call 0\nhear after_guest ok\nquit\n",
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            self.assertIn("ok #6 fact after_guest", r1.stdout)
            r2 = run_vm(h, "log\nquit\n")
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
            self.assertNotIn("corrupt SLF2", r2.stdout)
            self.assertIn("#4 fact selfos guest.append", r2.stdout)
            self.assertIn("#6 fact console after_guest", r2.stdout)

    def test_6_forge_jacobs_ladder(self):
        # Minimal 22B translator in slot 15: emits 3 bytes `31 c0 c3` regardless of input
        tool_hex = "c6 02 31 c6 42 01 c0 c6 42 02 c3 b8 03 00 00 00 c3\n"
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r = run_vm(
                h,
                f"chisel slot 15 emit3\n{tool_hex}END_HEX\n"
                "forge 15 0 forged_zero\nhello_dsl\nEND_FORGE\n"
                "call 0 0x123\nquit\n",
            )
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("forged slot 0 forged_zero via slot15 (3 B", r.stdout)
            self.assertIn("ret=0x0", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
