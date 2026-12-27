"""Regression tests for minds that leave children behind and for resumed runs."""
import textwrap
import time
import unittest

from test_reflex import HarnessCase

INC = """
    (work / "propose.py").write_text(
        "def propose(s): return {'inc': {'act': 'x', 'expect': {'n': s['n'] + 1}}}\\n"
    )
"""


class TestLifecycle(HarnessCase):
    def test_mind_timeout_kills_its_children(self):
        t0 = time.monotonic()
        self.run_mind(
            "import subprocess; subprocess.Popen(['sleep', '20']).wait()",
            max_wakes=1,
            max_steps=1,
            mind_timeout_s=1.0,
        )
        self.assertLess(time.monotonic() - t0, 10)
        self.assertEqual(self.events("body.rejected")[0]["rc"], 124)

    def test_resume_voids_the_open_bet(self):
        self.run_mind(INC, max_steps=3)
        summary = self.run_mind(INC, max_steps=3)  # the world restarts at n=0
        self.assertEqual((summary["wakes"], summary["kept"], summary["missed"]), (0, 2, 0))

    def test_replay_matches_the_live_loop_after_a_resume_and_a_promotion(self):
        from hh.embody import Loop
        from hh.runner import replay_log

        for _ in range(3):
            summary = self.run_mind(INC, max_steps=3)
        loop = Loop()
        with (self.run_dir / "state" / "events.jsonl").open() as log:
            replay_log(loop, log)
        self.assertEqual({k: list(v) for k, v in loop.score.items()}, summary["scores"])

    def test_a_finished_mind_is_not_held_up_by_its_children(self):
        t0 = time.monotonic()
        summary = self.run_mind("import subprocess; subprocess.Popen(['sleep', '20'])" + "\n" + textwrap.dedent(INC), max_steps=1)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertEqual(summary["promotions"], 1)

    def test_a_run_started_by_an_older_version_can_still_promote(self):
        self.run_mind("raise SystemExit(1)", max_steps=1)
        (self.run_dir / "body" / "embody.py").write_text("# an older kernel\n")
        self.assertEqual(self.run_mind(INC, max_steps=3)["promotions"], 1)


if __name__ == "__main__":
    unittest.main()
