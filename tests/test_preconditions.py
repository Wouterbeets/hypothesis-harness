"""World prerequisites apply before selection, not as retrospective scores."""

import json
import unittest

from hh.embody import Loop
from test_contracts import script, world
from test_reflex import HarnessCase

RULES = [
    {"when": {"act.tag": "start"}, "after": ["hover"]},
    {
        "when": {"act.op": "push"},
        "after": ["feel", "slide"],
        "needs": {"tip.y": {"min": 0.04}, "upright": True},
    },
    {"when": {"act.op": "drive"}, "needs": {"upright": True}},
]
CONTRACT = {"preconditions": RULES, "reach_m": 0.025}
PUSH = {"act": {"op": "push"}, "expect": {"water": True}}
SAFE = {"tip": {"y": 0.06}, "upright": True}


class Prerequisites(unittest.TestCase):
    def setUp(self):
        self.loop = Loop()
        self.loop.contract = CONTRACT

    def test_mistyped_requirements_fail_closed(self):
        for rule in (
            {"when": {}, "after": "hover"},
            {"when": {}, "need": {"upright": True}},
        ):
            with self.assertRaises(ValueError):
                self.loop.contract = {"preconditions": [rule]}

    def test_false_ack_cannot_authorize_start(self):
        arm = {"op": "arm_to", "tag": "hover", "pos": [1, 2, 3]}
        self.loop.tick(
            {}, lambda _: {"hover": {"act": arm, "expect": {"nav.status": "ok:hover"}}}
        )
        state = {
            "nav": {"status": "ok:hover"},
            "hands": {"r": {"ee_world": [1, 2, 3.04]}},
        }
        step = self.loop.tick(
            state,
            lambda _: {"renamed": {"act": {"tag": "start"}, "expect": {"done": True}}},
        )
        self.assertIsNone(step["bet"])
        self.assertFalse(step["result"]["kept"])
        self.assertEqual(step["wake"], "miss")
        self.assertIn("renamed", step["blocked"])
        self.assertFalse(self.loop.pending)

    def test_miss_with_odds_allows_retreat_not_push(self):
        self.loop.tick(
            {}, lambda _: {"feel": {"act": 1, "expect": {"deep": True}, "odds": 0.5}}
        )
        step = self.loop.tick(
            SAFE,
            lambda _: {
                "push": PUSH,
                "retreat": {"act": "back", "expect": {"out": True}, "want": 0.2},
            },
        )
        self.assertEqual(step["bet"]["act"], "back")
        self.assertIn("push", step["blocked"])
        self.assertIsNone(step["wake"])
        self.assertNotIn("push", self.loop.score)

    def test_fresh_evidence_and_sensors_both_required(self):
        for state, ok in [
            (SAFE, True),
            ({"upright": True}, False),
            ({**SAFE, "upright": False}, False),
        ]:
            self.loop.tick(
                {}, lambda _: {"slide": {"act": 1, "expect": {"upright": True}}}
            )
            step = self.loop.tick(state, lambda _: {"push": PUSH})
            self.assertEqual(bool(step["bet"]), ok)
            self.loop.drop()
        self.assertEqual(
            self.loop.tick(SAFE, lambda _: {"push": PUSH})["wake"], "blocked"
        )

    def test_async_or_stale_success_cannot_unlock_action(self):
        for asynchronous in (True, False):
            self.loop.tick(
                {},
                lambda _: {
                    "feel": {
                        "act": 1,
                        "expect": {"upright": True},
                        "async": asynchronous,
                    }
                },
            )
            if not asynchronous:
                self.loop.tick(SAFE, lambda _: None)
            step = self.loop.tick(SAFE, lambda _: {"push": PUSH})
            self.assertEqual(step["wake"], "blocked")
            self.assertIsNone(step["bet"])

    def test_steering_is_checked_on_every_update(self):
        def drive(s):
            return {
                "go": {
                    "act": {"op": "drive"},
                    "expect": {"arrived": True},
                    "within": 5,
                    "steer": True,
                }
            }

        self.loop.tick(SAFE, drive)
        step = self.loop.tick({"upright": False}, drive)
        self.assertIsNone(step["steer"])
        self.assertIsNone(step["bet"])
        self.assertTrue(step["result"]["dropped"])
        self.assertIn("go", step["blocked"])


class Gate(HarnessCase):
    def test_fresh_success_survives_promotion_on_same_observation(self):
        self.run_dir.joinpath("body").mkdir(parents=True)
        (self.run_dir / "body/propose.py").write_text(
            "def propose(s): return {'feel': {'act': 1, 'expect': {'deep': True}}} if not s.get('deep') else {}"
        )
        fix = (
            "def propose(s): return {'push': %r} if s.get('deep') else {'feel': {'act': 1, 'expect': {'deep': True}}}"
            % PUSH
        )
        summary = self.run_mind(
            script(fix), world([{"hh_contract": CONTRACT}, {**SAFE, "deep": True}])
        )
        self.assertEqual(summary["promotions"], 1)
        self.assertEqual(self.events("embody.wake")[-1]["bet"]["id"], "push")

    def test_cold_start_cannot_bypass_prerequisite(self):
        summary = self.run_mind(
            script(f"def propose(s): return {{'push': {PUSH!r}}}"),
            world([{**SAFE, "hh_contract": CONTRACT}]),
        )
        self.assertEqual(summary["promotions"], 0)
        self.assertIn("blocked", self.rejection())

    def test_retry_and_promotion_use_same_evidence_as_live(self):
        self.run_dir.joinpath("body").mkdir(parents=True)
        (self.run_dir / "body/propose.py").write_text(
            "def propose(s): return {'feel': {'act': 1, 'expect': {'deep': True}, 'odds': .5}} if not s.get('upright') else {'push': %r}"
            % PUSH
        )
        summary = self.run_mind(
            script(
                "def propose(s): return {'recover': {'act': 'back', 'expect': {'out': True}}}"
            ),
            world([{"hh_contract": CONTRACT}, SAFE]),
        )
        self.assertEqual(summary["promotions"], 1)
        packet = json.loads((self.run_dir / "history/wake_0001.json").read_text())
        self.assertEqual(packet["reason"], "blocked")
        self.assertIn("push", packet["blocked"])
        self.assertEqual(self.events("embody.wake")[-1]["bet"]["act"], "back")
