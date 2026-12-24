import tempfile
import unittest
from pathlib import Path
import sys

from hh.runner import RunConfig, run_harness
from hh.sandbox import bwrap_available

ROOT = Path(__file__).resolve().parent.parent
THERMOSTAT = ROOT / "examples" / "thermostat.py"
MOCK_MIND = ROOT / "examples" / "mock_mind.py"


class TestEndToEndHarness(unittest.TestCase):
    def _run_case(self, use_bwrap: bool):
        with tempfile.TemporaryDirectory() as tmp:
            summary = run_harness(
                RunConfig(
                    world=THERMOSTAT,
                    mind_cmd=[sys.executable, str(MOCK_MIND)],
                    run_dir=Path(tmp) / "run",
                    use_bwrap=use_bwrap,
                    quiet=True,
                )
            )
            # 1 wake on step 0 (`empty`), 1 wake at flip (`miss`), 0 wakes while bets hold
            self.assertEqual(summary["steps"], 26)
            self.assertEqual(summary["wakes"], 2)
            self.assertEqual(summary["promotions"], 2)
            self.assertEqual(summary["rejections"], 0)
            self.assertEqual(summary["revision"], "r002")
            self.assertGreaterEqual(summary["kept"], 8)
            self.assertEqual(summary["missed"], 1)

            # Verify immutable kernels were preserved
            body = Path(tmp) / "run" / "body"
            self.assertTrue((body / "embody.py").is_file())
            self.assertTrue((body / "self.py").is_file())
            self.assertTrue((body / "propose.py").is_file())

            # Verify deterministic replay from events.jsonl matches live scores identically
            from hh.embody import Loop

            replayed = Loop()
            with (Path(tmp) / "run" / "state" / "events.jsonl").open("r", encoding="utf-8") as fh:
                replayed.replay(fh)
            self.assertEqual({k: list(v) for k, v in replayed.score.items()}, summary["scores"])

    def test_e2e_nosandbox(self):
        self._run_case(use_bwrap=False)

    @unittest.skipUnless(bwrap_available(), "bwrap not installed on this host")
    def test_e2e_bwrap(self):
        self._run_case(use_bwrap=True)

    def test_gate_rejects_modifying_immutable_embody(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_mind = Path(tmp) / "bad_mind.py"
            bad_mind.write_text(
                "import os; from pathlib import Path\n"
                "Path(os.environ['HH_WORK'], 'embody.py').write_text('# hacked')\n",
                encoding="utf-8",
            )
            summary = run_harness(
                RunConfig(
                    world=THERMOSTAT,
                    mind_cmd=[sys.executable, str(bad_mind)],
                    run_dir=Path(tmp) / "run",
                    max_steps=3,
                    max_wakes=1,
                    use_bwrap=False,
                    quiet=True,
                )
            )
            self.assertEqual(summary["promotions"], 0)
            self.assertEqual(summary["rejections"], 1)


if __name__ == "__main__":
    unittest.main()
