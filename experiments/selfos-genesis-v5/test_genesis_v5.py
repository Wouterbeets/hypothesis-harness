#!/usr/bin/env python3
"""Black-box /dev/kvm verification suite for Genesis V5.

Covers:
  1. chisel + call (ret + rdtsc + ASCII out)
  2. Built-in 64-bit IDT exact-RIP rollback on slot #UD (slot0+0x2, vec=6)
  3. Built-in 64-bit IDT exact-RIP rollback on KEXEC kernel #PF (kernel+0x3, vec=14, cr2)
  4. Successful KEXEC kernel handoff with PORT_HEARTBEAT
  5. Guest PORT_DISK valid SLF2 append stays synced with Gen 0 across cold reboot
  6. Jacob's Ladder `forge` self-built translator
  7. Hard hardware wake cap stops infinite fault-rollback wake loops at exact N wakes
  8. Hard hardware wake cap stops runaway KEXEC kernels calling PORT_INFER in a loop
  9. Hardware PORT_DISK validator rejects corrupt/bad-CRC/wrong-seq SLF2 writes without bricking journal
"""
from __future__ import annotations

import os
import stat
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BOARD = ROOT / "board"
SEED = ROOT / "seed.bin"
VERIFY = ROOT / "verify_v5.py"


def run_vm(hist: Path, stdin_text: str, extra_args=()):
    return subprocess.run(
        [str(BOARD), *extra_args, str(SEED), str(hist)],
        input=stdin_text,
        text=True,
        capture_output=True,
        timeout=15,
    )


class GenesisV5Tests(unittest.TestCase):
    def test_1_chisel_and_call_slot_with_ret_and_out(self):
        hex_code = (
            "c7 06 4f 4b 00 00\n"    # mov dword [rsi], "OK\0"
            "48 8d 47 10\n"          # lea rax, [rdi + 0x10]
            "c3\n"
        )
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r = run_vm(h, f"chisel slot 0 adder\n{hex_code}END_HEX\ncall 0 0x2a\nquit\n")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("ret=0x3a", r.stdout)
            self.assertIn("out=OK", r.stdout)

    def test_2_idt_exact_rip_rollback_on_slot_ud2(self):
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r = run_vm(h, "chisel slot 0 good\n31 c0 c3\nEND_HEX\nchisel slot 0 bad\n90 90 0f 0b\nEND_HEX\ncall 0\nquit\n")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("#UD (invalid opcode)", r.stderr)
            self.assertIn("vec=6", r.stderr)
            self.assertIn("slot0+0x2", r.stderr)
            self.assertIn("slot 0 @ 0x400000 good", r.stdout)

    def test_3_idt_exact_rip_rollback_on_kexec_kernel_pf(self):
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

    def test_4_successful_kexec_kernel_with_heartbeat_and_verifier(self):
        khex = (
            "8b 04 25 08 00 08 00\n"  # mov eax, [0x80008] (kernel_seq)
            "e7 e6\n"                 # out 0xe6, eax (PORT_HEARTBEAT)
            "b0 4b e6 e9\n"           # 'K' -> console
            "b0 0a e6 e9\n"           # '\n' -> console
            "31 c0 e7 f4 f4\n"        # halt
        )
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r = run_vm(h, f"chisel kernel ok_kern\n{khex}END_HEX\nupgrade\n")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("\nK\n", r.stdout)
            self.assertNotIn("ROLLBACK", r.stderr)
            # Independent external verifier must confirm cold KEXEC boot with NO LLM!
            vr = subprocess.run(
                ["python3", "-B", str(VERIFY), str(h), "--require-kexec"],
                text=True, capture_output=True, timeout=10,
            )
            self.assertEqual(vr.returncode, 0, vr.stderr + vr.stdout)
            self.assertIn("PASS [kexec]", vr.stdout)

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
            vr = subprocess.run(["python3", "-B", str(VERIFY), str(h)], text=True, capture_output=True, timeout=10)
            self.assertEqual(vr.returncode, 0, vr.stderr + vr.stdout)

    def test_6_forge_jacobs_ladder(self):
        tool_hex = "c6 02 31 c6 42 01 c0 c6 42 02 c3 b8 03 00 00 00 c3\n"
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r = run_vm(
                h,
                f"chisel slot 15 emit3\n{tool_hex}END_HEX\n"
                "forge 15 0 forged_zero\nhello\nEND_FORGE\n"
                "call 0 0x123\nquit\n",
            )
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("forged slot 0 forged_zero via slot15 (3 B", r.stdout)
            self.assertIn("ret=0x0", r.stdout)

    def test_7_hard_wake_cap_stops_fault_loop_at_exact_budget(self):
        """Regression for Grumpy Opus #1: a mind that faults on EVERY wake with --cycles 2
        MUST execute at most 2 wakes, NOT 127!"""
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            cnt_file = Path(d) / "wakes.txt"
            mind = Path(d) / "fault_mind.py"
            mind.write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "sys.stdin.read()\n"
                f"open({str(cnt_file)!r}, 'a').write('1\\n')\n"
                "print('chisel slot 0 bad\\n0f 0b\\nEND_HEX\\ncall 0\\nsleep boom')\n"
            )
            mind.chmod(mind.stat().st_mode | stat.S_IXUSR)
            r = run_vm(h, "", ["--infer-cmd", str(mind), "--cycles", "2"])
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            wakes = len(cnt_file.read_text().splitlines())
            self.assertEqual(wakes, 2, f"expected exact 2 wakes, got {wakes}")

    def test_8_hard_wake_cap_stops_runaway_kexec_kernel(self):
        """Regression for Grumpy Opus #1 (post-KEXEC): a native KEXEC kernel calling
        PORT_INFER in an infinite loop MUST be halted by board --max-wakes 3."""
        # Kernel: heartbeat, then infinite loop calling inl(0xe3) (PORT_INFER)
        #   mov eax, [0x80008]; out 0xe6, eax;
        #   loop: mov dword [0x01000000], 2; mov word [0x01000010], 0x6968 ("hi");
        #         in eax, 0xe3; jmp loop
        khex = (
            "8b 04 25 08 00 08 00\n"             # mov eax, [0x80008]
            "e7 e6\n"                            # out 0xe6, eax (PORT_HEARTBEAT)
            "c7 04 25 00 00 00 01 02 00 00 00\n" # mov dword [0x01000000], 2 (prompt_len=2)
            "66 c7 04 25 10 00 00 01 68 69\n"    # mov word [0x01000010], "hi"
            "e5 e3\n"                            # in eax, 0xe3 (PORT_INFER)
            "eb e7\n"                            # jmp -25 (back to mov dword [0x01000000], 2)
        )
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            cnt_file = Path(d) / "k_wakes.txt"
            mind = Path(d) / "ok_mind.py"
            mind.write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "sys.stdin.read()\n"
                f"open({str(cnt_file)!r}, 'a').write('1\\n')\n"
                "print('sleep ok')\n"
            )
            mind.chmod(mind.stat().st_mode | stat.S_IXUSR)
            r = run_vm(
                h,
                f"chisel kernel spam_k\n{khex}END_HEX\nupgrade\n",
                ["--infer-cmd", str(mind), "--max-wakes", "3"],
            )
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("WAKE BUDGET EXHAUSTED (3/3)", r.stderr)
            wakes = len(cnt_file.read_text().splitlines())
            self.assertEqual(wakes, 3, f"expected exact 3 wakes, got {wakes}")

    def test_9_port_disk_rejects_corrupt_slf2_without_bricking_journal(self):
        """Regression for Grumpy Opus #2: a buggy guest slot writing corrupt bytes to
        PORT_DISK MUST be rejected by board.c BEFORE touching disk so the journal stays
        100% valid and relaunches cleanly!"""
        # Bad slot: writes 136 bytes of 0xDEADBEEF to 0x08000000 + inl(0xe1) and calls outl(0xe1, 136)
        bad_writer = (
            "ba e1 00 00 00 ed 89 c0\n"          # inl(0xe1) -> eax = jend
            "48 8d b8 00 00 00 08\n"             # lea rdi, [rax + 0x08000000]
            "c7 07 ef be ad de\n"                # mov dword [rdi], 0xdeadbeef (bad magic!)
            "b8 88 00 00 00 ef\n"                # outl(0xe1, 136)
            "31 c0 c3\n"
        )
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "life.slf2"
            r1 = run_vm(
                h,
                f"chisel slot 0 good\n31 c0 c3\nEND_HEX\n"
                f"chisel slot 0 corruptor\n{bad_writer}END_HEX\n"
                "call 0\nquit\n",
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            self.assertIn("REJECTED invalid PORT_DISK write", r1.stderr)
            self.assertIn("INVALID_SLF2_WRITE", r1.stderr)
            self.assertIn("slot 0 @ 0x400000 good", r1.stdout)

            # Cold relaunch AND independent verifier MUST both succeed with zero corruption!
            r2 = run_vm(h, "brief\nquit\n")
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
            self.assertNotIn("corrupt SLF2", r2.stdout)
            vr = subprocess.run(["python3", "-B", str(VERIFY), str(h)], text=True, capture_output=True, timeout=10)
            self.assertEqual(vr.returncode, 0, vr.stderr + vr.stdout)

    def test_10_poweroff_and_hollow_kernels_rejected_by_verifier(self):
        """Regression for Grumpy Opus #4: a 4-byte kernel that only powers off (no heartbeat)
        AND a hollow kernel that heartbeats then immediately powers off with zero output/brief
        MUST both be rejected by verify_v5.py --require-kexec!"""
        # Case A: 4-byte power-off kernel (xor eax,eax; out 0xf4, eax) — no PORT_HEARTBEAT
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "poweroff.slf2"
            r = run_vm(h, "chisel kernel fake4\n31 c0 e7 f4\nEND_HEX\nquit\n")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            vr = subprocess.run(
                ["python3", "-B", str(VERIFY), str(h), "--require-kexec"],
                text=True, capture_output=True, timeout=10,
            )
            self.assertNotEqual(vr.returncode, 0, "4-byte power-off kernel must NOT pass verifier!")
            self.assertIn("FAIL [kexec]", vr.stderr)

        # Case B: hollow kernel (heartbeats, then immediately powers off with zero output and zero PORT_INFER)
        hollow = "8b 04 25 08 00 08 00\ne7 e6\n31 c0 e7 f4\n"
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "hollow.slf2"
            r = run_vm(h, f"chisel kernel hollow\n{hollow}END_HEX\nquit\n")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            vr = subprocess.run(
                ["python3", "-B", str(VERIFY), str(h), "--require-kexec"],
                text=True, capture_output=True, timeout=10,
            )
            self.assertNotEqual(vr.returncode, 0, "hollow heartbeat+poweroff kernel must NOT pass verifier!")
            self.assertIn("FAIL [kexec]", vr.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
