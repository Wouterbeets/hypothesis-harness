"""A steered bet needs its id in every answer: a body that stops offering it has given it up."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from hh.embody import Loop
from hh.runner import RunConfig, _build_wake_prompt, run_harness


def go(name, act=1):
    return {name: {"act": act, "steer": True, "within": 10, "expect": {"done": True}}}


def renames(state):
    return go("a" if state["t"] < 4 else "b", state["t"])


class SteerTest(unittest.TestCase):
    def run_ticks(self, propose, n):
        loop = Loop()
        return loop, [json.loads(json.dumps(loop.tick({"t": t, "done": False}, propose))) for t in range(n)]

    def test_a_bet_no_longer_offered_is_missed_at_once_and_the_next_one_acts(self):
        loop, steps = self.run_ticks(renames, 8)
        self.assertEqual([s["bet"]["act"] if s["bet"] else s["steer"] for s in steps], list(range(8)))
        self.assertEqual([s["wake"] for s in steps], [None] * 4 + ["miss"] + [None] * 3)
        self.assertEqual(steps[4]["result"], {"id": "a", "expect": {"done": True}, "kept": False, "dropped": True})
        self.assertEqual(dict(loop.score)["a"][1], 1.0 + 1)

    def test_offering_nothing_is_a_miss_but_none_is_not(self):
        for answer, wake in (({}, "miss"), (None, None)):
            loop, steps = self.run_ticks(lambda s: go("a") if s["t"] < 2 else answer, 3)
            self.assertEqual(steps[2]["wake"], wake)
            self.assertEqual(bool(loop.pending), answer is None)

    def test_a_bet_without_steer_is_left_alone(self):
        plain = lambda s: {k: dict(p, steer=False) for k, p in renames(s).items()}
        _, steps = self.run_ticks(plain, 8)
        self.assertEqual([s["wake"] for s in steps], [None] * 8)

    def test_replay_restores_the_same_loop(self):
        for cut in range(1, 9):
            live, steps = self.run_ticks(renames, cut)
            again = Loop()
            again.replay(json.dumps({"name": "embody.step", "payload": s}) for s in steps)
            self.assertEqual(
                [dict(live.score), live.pending, live.last], [dict(again.score), again.pending, again.last]
            )

    def run_world(self, body):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "world.py").write_text(
                "import json, sys\n"
                "for t in range(8):\n"
                "    print(json.dumps({'t': t, 'done': False}), flush=True)\n"
                "    sys.stdin.readline()\n"
            )
            (root / "run/body").mkdir(parents=True)
            (root / "run/body/propose.py").write_text(body)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                summary = run_harness(RunConfig(root / "world.py", [], root / "run", world_python=sys.executable))
            return summary, err.getvalue()

    def test_the_run_says_so(self):
        summary, err = self.run_world(
            "def propose(s):\n"
            "    return {'ab'[s['t'] >= 4]: {'act': 1, 'steer': True, 'within': 10, 'expect': {'done': True}}}\n"
        )
        self.assertEqual(summary["missed"], 1)
        self.assertIn("step 5: bet 'a' missed: it was open with `steer`", err)

    def test_a_crash_leaves_the_bet_open(self):
        summary, err = self.run_world(
            "def propose(s):\n"
            "    if s['t'] == 4: raise ValueError('boom')\n"
            "    return {'a': {'act': 1, 'steer': True, 'within': 10, 'expect': {'done': True}}}\n"
        )
        self.assertEqual(summary["missed"], 0)
        self.assertIn("boom", err)

    def test_the_prompt_explains_it(self):
        packet = {"reason": "miss", "state": {}, "result": {"id": "a", "kept": False, "dropped": True}}
        head = lambda p: _build_wake_prompt(1, p, "/work", "/w.json").split("## Harness & kernel source")[0]
        self.assertIn("stopped offering this id", head(packet))
        del packet["result"]["dropped"]
        self.assertNotIn("stopped offering this id", head(packet))


if __name__ == "__main__":
    unittest.main()
