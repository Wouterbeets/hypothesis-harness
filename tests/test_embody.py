import unittest

from hh.embody import Loop


class TestEmbodyLoop(unittest.TestCase):
    def test_only_winner_learns_and_only_from_later_evidence(self):
        loop = Loop()
        proposals = {
            "trivial": dict(act="idle", expect={"x": 0}),
            "fast": dict(act="run", expect={"x": 2}, within=2),
            "safe": dict(act="walk", expect={"x": 1}, want=0.8),
        }
        step = lambda x: loop.tick({"x": x}, lambda _: proposals)
        self.assertEqual(step(0)["bet"]["id"], "fast")
        self.assertIsNone(step(0)["bet"])
        miss = step(0)
        self.assertIsNone(miss["wake"])  # an untried bet is still on offer
        self.assertEqual(miss["bet"]["id"], "safe")
        self.assertEqual(loop.score["safe"], [1, 1])
        self.assertTrue(step(1)["result"]["kept"])
        self.assertEqual(loop.score["safe"], [2, 1])

    def test_no_applicable_bet_wakes_empty_and_none_means_done(self):
        loop = Loop()
        self.assertEqual(loop.tick({}, lambda _: {})["wake"], "empty")
        self.assertIsNone(loop.tick({}, lambda _: None)["wake"])
        with self.assertRaises(ValueError):
            loop.tick({}, lambda _: {"bad": dict(act="go", expect={})})

    def test_early_termination_and_void_unscored(self):
        loop = Loop()
        proposals = {
            "walk": dict(
                act="walk",
                expect={"there": True},
                within=100,
                until={"fell": True},
                void={"called_off": True},
            )
        }
        step = lambda **state: loop.tick(state, lambda _: proposals)
        self.assertEqual(step()["bet"]["id"], "walk")
        early = step(fell=True)
        self.assertFalse(early["result"]["kept"])
        self.assertEqual(early["wake"], "miss")
        self.assertEqual(loop.score["walk"], [1, 2])
        dropped = step(called_off=True)
        self.assertIsNone(dropped["result"])
        self.assertEqual(dropped["bet"]["id"], "walk")
        self.assertEqual(loop.score["walk"], [1, 2])
        self.assertTrue(step(fell=True, there=True)["result"]["kept"])


if __name__ == "__main__":
    unittest.main()
