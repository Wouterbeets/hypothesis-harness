"""Counterexamples from the kitchen runs, reduced to small offline worlds."""

import json
from unittest.mock import Mock

from hh.embody import Loop, Progress
from hh.runner import _init_run_dir, _promote
from test_reflex import HarnessCase


CONTRACT = {"reach_m": 0.025, "progress": {"key": "score", "goal": 2, "within": 3}}
ARM = {"op": "arm_to", "side": "r", "frame": "world", "pos": [1, 2, 3], "tag": "reach"}
MOVE = {
    "reach": {
        "act": ARM,
        "expect": {"nav.status": "ok:reach"},
        "odds": 0.8,
        "within": 20,
    }
}


def script(body):
    return f"(work / 'propose.py').write_text({body!r})\n"


def world(states):
    return f"import json\nfor s in {states!r}:\n    print(json.dumps(s), flush=True)\n    input()\n"


class Contracts(HarnessCase):
    def test_deadline_is_not_reach_even_with_odds_and_replay(self):
        start = {"score": 0, "hh_contract": CONTRACT}
        end = {
            "score": 0,
            "nav": {"status": "ok:reach"},
            "hands": {"r": {"ee_world": [1, 2, 2.69]}},
        }
        summary = self.run_mind(
            script(f"def propose(s): return {MOVE!r}"), world([start, end]), max_wakes=1
        )
        self.assertEqual((summary["missed"], summary["kept"]), (1, 0))
        failure = self.events("embody.wake")[-1]
        self.assertEqual(failure["wake"], "miss")
        self.assertAlmostEqual(failure["result"]["reach"]["error_m"], 0.31)
        with (self.run_dir / "history/checkpoint.jsonl").open() as stream:
            replay = Loop()
            replay.replay(stream)
        self.assertEqual(replay.score, summary["scores"])

    def test_reach_requires_measurement_and_acknowledgement(self):
        for pos, status, kept in [
            ([1, 2, 3.01], "ok:reach", True),
            (None, "ok:reach", False),
            ([1, 2, 3], "unreached:reach", False),
        ]:
            loop = Loop()
            loop.contract = CONTRACT
            loop.tick({}, lambda s: MOVE)
            step = loop.tick(
                {"hands": {"r": {"ee_world": pos}}, "nav": {"status": status}},
                lambda s: None,
            )
            self.assertEqual(step["result"]["kept"], kept)
            self.assertEqual(step["wake"], None if kept else "miss")

    def test_perfect_local_bets_cannot_hide_stall_or_reset_clock_on_swap(self):
        states = [{"t": i, "score": 0 if i < 7 else 2} for i in range(9)]
        states[0]["hh_contract"] = CONTRACT
        mind = script(
            "def propose(s): return {str(s['t']): {'act': 1, 'expect': {'t': s['t']+1}}}"
        )
        summary = self.run_mind(
            mind + "(work / 'rev').write_text(str(wake['wake']))", world(states)
        )
        self.assertEqual(summary["missed"], 0)
        self.assertEqual(
            [
                e["state"]["t"]
                for e in self.events("embody.wake")
                if e["wake"] == "stalled"
            ],
            [3, 6],
        )
        self.assertTrue(self.events("embody.step")[-1]["complete"])
        self.assertTrue(
            (self.run_dir / "history/bodies/before_wake_0002/propose.py").is_file()
        )

    def test_score_oscillation_does_not_count_as_progress(self):
        watch = Progress(CONTRACT["progress"])
        self.assertEqual(
            [bool(watch.observe({"score": n})) for n in [0, 1, 0, 1, 0]],
            [False] * 4 + [True],
        )

    def test_incomplete_turn_is_not_a_patch(self):
        mind = script("def propose(s): return {'x': {'act': 1, 'expect': {'n': 5}}}")
        summary = self.run_mind(mind + "raise SystemExit(1)", max_wakes=1)
        self.assertEqual(summary["promotions"], 0)
        self.assertIn("incomplete", self.rejection())

    def test_already_true_and_zero_priority_are_not_coverage(self):
        mind = script(
            "def propose(s): return {'x': {'act': 1, 'expect': s}, 'y': {'act': 2, 'expect': {'n': 5}, 'want': 0}}"
        )
        self.assertEqual(self.run_mind(mind, max_wakes=1)["promotions"], 0)
        self.assertIn("no bet selectable", self.rejection())

    def test_cold_start_not_primed_by_replay(self):
        self.run_mind(
            script(
                "def propose(s): return {'go': {'act': 1, 'expect': {'n': s['n']+1}}} if s['n'] < 2 else {}"
            ),
            max_wakes=1,
        )
        mind = script(
            "ready=False\ndef propose(s):\n global ready\n ready |= s['n']<2\n return {'go': {'act':1,'expect':{'n':s['n']+1}}} if ready else {}"
        )
        self.assertEqual(self.run_mind(mind, max_wakes=1)["promotions"], 0)
        self.assertIn("cold start", self.rejection())

    def test_resume_survives_notes_log_replacement_and_preserves_wakes(self):
        self.run_mind(
            script("def propose(s): return {'x': {'act': 1, 'expect': {'n': -1}}}"),
            max_wakes=1,
        )
        packet = self.run_dir / "history/wake_0001.json"
        first = packet.read_bytes()
        (self.run_dir / "state/events.jsonl").write_text("")
        summary = self.run_mind("raise SystemExit(1)", max_wakes=1)
        self.assertEqual(summary["revision"], "r001")
        self.assertEqual(packet.read_bytes(), first)
        second = json.loads((self.run_dir / "history/wake_0002.json").read_text())
        self.assertEqual(second["origin"]["state"]["n"], 0)
        self.assertEqual(second["state"]["n"], 1)

    def test_trusted_world_requires_isolated_agents(self):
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
