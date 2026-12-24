"""What a bet can say, when a miss wakes the mind, and what the gate replays."""
import textwrap
import unittest

from hh.embody import Loop
from hh.reflex import validate_proposals
from test_reflex import HarnessCase


def bet(act="go", within=1, **kw):
    return {"act": act, "within": within, **kw}


class TestBets(unittest.TestCase):
    def play(self, states, proposals):
        """Tick through `states`; `proposals` is a dict, or a function of the state."""
        loop = Loop()
        propose = proposals if callable(proposals) else lambda _: proposals
        return loop, [loop.tick(s, propose) for s in states]

    def test_range_expectations(self):
        warm = {"w": bet(expect={"t": {"min": 19, "max": 21}})}
        for t, kept in ((18.9, False), (19, True), (20.4, True), (21.1, False), (True, False), ("20", False)):
            _, steps = self.play([{"t": 0}, {"t": t}], warm)
            self.assertEqual(steps[1]["result"]["kept"], kept, t)
        _, steps = self.play([{"t": 0}, {"t": 99}], {"w": bet(expect={"t": {"min": 19}})})
        self.assertTrue(steps[1]["result"]["kept"])
        box = {"min": 0, "max": 3}  # a plain value that looks like a range still matches itself
        _, steps = self.play([{"box": 0}, {"box": box}], lambda s: {"b": bet(expect={"box": box, "k": 1})})
        self.assertFalse(steps[1]["result"]["kept"])
        _, steps = self.play([{"box": None}, {"box": box}], {"b": bet(expect={"box": box})})
        self.assertTrue(steps[1]["result"]["kept"])
        with self.assertRaises(ValueError):
            validate_proposals({"w": bet(expect={"t": {"min": "19"}})})

    def test_hold_needs_every_step(self):
        up = {"up": bet(expect={"up": True}, within=3, hold=True)}
        on, off = {"up": True}, {"up": False}
        _, steps = self.play([on, on, on, on], up)
        self.assertEqual([s["result"] and s["result"]["kept"] for s in steps], [None, None, None, True])
        _, steps = self.play([on, on, off], up)
        self.assertFalse(steps[2]["result"]["kept"])

    def test_a_bet_that_already_holds_is_skipped_without_hold(self):
        _, steps = self.play([{"up": True}], {"up": bet(expect={"up": True})})
        self.assertEqual(steps[0]["wake"], "empty")

    def test_steer_acts_on_every_step_of_one_bet(self):
        def propose(s):
            return {"fill": bet(act=s["n"], expect={"full": True}, within=3, steer=True)}
        _, steps = self.play([{"n": n, "full": n == 3} for n in range(4)], propose)
        self.assertEqual([s["steer"] for s in steps[1:3]], [1, 2])
        self.assertTrue(steps[3]["result"]["kept"])

    def test_bet_on_doing_nothing(self):
        idle = {"rest": bet(act=None, expect={"n": 1})}
        validate_proposals(idle)
        _, steps = self.play([{"n": 0}, {"n": 1}], idle)
        self.assertTrue(steps[1]["result"]["kept"])
        with self.assertRaises(ValueError):
            validate_proposals({"rest": {"expect": {"n": 1}}})

    def test_recent_outcomes_outweigh_a_long_past(self):
        both = {"a": bet(act="a", expect={"ok": 1}), "b": bet(act="b", expect={"ok": 1})}
        loop = Loop()
        ok, lost = 0, 0
        for n in range(120):  # `a` works 100 times, then only `b` does
            step = loop.tick({"ok": ok}, lambda _: both)
            ok = 0 if step["bet"] is None else int((step["bet"]["act"] == "a") == (n < 100))
            lost += n >= 100 and not ok
            if ok:  # let the expectation be false again before the next bet
                loop.tick({"ok": 1}, lambda _: None)
                ok = 0
        self.assertLess(lost, 8)

    def test_wakes_on_a_first_miss_and_sleeps_through_a_familiar_one(self):
        def world(outcomes):
            loop, n, wakes = Loop(), 0, []
            for good in outcomes:
                step = loop.tick({"n": n}, lambda s: {"go": bet(expect={"n": s["n"] + 1})})
                wakes.append(step["wake"])
                n += good
            return wakes
        wakes = world([1] * 10 + [0] + [1] * 3 + [0] + [1] * 3)
        self.assertEqual([i for i, w in enumerate(wakes) if w], [11])

    def test_many_subjects_do_not_wear_out_each_others_scores(self):
        loop, n, wakes = Loop(), [0] * 20, 0
        for t in range(400):
            who = t % 20
            step = loop.tick({"subject": who, "n": n[who]}, lambda s: {f"go{who}": bet(expect={"n": s["n"] + 1})})
            wakes += bool(step["wake"])
            n[who] += (t // 20 + who) % 4 != 0  # each subject misses every fourth try
        self.assertLess(wakes, 40)

    def test_new_names_do_not_hide_a_failing_body(self):
        loop = Loop()
        wakes = [loop.tick({"n": n}, lambda s: {f"try{s['n']}": bet(expect={"ok": True})})["wake"] for n in range(20)]
        self.assertIn("miss", wakes)


class TestGateHistory(HarnessCase):
    WORLD = """
        from hh import World
        class W(World):
            def reset(self):
                self.n = 0
                return {"n": 0}
            def step(self, action):
                self.n += action == "go"
                self.t = getattr(self, "t", 0) + 1
                return None if self.t > 8 else {"n": self.n}
        raise SystemExit(W().run())
    """

    def test_replay_shows_the_candidate_its_recorded_past(self):
        summary = self.run_mind(
            """
            ask = "if s['n'] and me['sent'] != 'go': return {}\\n    " if wake["wake"] > 1 else "if s['n'] == 3: 1 / 0\\n    "
            (work / "propose.py").write_text(
                "def propose(s, me):\\n    " + ask + "return {'go': {'act': 'go', 'expect': {'n': s['n'] + 1}}}\\n"
            )
            """,
            world=self.WORLD,
        )
        self.assertEqual((summary["wakes"], summary["promotions"], summary["rejections"]), (2, 2, 0))

    def test_replay_rejects_lost_coverage_and_retry_fixes_it(self):
        good = "{'go': {'act': 'go', 'expect': {'n': s['n'] + 1}}}"
        summary = self.run_mind(
            f"""
            def write(code): (work / "propose.py").write_text(code)
            if wake["reason"] == "empty":
                write("def propose(s): return {{}} if s['n'] == 4 else {good}\\n")
                if wake["state"]["n"] == 4:
                    fixed = "def propose(s): return {good}\\n"
                    write(fixed if wake.get("rejected") else "def propose(s): return {good} if s['n'] == 4 else {{}}\\n")
            """,
            world=self.WORLD,
        )
        self.assertEqual((summary["wakes"], summary["promotions"], summary["rejections"]), (2, 2, 0))
        wake = (self.run_dir / "history" / "wake_0002.json").read_text()
        self.assertIn("no bet for", wake)


if __name__ == "__main__":
    unittest.main()
