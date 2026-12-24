"""The reflex can see its own last action, result and scores."""
import unittest

from test_reflex import HarnessCase


class TestRecall(HarnessCase):
    def test_reflex_sees_its_own_past(self):
        summary = self.run_mind(
            """
            (work / "propose.py").write_text(
                "def propose(s, me):\\n"
                "    seen = [me['sent'], me['last'] and me['last']['kept'], me['scores'].get('a')]\\n"
                "    return {'a': {'act': seen, 'expect': {'n': s['n'] + 1}}}\\n"
            )
            """,
            max_steps=3,
        )
        self.assertEqual(summary["kept"], 2)
        acts = [(e["bet"] or {}).get("act") for e in self.events("embody.wake") + self.events("embody.step")]
        self.assertEqual(acts[0], [None, None, None])
        self.assertEqual(acts[1], [acts[0], True, [2, 1]])


if __name__ == "__main__":
    unittest.main()
