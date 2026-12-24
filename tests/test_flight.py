import json
import unittest

from hh.embody import Loop


def bet(job, tick, act="fast"):
    return {"act": act, "async": True, "expect": {"receipts": [{"job": job, "ok": True}]},
            "until": {"receipts": [{"job": job}]}, "void": {"tick": tick + 6}, "within": 12}


class TestFlight(unittest.TestCase):
    def run_ticks(self, states):
        loop, steps = Loop(), []
        for s in states:
            steps.append(json.loads(json.dumps(loop.tick(s, lambda s: {"fast": bet(s["job"], s["tick"])}))))
        return loop, steps

    def states(self):
        ok = lambda j, k=True: {"job": j, "ok": k, "impl": "fast"}
        got = {2: [ok("j0")], 3: [ok("j1", False), ok("j2")], 5: [ok("j4")]}  # j3 is lost
        return [{"subject": "AB"[t % 2], "tick": t, "job": f"j{t}", "receipts": got.get(t, [])} for t in range(12)]

    def test_never_blocks_and_blames_the_right_job(self):
        loop, steps = self.run_ticks(self.states())
        self.assertTrue(all(s["bet"] for s in steps))
        settled = [r for s in steps for r in s.get("results") or [s["result"]] if r]
        self.assertEqual([(r["expect"]["receipts"][0]["job"], r["kept"]) for r in settled],
                         [("j0", True), ("j1", False), ("j2", True), ("j4", True)])

    def test_lost_receipt_is_void_not_missed(self):
        loop, _ = self.run_ticks(self.states())
        self.assertNotIn("j3", [b["expect"]["receipts"][0]["job"] for _, b in loop.flight])

    def test_replay_restores_scores_and_open_bets(self):
        states = self.states()
        for cut in range(1, len(states)):
            live, steps = self.run_ticks(states[:cut])
            again = Loop()
            again.replay(json.dumps({"name": "embody.step", "payload": s}) for s in steps)
            self.assertEqual(dict(live.score), dict(again.score))
            self.assertEqual(json.dumps(live.flight), json.dumps(again.flight))

    def test_nested_values_are_contained(self):
        loop = Loop()
        loop.tick({"x": 0}, lambda s: {"a": {"act": 1, "expect": {"d": {"k": 1}}}})
        self.assertTrue(loop.tick({"d": {"k": 1, "z": 2}}, lambda s: {})["result"]["kept"])

    def test_a_missed_async_bet_wakes(self):
        _, steps = self.run_ticks(self.states())
        self.assertEqual([s["state"]["tick"] for s in steps if s["wake"]], [3])


if __name__ == "__main__":
    unittest.main()
