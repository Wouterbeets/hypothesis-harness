import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from hh.sandbox import BwrapBuilder, bwrap_available


class TestBwrapSandbox(unittest.TestCase):
    @unittest.skipUnless(bwrap_available(), "bwrap not installed on this host")
    def test_bwrap_isolates_home_and_allows_rw_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            work.mkdir()
            ro_dir = Path(tmp) / "ro"
            ro_dir.mkdir()
            (ro_dir / "secret.txt").write_text("read-only-data", encoding="utf-8")

            argv, fds = (
                BwrapBuilder(hostname="hh-test")
                .net(False)
                .tmpfs("/home")
                .mount_toolchain(sys.executable)
                .ro(ro_dir, "/ro")
                .rw(work, "/work")
                .memfd_file("/home/agent/token.txt", b"ephemeral-ok", perms=0o600)
                .chdir("/work")
                .env("HOME", "/home/agent")
                .build(
                    [
                        str(Path(sys.executable).resolve()),
                        "-c",
                        (
                            "from pathlib import Path; "
                            "Path('/work/out.txt').write_text(Path('/ro/secret.txt').read_text() + '|' + Path('/home/agent/token.txt').read_text()); "
                            "print('OK')"
                        ),
                    ]
                )
            )
            try:
                res = subprocess.run(argv, pass_fds=tuple(fds), capture_output=True, text=True, check=True)
            finally:
                for fd in fds:
                    os.close(fd)

            self.assertEqual(res.stdout.strip(), "OK")
            self.assertEqual((work / "out.txt").read_text(encoding="utf-8"), "read-only-data|ephemeral-ok")


if __name__ == "__main__":
    unittest.main()
