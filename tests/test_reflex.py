"""Regression tests for the reflex jail, the promotion gate, and world I/O."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import Mock

from hh.runner import RunConfig, _init_run_dir, _promote, run_harness
from hh.sandbox import bwrap_available

ROOT = Path(__file__).resolve().parent.parent

COUNTER = """
    from hh import World
    class W(World):
        def reset(self):
            self.n = 0
            return {"n": 0}
        def step(self, action):
            self.n += 1
            return None if self.n > 5 else {"n": self.n}
    raise SystemExit(W().run())
"""


class HarnessCase(unittest.TestCase):
    use_bwrap = False

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.run_dir = self.tmp / "run"

    def write(self, name: str, source: str) -> Path:
        path = self.tmp / name
        path.write_text(textwrap.dedent(source), encoding="utf-8")
        return path

    def run_mind(self, mind: str, world: str = COUNTER, **cfg) -> dict:
        """Run with a mind script that gets `work` (Path) and `wake` (dict) predefined."""
        prelude = (
            "import json, os\nfrom pathlib import Path\n"
            "work = Path(os.environ['HH_WORK'])\n"
            "wake = json.loads(Path(os.environ['HH_WAKE_FILE']).read_text())\n"
        )
        mind_py = self.write("mind.py", prelude + textwrap.dedent(mind))
        opts = dict(use_bwrap=self.use_bwrap, quiet=True)
        opts.update(cfg)
        return run_harness(
            RunConfig(
                world=self.write("world.py", world),
                mind_cmd=[sys.executable, str(mind_py)],
                run_dir=self.run_dir,
                **opts,
            )
        )

    def events(self, name: str) -> list[dict]:
        lines = (self.run_dir / "state" / "events.jsonl").read_text().splitlines()
        return [e["payload"] for e in map(json.loads, lines) if e["name"] == name]

    def rejection(self) -> str:
        return self.events("body.rejected")[0]["reason"]


class TestReflex(HarnessCase):
    def test_edited_helper_module_is_reloaded(self):
        summary = self.run_mind(
            """
            (work / "helper.py").write_text(f"V = {wake['wake']}\\n")
            (work / "propose.py").write_text(
                "import helper\\n"
                "def propose(s): return {f'v{helper.V}': {'act': 'x', 'expect': {'n': -1}}}\\n"
            )
            """,
            max_wakes=3,
        )
        self.assertEqual(summary["promotions"], 3)
        self.assertEqual(sorted(summary["scores"]), ["v1", "v2", "v3"])

    def test_crash_wakes_mind_with_traceback_and_recovers(self):
        summary = self.run_mind(
            """
            guard = "" if wake["reason"] == "error" else "    if s['n'] == 2: 1 / 0\\n"
            (work / "propose.py").write_text(
                "def propose(s):\\n" + guard +
                "    return {'inc': {'act': 'x', 'expect': {'n': s['n'] + 1}}}\\n"
            )
            """
        )
        self.assertEqual((summary["steps"], summary["wakes"], summary["promotions"]), (6, 2, 2))
        self.assertEqual((summary["kept"], summary["missed"]), (5, 0))
        wake = json.loads((self.run_dir / "history" / "wake_0002.json").read_text())
        self.assertEqual(wake["reason"], "error")
        self.assertIn("ZeroDivisionError", wake["error"])

    def test_dying_process_is_an_error_not_a_crash(self):
        summary = self.run_mind(
            """
            (work / "propose.py").write_text(
                "import os\\n"
                "def propose(s):\\n"
                "    if s['n'] == 2: os._exit(7)\\n"
                "    return {'inc': {'act': 'x', 'expect': {'n': s['n'] + 1}}}\\n"
            )
            """,
            max_wakes=1,
        )
        self.assertEqual(summary["steps"], 6)
        errors = [e["error"] for e in self.events("embody.wake") if e["wake"] == "error"]
        self.assertEqual(len(errors), 1)  # restarted and betting again on the next state
        self.assertIn("exit status 7", errors[0])

    def test_live_timeout_is_an_error_not_a_crash(self):
        summary = self.run_mind(
            """
            (work / "propose.py").write_text(
                "import time\\n"
                "def propose(s):\\n"
                "    if s['n'] == 2: time.sleep(60)\\n"
                "    return {'inc': {'act': 'x', 'expect': {'n': s['n'] + 1}}}\\n"
            )
            """,
            max_wakes=1,
            reflex_timeout_s=1.0,
        )
        self.assertEqual(summary["steps"], 6)
        errors = [e["error"] for e in self.events("embody.wake") if e["wake"] == "error"]
        self.assertEqual(len(errors), 1)
        self.assertIn("longer than 1s", errors[0])

    def test_prints_do_not_corrupt_the_protocol(self):
        summary = self.run_mind(
            """
            (work / "propose.py").write_text(
                "import os\\n"
                "def propose(s):\\n"
                "    print('debug'); os.system('echo noise')\\n"
                "    return {'inc': {'act': 'x', 'expect': {'n': s['n'] + 1}}}\\n"
            )
            """
        )
        self.assertEqual((summary["wakes"], summary["kept"]), (1, 5))


class TestGate(HarnessCase):
    def test_rejects_unchanged_body(self):
        summary = self.run_mind("raise SystemExit(2)", max_wakes=1)
        self.assertEqual((summary["promotions"], summary["rejections"]), (0, 1))
        self.assertIn("unchanged", self.rejection())

    def test_rejects_no_bets_after_empty_wake(self):
        self.run_mind("(work / 'propose.py').write_text('def propose(s): return {}\\n')", max_wakes=1)
        self.assertIn("no bet", self.rejection())

    def test_rejects_hanging_reflex(self):
        self.run_mind(
            "(work / 'propose.py').write_text('import time\\ndef propose(s): time.sleep(60)\\n')",
            max_wakes=1,
            reflex_timeout_s=1.0,
        )
        self.assertIn("longer than 1s", self.rejection())

    def test_rejects_syntax_error_in_helper(self):
        self.run_mind("(work / 'helper.py').write_text('def (')", max_wakes=1)
        self.assertIn("syntax error in helper.py", self.rejection())

    def test_rejects_symlink_to_host_file(self):
        secret = self.write("secret.txt", "host-only")
        self.run_mind(
            f"""
            (work / "loot").symlink_to({str(secret)!r})
            (work / "propose.py").write_text("def propose(s): return None\\n")
            """,
            max_wakes=1,
        )
        self.assertIn("loot is not a regular file", self.rejection())
        self.assertFalse((self.run_dir / "body" / "loot").exists())

    def test_incomplete_turn_is_not_promoted(self):
        summary = self.run_mind(
            "(work / 'propose.py').write_text(\"def propose(s): return {'x': {'act': 1, 'expect': {'n': 5}}}\\n\")\n"
            "raise SystemExit(1)",
            max_wakes=1,
        )
        self.assertEqual(summary["promotions"], 0)
        self.assertIn("incomplete", self.rejection())

    def test_already_true_and_zero_priority_are_not_coverage(self):
        summary = self.run_mind(
            "(work / 'propose.py').write_text("
            "\"def propose(s): return {'x': {'act': 1, 'expect': s}, 'y': {'act': 2, 'expect': {'n': 5}, 'want': 0}}\\n\")",
            max_wakes=1,
        )
        self.assertEqual(summary["promotions"], 0)
        self.assertIn("no bet selectable", self.rejection())

    def test_cold_start_not_primed_by_replay(self):
        self.run_mind(
            "(work / 'propose.py').write_text("
            "\"def propose(s): return {'go': {'act': 1, 'expect': {'n': s['n'] + 1}}} if s['n'] < 2 else {}\\n\")",
            max_wakes=1,
        )
        summary = self.run_mind(
            "(work / 'propose.py').write_text("
            "\"ready = False\\ndef propose(s):\\n global ready\\n ready |= s['n'] < 2\\n "
            "return {'go': {'act': 1, 'expect': {'n': s['n'] + 1}}} if ready else {}\\n\")",
            max_wakes=1,
        )
        self.assertEqual(summary["promotions"], 0)
        self.assertIn("cold start", self.rejection())

    def test_replay_rejects_lost_coverage_and_retry_fixes_it(self):
        good = "{'go': {'act': 'go', 'expect': {'n': s['n'] + 1}}}"
        summary = self.run_mind(
            f"""
            def write(code): (work / "propose.py").write_text(code)
            if wake["reason"] == "empty":
                if wake["state"]["n"] == 0:
                    write("def propose(s): return {{}} if s['n'] == 3 else {good}\\n")
                else:
                    fixed = "def propose(s): return {good}\\n"
                    write(fixed if wake.get("rejected") else "def propose(s): return {good} if s['n'] == 3 else {{}}\\n")
            """,
        )
        self.assertEqual((summary["wakes"], summary["promotions"], summary["rejections"]), (2, 2, 0))
        self.assertIn("no bet for", (self.run_dir / "history" / "wake_0002.json").read_text())

    def test_trusted_world_requires_isolated_agents(self):
        if self.use_bwrap:
            return
        with self.assertRaisesRegex(RuntimeError, "requires bwrap"):
            self.run_mind("pass", trusted_world=True)

    def test_failed_warm_rolls_back(self):
        paths = _init_run_dir(self.run_dir)
        before = (paths["body"] / "propose.py").read_bytes()
        (paths["try"] / "propose.py").write_text("broken")
        worker = Mock()
        worker.warm.side_effect = RuntimeError("bad import")
        with self.assertRaises(RuntimeError):
            _promote(paths, 1, lambda: worker)
        self.assertEqual((paths["body"] / "propose.py").read_bytes(), before)
        worker.close.assert_called_once()


@unittest.skipUnless(bwrap_available(), "bwrap not installed on this host")
class TestReflexBwrap(TestReflex):
    use_bwrap = True

    def test_reflex_cannot_reach_host(self):
        secret = self.write("secret.txt", "host-only")
        out = self.tmp / "ESCAPED"
        os.environ["ANTHROPIC_API_KEY"] = "test-key"
        self.addCleanup(os.environ.pop, "ANTHROPIC_API_KEY")
        # The reflex reports what it can see through its bet, in both dry run and live loop
        reflex = f"""
import os, socket
def attempt(fn):
    try:
        fn()
        return True
    except OSError:
        return False
def propose(s):
    seen = {{
        "host": socket.gethostname(),
        "write_host": attempt(lambda: open({str(out)!r}, "w")),
        "read_host": attempt(lambda: open({str(secret)!r})),
        "write_body": attempt(lambda: open("/work/propose.py", "a")),
        "net": attempt(lambda: socket.create_connection(("1.1.1.1", 53), 1)),
        "key": "ANTHROPIC_API_KEY" in os.environ,
    }}
    return {{"probe": {{"act": seen, "expect": {{"n": -1}}}}}}
"""
        summary = self.run_mind(f"(work / 'propose.py').write_text({reflex!r})", max_steps=1)
        self.assertEqual(summary["promotions"], 1)
        self.assertEqual(
            self.events("embody.wake")[0]["bet"]["act"],
            {
                "host": "hh-reflex",
                "write_host": False,
                "read_host": False,
                "write_body": False,
                "net": False,
                "key": False,
            },
        )
        self.assertFalse(out.exists())


@unittest.skipUnless(bwrap_available(), "bwrap not installed on this host")
class TestGateBwrap(TestGate):
    use_bwrap = True


class TestWorldAndCli(HarnessCase):
    def test_chatty_world_stderr_does_not_deadlock(self):
        world = self.write(
            "loud.py",
            """
            import sys
            sys.stderr.write("x" * 300000)
            print('{"n": 0}', flush=True)
            sys.stdin.readline()
            """,
        )
        cmd = [sys.executable, "-m", "hh", "run", str(world), "--no-sandbox", "--dir", str(self.run_dir)]
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=20)
        self.assertEqual(res.returncode, 0, res.stderr[-500:])
        self.assertGreaterEqual(res.stderr.count("x"), 300000)

    def _quickstart(self, *flags):
        # Exactly the README command, relative paths included
        cmd = [sys.executable, "bin/hh", "run", "examples/thermostat.py", "--json", "--dir", str(self.run_dir)]
        cmd += [*flags, "--", "python3", "examples/mock_mind.py"]
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30)
        summary = json.loads(res.stdout)
        self.assertEqual((summary["wakes"], summary["promotions"], summary["missed"]), (2, 2, 1), res.stderr)

    def test_readme_quickstart_without_bwrap(self):
        self._quickstart("--no-sandbox")

    def test_readme_quickstart(self):
        self._quickstart()

    def test_failed_mind_is_reported(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.run_mind("raise SystemExit('no such model')", max_wakes=1, quiet=False)
        self.assertIn("mind exited rc=1: no such model", err.getvalue())


if __name__ == "__main__":
    unittest.main()
